"""Field-work approval chain (round 6 S8, migration f238a2b3c4e6).

A Telecaller raises a field task on their lead. The chain then runs:

1. The Telecaller's Team Manager (the manager of the live Telecaller team in
   the task's department that holds the raiser) approves or rejects it with a
   reason. With no such manager the step is ``skipped``.
2. An Officers' Team Manager (the manager of a live Officer team in the
   department, narrowed by the lead's loan product like ``routing_pools``)
   picks an active officer from their own team within 24 hours. With no such
   manager the task joins the round-robin pool (``unassigned``) at once.
3. The officer works it exactly as before. On completion the Telecaller and
   both Team Managers are told, and all four read the same timeline.

Authorization
-------------
Managers act on their own request session. They have no UPDATE policy on
``tasks``: approval and assignment run through the ``field_work_review`` and
``field_work_assign`` database functions, which lock the row and re-check the
caller's reach, the status and the officer. The checks here only shape
friendlier errors. Team lookups that a Telecaller's session cannot make (who
approves, who assigns) and the scheduler fallbacks run on the owner session,
like ``employee_assignment``.

Notifications carry no client data and no rejection reason (they can also go
out by email); each one opens the record for its recipient's role.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import Text, bindparam, cast, func, or_, select, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.session as db_session
from app.core.lead_reference import format_lead_ref
from app.models.audit_log import AuditAction
from app.models.notification import NotificationType
from app.models.profile import StaffProfile
from app.models.task import ManagerDecision, Task, TaskStatus
from app.schemas.field_issues import FieldIssue
from app.schemas.field_work import (
    FieldWorkOfficerChoice,
    FieldWorkPersonRead,
    FieldWorkQueueResponse,
    FieldWorkRow,
    FieldWorkTimelineRead,
)
from app.services.audit_log import record as record_audit
from app.services.employee_assignment import (
    EmployeeAssignmentNotice,
    assign_task_if_possible,
    auto_assign_locked_task,
    lock_assignment_lines,
)
from app.services.lead_products import product_labels
from app.services.notification_links import (
    LinkAudience,
    field_work_href,
    lead_href,
    task_href,
)
from app.services.notifications import emit_notification

logger = logging.getLogger(__name__)

ASSIGNMENT_WINDOW = timedelta(hours=24)
QUEUE_LIMIT = 100
RECENT_LIMIT = 50
_LINES = frozenset({"loans", "real_estate"})
_LINE_LABEL = {"loans": "Loans", "real_estate": "Real Estate"}
# Tasks raised through the chain; earlier tasks never awaited approval and
# have no decision.
CHAIN = or_(
    Task.status == TaskStatus.AWAITING_MANAGER_APPROVAL,
    Task.manager_decision.is_not(None),
)
_PII = re.compile(r"\+?\d[\d\s-]{6,}")


class FieldWorkNotFound(Exception):
    """Not a field-work request in the caller's chain (or not theirs to act on)."""


class FieldWorkConflict(Exception):
    """The request is no longer at the step the action needs."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class FieldWorkInvalid(Exception):
    """A request field the person must correct."""

    def __init__(self, issue: FieldIssue) -> None:
        super().__init__(issue.message)
        self.issue = issue


def _line_label(line: str) -> str:
    return _LINE_LABEL.get(str(line), str(line))


def _sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None)


# --- Who approves and who assigns (owner session) ----------------------------------

_APPROVER_SQL = text("SELECT field_work_approver(:raiser, :line)")
_OFFICER_MANAGERS_SQL = text(
    "SELECT DISTINCT team.manager_staff_profile_uuid FROM staff_teams AS team "
    "WHERE team.id IN (SELECT field_work_assigning_teams(:line, "
    "(SELECT lead.product_id FROM leads AS lead WHERE lead.id = :lead)))"
)
_TEAM_MANAGERS_SQL = text(
    "SELECT team.manager_staff_profile_uuid FROM staff_team_members AS membership "
    "JOIN staff_teams AS team ON team.id = membership.team_uuid "
    "WHERE membership.staff_profile_uuid = :member AND team.business_line::text = :line "
    "AND team.member_role = :role AND team.archived_at IS NULL "
    "AND field_work_manager_ok(team.manager_staff_profile_uuid, :line)"
)


async def _officer_managers(session: AsyncSession, line: str, lead_id: UUID) -> tuple[UUID, ...]:
    rows = await session.execute(_OFFICER_MANAGERS_SQL, {"line": str(line), "lead": lead_id})
    return tuple(sorted(row[0] for row in rows.all()))


async def _auth_users(session: AsyncSession, profile_ids: Iterable[UUID]) -> dict[UUID, UUID]:
    ids = list({profile_id for profile_id in profile_ids if profile_id is not None})
    if not ids:
        return {}
    rows = await session.execute(
        select(StaffProfile.id, StaffProfile.auth_user_uuid).where(StaffProfile.id.in_(ids))
    )
    return dict(rows.all())


@dataclass(frozen=True)
class RequestPlan:
    """Where a new request starts."""

    status: TaskStatus
    decision: ManagerDecision | None
    approver: UUID | None
    officer_managers: tuple[UUID, ...] = ()

    def task_fields(self, now: datetime) -> dict[str, object]:
        return {
            "status": self.status,
            "manager_decision": self.decision.value if self.decision else None,
            "manager_decided_at": now if self.decision else None,
            "assignment_due_at": (
                now + ASSIGNMENT_WINDOW
                if self.status == TaskStatus.AWAITING_OFFICER_ASSIGNMENT
                else None
            ),
        }


async def plan_request(*, raiser: UUID, business_line: str, lead_id: UUID) -> RequestPlan:
    """Decide the first step from the live teams (the Telecaller's own
    session cannot read them, so this reads on the owner session)."""
    async with db_session.AsyncSessionLocal() as session:
        approver = await session.scalar(
            _APPROVER_SQL, {"raiser": raiser, "line": str(business_line)}
        )
        if approver is not None:
            return RequestPlan(TaskStatus.AWAITING_MANAGER_APPROVAL, None, approver)
        managers = await _officer_managers(session, business_line, lead_id)
    status = TaskStatus.AWAITING_OFFICER_ASSIGNMENT if managers else TaskStatus.UNASSIGNED
    return RequestPlan(status, ManagerDecision.SKIPPED, None, managers)


async def record_request(
    db: AsyncSession, task: Task, plan: RequestPlan, *, actor_uuid: UUID
) -> None:
    """Audit the request in the Telecaller's own transaction."""
    await record_audit(
        db,
        action=AuditAction.FIELD_WORK_REQUESTED,
        entity_type="task",
        entity_uuid=task.id,
        actor_uuid=actor_uuid,
        actor_role="telecaller",
        business_line=task.business_line,
        detail={
            "approval": "required" if plan.approver is not None else "skipped",
            "next_status": plan.status.value,
        },
    )


async def after_request(task: Task, plan: RequestPlan) -> None:
    """After the request commits: start round-robin when nobody assigns, and
    tell whoever the request now waits for."""
    if plan.status == TaskStatus.UNASSIGNED:
        try:
            # The Telecaller sees the assignment in the response itself.
            await assign_task_if_possible(task.id, notify_raiser=False)
        except Exception:
            # The committed task stays in the scheduler's retry pool.
            logger.warning("field_work.immediate_assignment_failed task_id=%s", task.id)
    if plan.approver is not None:
        await _notify_managers(
            [plan.approver],
            "Field work needs your approval",
            f"A {_line_label(task.business_line)} field-work request from your team "
            "is waiting for your approval.",
            task.id,
            waiting=True,
        )
    await _notify_ready(task, plan.officer_managers, approved=False)


# --- Notifications -----------------------------------------------------------------


async def _notify_managers(
    manager_ids: Iterable[UUID],
    title: str,
    body: str,
    task_id: UUID,
    *,
    waiting: bool,
    skip_user: UUID | None = None,
) -> None:
    """Tell Team Managers; ``waiting`` marks a request waiting on them."""
    ids = list(dict.fromkeys(manager_ids))
    if not ids:
        return
    async with db_session.AsyncSessionLocal() as session:
        auth = await _auth_users(session, ids)
    for manager_id in ids:
        user_uuid = auth.get(manager_id)
        if user_uuid is None or user_uuid == skip_user:
            continue
        await emit_notification(
            user_uuid=user_uuid,
            notification_type=(
                NotificationType.FIELD_WORK_REQUESTED
                if waiting
                else NotificationType.FIELD_WORK_UPDATED
            ),
            title=title,
            body=body,
            href=field_work_href(task_id),
        )


async def _notify_ready(task: Task, managers: Iterable[UUID], *, approved: bool) -> None:
    what = "An approved" if approved else "A"
    await _notify_managers(
        managers,
        "Field work ready to assign",
        f"{what} {_line_label(task.business_line)} field-work request needs an officer "
        "from your team within 24 hours.",
        task.id,
        waiting=True,
    )


async def _notify_raiser(task: Task, title: str, body: str) -> None:
    async with db_session.AsyncSessionLocal() as session:
        auth = await _auth_users(session, [task.raised_by_staff_profile_uuid])
    user_uuid = auth.get(task.raised_by_staff_profile_uuid)
    if user_uuid is None:
        return
    await emit_notification(
        user_uuid=user_uuid,
        notification_type=NotificationType.FIELD_WORK_UPDATED,
        title=title,
        body=body,
        # The Telecaller's lead page lists the lead's field tasks with the
        # timeline (it says "no longer assigned" if the lead has moved).
        href=lead_href(LinkAudience.TELECALLER, task.lead_uuid),
    )


async def notify_field_work_notices(notices: Iterable[FieldWorkManagerNotice]) -> None:
    for notice in notices:
        await _notify_ready(notice.task, notice.managers, approved=False)


# --- Manager reads -----------------------------------------------------------------


@dataclass(frozen=True)
class ChainPeople:
    lead_number: int | None = None
    product_id: UUID | None = None
    requested_by: FieldWorkPersonRead | None = None
    decided_by: FieldWorkPersonRead | None = None
    assigned_by: FieldWorkPersonRead | None = None
    assigned_to: FieldWorkPersonRead | None = None


_PEOPLE_SQL = text("SELECT * FROM field_work_people(:ids)").bindparams(
    bindparam("ids", type_=ARRAY(PG_UUID(as_uuid=True)))
)


def _person(name: str | None, code: str | None) -> FieldWorkPersonRead | None:
    if name is None and code is None:
        return None
    return FieldWorkPersonRead(name=name, staff_code=code)


async def chain_people(db: AsyncSession, task_ids: Iterable[UUID]) -> dict[UUID, ChainPeople]:
    """Lead number, product and the names in each task's chain, from a
    confined function that answers only for people in that chain."""
    ids = list(set(task_ids))
    if not ids:
        return {}
    rows = await db.execute(_PEOPLE_SQL, {"ids": ids})
    return {
        row.task_uuid: ChainPeople(
            lead_number=row.lead_number,
            product_id=row.product_id,
            requested_by=_person(row.requested_by_name, row.requested_by_code),
            decided_by=_person(row.decided_by_name, row.decided_by_code),
            assigned_by=_person(row.assigned_by_name, row.assigned_by_code),
            assigned_to=_person(row.assigned_to_name, row.assigned_to_code),
        )
        for row in rows
    }


def timeline(task: Task, people: ChainPeople | None) -> FieldWorkTimelineRead:
    people = people or ChainPeople()
    if task.status == TaskStatus.AWAITING_MANAGER_APPROVAL:
        approval = "pending"
    elif task.manager_decision is not None:
        approval = task.manager_decision
    else:
        approval = "not_required"
    return FieldWorkTimelineRead(
        status=task.status.value,
        requested_at=task.created_at,
        requested_by=people.requested_by,
        approval=approval,  # type: ignore[arg-type]  # the CHECK limits the values
        approval_decided_at=task.manager_decided_at,
        approval_decided_by=people.decided_by,
        rejection_reason=task.rejection_reason,
        assignment_due_at=task.assignment_due_at,
        assigned_at=task.assigned_at,
        assigned_by=people.assigned_by if task.assigned_by_staff_profile_uuid else None,
        assigned_automatically=(
            task.assigned_at is not None and task.assigned_by_staff_profile_uuid is None
        ),
        assigned_to=people.assigned_to if task.assigned_employee_profile_uuid else None,
        completed_at=task.completed_at,
    )


async def timelines_for(
    db: AsyncSession, tasks: Iterable[Task]
) -> dict[UUID, FieldWorkTimelineRead]:
    rows = list(tasks)
    people = await chain_people(db, (task.id for task in rows))
    return {task.id: timeline(task, people.get(task.id)) for task in rows}


def _reach_columns():  # noqa: ANN202
    line = cast(Task.business_line, Text)
    return (
        func.team_manager_reaches(Task.raised_by_staff_profile_uuid, line).label("reviewer"),
        func.field_work_assigner_reaches(line, Task.lead_uuid).label("assigner"),
    )


async def _rows(
    db: AsyncSession,
    found: list[tuple[Task, bool, bool]],
    edit_lines: frozenset[str] | None,
) -> list[FieldWorkRow]:
    people = await chain_people(db, (task.id for task, _, _ in found))
    labels = await product_labels(
        db, (people[task.id].product_id for task, _, _ in found if task.id in people)
    )
    rows: list[FieldWorkRow] = []
    for task, reviewer, assigner in found:
        chain = people.get(task.id, ChainPeople())
        may_edit = edit_lines is None or str(task.business_line) in edit_lines
        rows.append(
            FieldWorkRow(
                id=task.id,
                lead_uuid=task.lead_uuid,
                lead_ref=format_lead_ref(chain.lead_number) if chain.lead_number else None,
                business_line=task.business_line,
                product_id=chain.product_id,
                product_label=labels.get(chain.product_id) if chain.product_id else None,
                task_type=task.task_type.value,
                status=task.status.value,
                notes=task.notes,
                due_at=task.due_at,
                created_at=task.created_at,
                updated_at=task.updated_at,
                timeline=timeline(task, chain),
                can_review=bool(
                    reviewer and may_edit and task.status == TaskStatus.AWAITING_MANAGER_APPROVAL
                ),
                can_assign=bool(
                    assigner and may_edit and task.status == TaskStatus.AWAITING_OFFICER_ASSIGNMENT
                ),
            )
        )
    return rows


async def manager_queue(
    db: AsyncSession, *, manager_uuid: UUID, edit_lines: frozenset[str] | None
) -> FieldWorkQueueResponse:
    """The caller's approval and assignment queues, officers and recent chain
    requests. RLS decides which tasks exist for the caller; the reach columns
    pick the ones they act on."""
    from app.services.staff_teams import open_work_counts
    from app.services.team_manager import list_my_teams

    reviewer, assigner = _reach_columns()
    approvals = (
        await db.execute(
            select(Task, reviewer, assigner)
            .where(Task.status == TaskStatus.AWAITING_MANAGER_APPROVAL, reviewer)
            .order_by(Task.created_at, Task.id)
            .limit(QUEUE_LIMIT)
        )
    ).all()
    assignments = (
        await db.execute(
            select(Task, reviewer, assigner)
            .where(Task.status == TaskStatus.AWAITING_OFFICER_ASSIGNMENT, assigner)
            .order_by(Task.assignment_due_at, Task.id)
            .limit(QUEUE_LIMIT)
        )
    ).all()
    queued = [row[0].id for row in (*approvals, *assignments)]
    recent_stmt = (
        select(Task, reviewer, assigner)
        .where(CHAIN)
        .order_by(Task.updated_at.desc(), Task.id)
        .limit(RECENT_LIMIT)
    )
    if queued:
        recent_stmt = recent_stmt.where(Task.id.not_in(queued))
    recent = (await db.execute(recent_stmt)).all()

    teams = [
        team for team in await list_my_teams(db, manager_uuid) if team.member_role == "employee"
    ]
    active = [
        (team, member) for team in teams for member in team.members if member.status == "active"
    ]
    _, open_tasks = await open_work_counts(
        db, officers=[member.staff_profile_uuid for _, member in active]
    )
    officers = [
        FieldWorkOfficerChoice(
            staff_profile_uuid=member.staff_profile_uuid,
            first_name=member.first_name,
            last_name=member.last_name,
            staff_code=member.staff_code,
            business_line=team.business_line,
            loan_specialty_id=member.loan_specialty_id,
            loan_specialty_label=member.loan_specialty_label,
            open_tasks=open_tasks.get((member.staff_profile_uuid, str(team.business_line)), 0),
        )
        for team, member in active
    ]
    return FieldWorkQueueResponse(
        approvals=await _rows(db, [tuple(row) for row in approvals], edit_lines),
        assignments=await _rows(db, [tuple(row) for row in assignments], edit_lines),
        officers=officers,
        recent=await _rows(db, [tuple(row) for row in recent], edit_lines),
    )


async def manager_task(db: AsyncSession, task_id: UUID) -> Task:
    """A chain task the caller's session can read, or FieldWorkNotFound."""
    task = await db.scalar(
        select(Task).where(Task.id == task_id, CHAIN).execution_options(populate_existing=True)
    )
    if task is None:
        raise FieldWorkNotFound
    return task


async def manager_row(
    db: AsyncSession, task_id: UUID, *, edit_lines: frozenset[str] | None
) -> FieldWorkRow:
    reviewer, assigner = _reach_columns()
    found = (
        await db.execute(
            select(Task, reviewer, assigner)
            .where(Task.id == task_id, CHAIN)
            .execution_options(populate_existing=True)
        )
    ).first()
    if found is None:
        raise FieldWorkNotFound
    return (await _rows(db, [tuple(found)], edit_lines))[0]


# --- Manager actions ---------------------------------------------------------------

_REVIEW_SQL = text("SELECT field_work_review(:task, :approve, :reason)")
_ASSIGN_SQL = text("SELECT field_work_assign(:task, :officer)")


def clean_rejection_reason(reason: str | None) -> str:
    value = " ".join((reason or "").split())
    if len(value) < 3:
        raise FieldWorkInvalid(
            FieldIssue(("reason",), "Give a reason for rejecting (at least 3 characters).")
        )
    if _PII.search(value) or "@" in value:
        raise FieldWorkInvalid(
            FieldIssue(("reason",), "Write the reason without phone numbers or email addresses.")
        )
    return value


async def _current(db: AsyncSession, task_id: UUID) -> Task | None:
    return await db.scalar(
        select(Task).where(Task.id == task_id).execution_options(populate_existing=True)
    )


def _review_conflict(task: Task | None) -> str:
    decision = task.manager_decision if task else None
    if decision == ManagerDecision.APPROVED:
        return "This request was already approved."
    if decision == ManagerDecision.REJECTED:
        return "This request was already rejected."
    if decision == ManagerDecision.SKIPPED:
        return "This request did not need approval."
    return "This request is no longer waiting for approval."


def _assign_conflict(task: Task | None) -> str:
    status = task.status if task else None
    if status == TaskStatus.AWAITING_MANAGER_APPROVAL:
        return "This request has not been approved yet."
    if status == TaskStatus.REJECTED:
        return "This request was rejected."
    if status == TaskStatus.CANCELLED:
        return "This request was cancelled."
    if status == TaskStatus.UNASSIGNED:
        return "This request is already being assigned automatically."
    return "This request already has an officer."


async def review(
    db: AsyncSession,
    task: Task,
    *,
    approve: bool,
    reason: str | None,
    actor_uuid: UUID,
    actor_role: str,
) -> Task:
    """Approve or reject as the Telecaller's current Team Manager."""
    clean = None if approve else clean_rejection_reason(reason)
    # A rollback expires the instance; keep what the error path needs.
    task_id, line, raiser = task.id, task.business_line, task.raised_by_staff_profile_uuid
    try:
        next_status = await db.scalar(
            _REVIEW_SQL, {"task": task_id, "approve": approve, "reason": clean}
        )
    except DBAPIError as exc:
        await db.rollback()
        state = _sqlstate(exc)
        if state == "23514":
            raise FieldWorkConflict(_review_conflict(await _current(db, task_id))) from exc
        if state == "22023":
            raise FieldWorkInvalid(
                FieldIssue(("reason",), "Give a reason for rejecting (at least 3 characters).")
            ) from exc
        if state == "42501":
            raise FieldWorkNotFound from exc
        raise
    await record_audit(
        db,
        action=AuditAction.FIELD_WORK_APPROVED if approve else AuditAction.FIELD_WORK_REJECTED,
        entity_type="task",
        entity_uuid=task_id,
        actor_uuid=actor_uuid,
        actor_role=actor_role,
        business_line=line,
        detail={
            "telecaller_staff_profile_uuid": str(raiser),
            "next_status": str(next_status),
        },
    )
    await db.commit()
    task = await manager_task(db, task_id)
    label = _line_label(task.business_line)
    if not approve:
        await _notify_raiser(
            task,
            "Field work rejected",
            f"Your team manager rejected your {label} field-work request. "
            "Open it to see the reason.",
        )
        return task
    await _notify_raiser(
        task,
        "Field work approved",
        f"Your team manager approved your {label} field-work request.",
    )
    if task.status == TaskStatus.UNASSIGNED:
        try:
            await assign_task_if_possible(task.id)
        except Exception:
            logger.warning("field_work.immediate_assignment_failed task_id=%s", task.id)
        task = await manager_task(db, task.id)
    elif task.status == TaskStatus.AWAITING_OFFICER_ASSIGNMENT:
        async with db_session.AsyncSessionLocal() as session:
            managers = await _officer_managers(session, task.business_line, task.lead_uuid)
        await _notify_ready(task, managers, approved=True)
    return task


async def assign(
    db: AsyncSession,
    task: Task,
    officer: UUID,
    *,
    actor_uuid: UUID,
    actor_role: str,
) -> Task:
    """Assign an officer from the caller's own eligible Officer team."""
    task_id, line, raiser = task.id, task.business_line, task.raised_by_staff_profile_uuid
    try:
        await db.execute(_ASSIGN_SQL, {"task": task_id, "officer": officer})
    except DBAPIError as exc:
        await db.rollback()
        state = _sqlstate(exc)
        if state == "23514":
            raise FieldWorkConflict(_assign_conflict(await _current(db, task_id))) from exc
        if state == "22023":
            raise FieldWorkInvalid(
                FieldIssue(
                    ("officer_staff_profile_uuid",), "Choose an active officer from your team."
                )
            ) from exc
        if state == "42501":
            raise FieldWorkNotFound from exc
        raise
    await record_audit(
        db,
        action=AuditAction.FIELD_WORK_ASSIGNED,
        entity_type="task",
        entity_uuid=task_id,
        actor_uuid=actor_uuid,
        actor_role=actor_role,
        business_line=line,
        detail={
            "employee_staff_profile_uuid": str(officer),
            "telecaller_staff_profile_uuid": str(raiser),
        },
    )
    await db.commit()
    task = await manager_task(db, task_id)
    label = _line_label(task.business_line)
    async with db_session.AsyncSessionLocal() as session:
        auth = await _auth_users(session, [officer])
    if officer in auth:
        await emit_notification(
            user_uuid=auth[officer],
            notification_type=NotificationType.TASK_ASSIGNED,
            title="New field task assigned",
            body=f"Your team manager assigned a {label} field task to you.",
            href=task_href(task.id),
        )
    await _notify_raiser(
        task,
        "Field work assigned",
        f"An officer has been assigned to your {label} field-work request.",
    )
    return task


# --- Completion --------------------------------------------------------------------


async def record_completion(db: AsyncSession, task: Task, *, actor_uuid: UUID) -> None:
    """Audit a chain task's completion in the officer's own transaction."""
    await record_audit(
        db,
        action=AuditAction.FIELD_WORK_COMPLETED,
        entity_type="task",
        entity_uuid=task.id,
        actor_uuid=actor_uuid,
        actor_role="employee",
        business_line=task.business_line,
        detail={
            "employee_staff_profile_uuid": str(task.assigned_employee_profile_uuid),
            "telecaller_staff_profile_uuid": str(task.raised_by_staff_profile_uuid),
        },
    )


async def notify_completed(task: Task, *, actor_user_uuid: UUID | None) -> None:
    """Tell the Telecaller and both current Team Managers; the officer did it."""
    line = str(task.business_line)
    async with db_session.AsyncSessionLocal() as session:
        managers: list[UUID] = []
        for member, role in (
            (task.raised_by_staff_profile_uuid, "telecaller"),
            (task.assigned_employee_profile_uuid, "employee"),
        ):
            if member is None:
                continue
            rows = await session.execute(
                _TEAM_MANAGERS_SQL, {"member": member, "line": line, "role": role}
            )
            managers.extend(row[0] for row in rows.all())
    label = _line_label(line)
    await _notify_raiser(
        task,
        "Field work completed",
        f"The officer completed your {label} field-work request.",
    )
    await _notify_managers(
        managers,
        "Field work completed",
        f"A {label} field-work request in your team's chain has been completed.",
        task.id,
        waiting=False,
        skip_user=actor_user_uuid,
    )


# --- Scheduler fallbacks -----------------------------------------------------------


@dataclass(frozen=True)
class FieldWorkManagerNotice:
    task: Task
    managers: tuple[UUID, ...]


@dataclass
class FieldWorkFallbackResult:
    skipped: int = 0
    auto_assigned: int = 0
    officer_notices: list[EmployeeAssignmentNotice] = field(default_factory=list)
    manager_notices: list[FieldWorkManagerNotice] = field(default_factory=list)


_OVERDUE_SQL = text(
    "SELECT t.id FROM tasks AS t JOIN leads AS lead ON lead.id = t.lead_uuid "
    "WHERE t.status::text = 'awaiting_officer_assignment' "
    "AND (t.assignment_due_at <= :now OR NOT EXISTS ("
    "SELECT 1 FROM field_work_assigning_teams(t.business_line::text, lead.product_id))) "
    "ORDER BY t.assignment_due_at, t.id LIMIT :limit FOR UPDATE OF t SKIP LOCKED"
)


async def run_field_work_fallbacks(
    session: AsyncSession, *, now: datetime | None = None, limit: int = 200
) -> FieldWorkFallbackResult:
    """One scheduler pass on the owner session, committed as one transaction.

    * A request waiting for approval whose Telecaller no longer has a Team
      Manager who can approve skips the step, like a new one would.
    * A request waiting for an officer whose 24 hours have passed, or whose
      department no longer has an Officers' Team Manager, is assigned by the
      round-robin (``assigned_by`` stays NULL). Without an available officer
      it keeps waiting, so an Officers' Team Manager can still pick one.
    """
    now = now or datetime.now(UTC)
    result = FieldWorkFallbackResult()
    await lock_assignment_lines(session, set(_LINES))

    orphaned = list(
        (
            await session.scalars(
                select(Task)
                .where(
                    Task.status == TaskStatus.AWAITING_MANAGER_APPROVAL,
                    func.field_work_approver(
                        Task.raised_by_staff_profile_uuid, cast(Task.business_line, Text)
                    ).is_(None),
                )
                .order_by(Task.created_at, Task.id)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        ).all()
    )
    pool: list[Task] = []
    for task in orphaned:
        managers = await _officer_managers(session, task.business_line, task.lead_uuid)
        task.manager_decision = ManagerDecision.SKIPPED.value
        task.manager_decided_at = now
        if managers:
            task.status = TaskStatus.AWAITING_OFFICER_ASSIGNMENT
            task.assignment_due_at = now + ASSIGNMENT_WINDOW
            result.manager_notices.append(FieldWorkManagerNotice(task, managers))
        else:
            task.status = TaskStatus.UNASSIGNED
            pool.append(task)
        task.updated_at = now
        await record_audit(
            session,
            action=AuditAction.FIELD_WORK_APPROVAL_SKIPPED,
            entity_type="task",
            entity_uuid=task.id,
            actor_uuid=None,
            actor_role=None,
            business_line=task.business_line,
            detail={"reason": "no_team_manager", "next_status": task.status.value},
        )
        result.skipped += 1
    if orphaned:
        await session.flush()

    overdue_ids = [
        row[0] for row in (await session.execute(_OVERDUE_SQL, {"now": now, "limit": limit}))
    ]
    overdue = (
        list(
            (
                await session.scalars(
                    select(Task)
                    .where(Task.id.in_(overdue_ids))
                    .order_by(Task.assignment_due_at, Task.id)
                )
            ).all()
        )
        if overdue_ids
        else []
    )
    for task in overdue:
        due = task.assignment_due_at
        reason = "assignment_deadline" if due is not None and due <= now else "no_officer_manager"
        notice = await auto_assign_locked_task(session, task, fallback=reason, now=now)
        if notice is not None:
            result.officer_notices.append(notice)
            result.auto_assigned += 1
    for task in pool:
        notice = await auto_assign_locked_task(session, task, now=now)
        if notice is not None:
            result.officer_notices.append(notice)
            result.auto_assigned += 1
    await session.commit()
    return result
