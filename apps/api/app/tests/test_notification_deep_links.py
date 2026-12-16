"""Round 4: notifications open the record they are about (no database needed).

The link helper is checked for every audience, and each producer that names a
lead or task is run against in-memory stand-ins with ``emit_notification``
recorded, so the stored href is asserted per recipient.  The database-backed
suites (sticky resubmit, loan and property-deal progress, support tickets,
document review, ``test_lead_notification_links_api``) assert the same links
end to end.

Round 5 (client item 10): a lead or task notification opens that record for
everyone, including the person who lost it, and never a list.  A source scan
over every producer in ``app`` keeps it that way.
"""

from __future__ import annotations

import ast
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.navigation import notification_path_or_none
from app.models.lead import Lead, LeadStatus
from app.models.notification import NotificationType
from app.models.profile import ProfileStatus, StaffProfile, StaffRole
from app.models.staff_team import TeamMemberRole
from app.models.task import Task, TaskStatus
from app.schemas.staff_teams import TeamNoteCreate, TeamTaskUpdate
from app.services import notification_links as links
from app.services.notification_links import LinkAudience

LEAD_ID = uuid.UUID("11111111-2222-4333-8444-555555555555")
TASK_ID = uuid.UUID("66666666-7777-4888-9999-000000000000")
TEAM_ID = uuid.UUID("aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee")

# apps/web/app/(app)/dashboard, when the web app sits beside the API checkout.
_DASHBOARD = Path(__file__).resolve().parents[3] / "web" / "app" / "(app)" / "dashboard"
# apps/api/app
_APP = Path(__file__).resolve().parents[1]

# Pages that list records rather than open one.
_LIST_HREFS = {
    links.LEADS_LIST,
    links.ADMIN_LEADS_LIST,
    links.TEAM_PAGE,
    links.TASKS_LIST,
}
_LIST_NAMES = {"LEADS_LIST", "ADMIN_LEADS_LIST", "TEAM_PAGE", "TASKS_LIST"}
# Notifications about one particular lead (or an Officer's task from a lead).
_LEAD_OR_TASK_TYPES = {
    NotificationType.LEAD_ASSIGNED.name,
    NotificationType.LEAD_RELEASED.name,
    NotificationType.LEAD_UPDATED.name,
    NotificationType.AGENT_LEAD_EXPIRED.name,
    NotificationType.AGENT_LEAD_EXPIRY_REMINDER.name,
    NotificationType.TASK_ASSIGNED.name,
    # Round 6 S8 field-work chain: each opens the request for its recipient.
    NotificationType.FIELD_WORK_REQUESTED.name,
    NotificationType.FIELD_WORK_UPDATED.name,
}


def _assert_valid(href: str) -> None:
    assert notification_path_or_none(href) == href
    assert len(href) <= links.MAX_HREF_LENGTH


# --- The helper ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("audience", "expected"),
    [
        (LinkAudience.TELECALLER, f"/dashboard/leads/{LEAD_ID}"),
        (LinkAudience.AGENT, f"/dashboard/leads/{LEAD_ID}"),
        (LinkAudience.ADMIN, f"/dashboard/admin-leads?lead={LEAD_ID}"),
        (
            LinkAudience.TEAM_MANAGER,
            f"/dashboard/team?team={TEAM_ID}&section=work&lead={LEAD_ID}",
        ),
    ],
)
def test_lead_href_per_audience(audience: LinkAudience, expected: str) -> None:
    href = links.lead_href(audience, LEAD_ID, team_id=TEAM_ID)
    assert href == expected
    _assert_valid(href)


def test_team_manager_lead_href_without_team_is_the_team_page() -> None:
    assert links.lead_href(LinkAudience.TEAM_MANAGER, LEAD_ID) == "/dashboard/team"


def test_record_hrefs() -> None:
    assert links.task_href(TASK_ID) == f"/dashboard/tasks/{TASK_ID}"
    assert (
        links.team_task_href(TEAM_ID, TASK_ID)
        == f"/dashboard/team?team={TEAM_ID}&section=work&task={TASK_ID}"
    )
    assert links.loan_application_href(LEAD_ID) == f"/dashboard/loans/{LEAD_ID}"
    assert links.support_ticket_href(TASK_ID) == f"/dashboard/support?ticket={TASK_ID}"
    assert links.field_work_href(TASK_ID) == f"/dashboard/team?section=field-work&task={TASK_ID}"
    for href in (
        links.task_href(TASK_ID),
        links.field_work_href(TASK_ID),
        links.team_task_href(TEAM_ID, TASK_ID),
        links.loan_application_href(LEAD_ID),
        links.support_ticket_href(TASK_ID),
        links.CLIENT_PROPERTY_DEAL_PAGE,
    ):
        _assert_valid(href)


@pytest.mark.parametrize("bad", ["../../x", "//evil.example", "not-a-uuid", "1 OR 1=1"])
def test_non_uuid_ids_are_refused(bad: str) -> None:
    with pytest.raises(ValueError):
        links.lead_href(LinkAudience.TELECALLER, bad)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        links.task_href(bad)  # type: ignore[arg-type]


def test_overlong_or_unsafe_link_falls_back_to_the_list() -> None:
    assert links._checked("/x" * 200, "/dashboard/leads") == "/dashboard/leads"
    assert links._checked("//evil.example", "/dashboard/leads") == "/dashboard/leads"


@pytest.mark.skipif(not _DASHBOARD.is_dir(), reason="web app not beside the API checkout")
@pytest.mark.parametrize(
    "route",
    [
        "leads/[id]",
        "tasks/[id]",
        "loans/[id]",
        "admin-leads",
        "team",
        "support",
        "site-visits",
        "vehicle-arrangements",
        "payment-runs",
        "my-pay",
    ],
)
def test_every_linked_page_exists_in_the_web_app(route: str) -> None:
    assert (_DASHBOARD / route / "page.tsx").is_file()


@pytest.mark.skipif(not _DASHBOARD.is_dir(), reason="web app not beside the API checkout")
def test_client_property_deal_link_is_a_client_page() -> None:
    # /dashboard/property-deals/<id> never existed; the list there is Admin-only.
    assert not (_DASHBOARD / "property-deals" / "[id]").exists()
    route = links.CLIENT_PROPERTY_DEAL_PAGE.removeprefix("/dashboard/")
    assert (_DASHBOARD / route / "page.tsx").is_file()


# --- Producers -------------------------------------------------------------------


class _Recorder:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, **kwargs: Any) -> None:
        self.calls.append(kwargs)

    def href_for(self, user_uuid: uuid.UUID) -> str:
        hrefs = [call["href"] for call in self.calls if call["user_uuid"] == user_uuid]
        assert len(hrefs) == 1, self.calls
        _assert_valid(hrefs[0])
        return hrefs[0]


class _FakeDb:
    """Just enough AsyncSession for the producers' own reads and writes."""

    def __init__(self, rows: dict[tuple[type, uuid.UUID], Any]) -> None:
        self.rows = rows

    async def get(self, model: type, key: uuid.UUID, **_: Any) -> Any:
        return self.rows.get((model, key))

    async def commit(self) -> None:
        return None

    async def refresh(self, *_: Any, **__: Any) -> None:
        return None

    async def flush(self) -> None:
        return None


async def _noop(*_: Any, **__: Any) -> None:
    return None


def _telecaller(line: str = "loans") -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        auth_user_uuid=uuid.uuid4(),
        role=StaffRole.TELECALLER,
        status=ProfileStatus.ACTIVE,
        business_line=line,
    )


def _lead(status: LeadStatus, telecaller_uuid: uuid.UUID | None) -> SimpleNamespace:
    return SimpleNamespace(
        id=LEAD_ID,
        status=status,
        business_line="loans",
        assigned_telecaller_profile_uuid=telecaller_uuid,
        last_telecaller_profile_uuid=None,
        reassign_count=0,
        last_reassigned_at=None,
        released_at=None,
        release_reason=None,
        updated_at=None,
    )


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> _Recorder:
    rec = _Recorder()
    for module in (
        "app.services.leads",
        "app.services.team_manager",
        "app.services.employee_assignment",
        "app.jobs.expire_agent_leads",
        "app.jobs.remind_agent_lead_expiry",
    ):
        monkeypatch.setattr(f"{module}.emit_notification", rec)
    monkeypatch.setattr("app.services.leads.record_audit", _noop)
    monkeypatch.setattr("app.services.team_manager.record_audit", _noop)
    return rec


async def test_automatic_assignment_links_the_lead(recorder: _Recorder) -> None:
    from app.services.leads import LeadAssignmentNotice, notify_lead_assignments

    user = uuid.uuid4()
    await notify_lead_assignments([LeadAssignmentNotice(LEAD_ID, user, "loans")])
    assert recorder.href_for(user) == f"/dashboard/leads/{LEAD_ID}"


async def test_admin_manual_assignment_links_the_lead(recorder: _Recorder) -> None:
    from app.services.leads import assign_lead_to_telecaller

    telecaller = _telecaller()
    db = _FakeDb(
        {
            (Lead, LEAD_ID): _lead(LeadStatus.NEW, None),
            (StaffProfile, telecaller.id): telecaller,
        }
    )
    await assign_lead_to_telecaller(
        db, LEAD_ID, telecaller.id, actor_uuid=uuid.uuid4(), actor_role="admin"
    )
    assert recorder.href_for(telecaller.auth_user_uuid) == f"/dashboard/leads/{LEAD_ID}"


async def test_admin_reassignment_links_the_lead_for_new_and_previous_holder(
    recorder: _Recorder,
) -> None:
    from app.services.leads import release_lead_from_telecaller

    previous, target = _telecaller(), _telecaller()
    db = _FakeDb(
        {
            (Lead, LEAD_ID): _lead(LeadStatus.ASSIGNED, previous.id),
            (StaffProfile, previous.id): previous,
            (StaffProfile, target.id): target,
        }
    )
    await release_lead_from_telecaller(
        db,
        LEAD_ID,
        telecaller_staff_profile_uuid=target.id,
        release_reason=None,
        actor_uuid=uuid.uuid4(),
        actor_role="admin",
    )
    assert recorder.href_for(target.auth_user_uuid) == f"/dashboard/leads/{LEAD_ID}"
    # Round 5: the previous Telecaller lost the lead, and still gets its page,
    # which tells them it is no longer assigned to them.
    assert recorder.href_for(previous.auth_user_uuid) == f"/dashboard/leads/{LEAD_ID}"
    assert [call["notification_type"] for call in recorder.calls] == [
        NotificationType.LEAD_RELEASED,
        NotificationType.LEAD_ASSIGNED,
    ]


async def test_admin_release_to_the_queue_links_the_lead(recorder: _Recorder) -> None:
    from app.services.leads import release_lead_from_telecaller

    previous = _telecaller()
    db = _FakeDb(
        {
            (Lead, LEAD_ID): _lead(LeadStatus.WORKING, previous.id),
            (StaffProfile, previous.id): previous,
        }
    )
    await release_lead_from_telecaller(
        db,
        LEAD_ID,
        telecaller_staff_profile_uuid=None,
        release_reason="Back to the queue",
        actor_uuid=uuid.uuid4(),
        actor_role="admin",
    )
    assert recorder.href_for(previous.auth_user_uuid) == f"/dashboard/leads/{LEAD_ID}"
    assert recorder.calls[0]["notification_type"] is NotificationType.LEAD_RELEASED


async def test_agent_expiry_jobs_link_the_lead(recorder: _Recorder) -> None:
    from app.jobs import expire_agent_leads, remind_agent_lead_expiry

    agent, telecaller = uuid.uuid4(), uuid.uuid4()
    await expire_agent_leads._notify(
        expire_agent_leads._ExpiredLead(
            lead_id=LEAD_ID, agent_user_uuid=agent, telecaller_user_uuid=telecaller
        )
    )
    reminded = uuid.uuid4()
    await remind_agent_lead_expiry._notify(
        remind_agent_lead_expiry._Reminder(lead_id=LEAD_ID, agent_user_uuid=reminded)
    )
    assert recorder.href_for(agent) == f"/dashboard/leads/{LEAD_ID}"
    assert recorder.href_for(reminded) == f"/dashboard/leads/{LEAD_ID}"
    # The lead went back to the open pool, out of this Telecaller's reach; its
    # page says so (round 5).
    assert recorder.href_for(telecaller) == f"/dashboard/leads/{LEAD_ID}"


async def test_employee_assignment_links_the_task(recorder: _Recorder) -> None:
    from app.services.employee_assignment import (
        EmployeeAssignmentNotice,
        notify_employee_assignments,
    )

    officer, driver_officer = uuid.uuid4(), uuid.uuid4()
    await notify_employee_assignments(
        [
            EmployeeAssignmentNotice(officer, "field task", "loans", work_id=TASK_ID),
            EmployeeAssignmentNotice(driver_officer, "vehicle pickup", "real_estate"),
        ]
    )
    assert recorder.href_for(officer) == f"/dashboard/tasks/{TASK_ID}"
    assert recorder.href_for(driver_officer) == "/dashboard/vehicle-arrangements"
    # Round 6 S8: a field-work task also tells its Telecaller, on the lead.
    raiser = uuid.uuid4()
    await notify_employee_assignments(
        [
            EmployeeAssignmentNotice(
                uuid.uuid4(),
                "field task",
                "loans",
                work_id=TASK_ID,
                raiser_user_uuid=raiser,
                lead_id=LEAD_ID,
            )
        ]
    )
    assert recorder.href_for(raiser) == f"/dashboard/leads/{LEAD_ID}"
    # Round 5: a field-task notice cannot fall back to the list.
    with pytest.raises(ValueError):
        EmployeeAssignmentNotice(uuid.uuid4(), "field task", "loans")


def _team(member_role: TeamMemberRole) -> SimpleNamespace:
    return SimpleNamespace(id=TEAM_ID, member_role=member_role, business_line="loans", members=[])


def _patch_team(monkeypatch: pytest.MonkeyPatch, team: SimpleNamespace, member: Any) -> None:
    async def my_team(*_: Any) -> SimpleNamespace:
        return team

    monkeypatch.setattr("app.services.team_manager._my_team", my_team)
    monkeypatch.setattr("app.services.team_manager._member", lambda *_: member)
    monkeypatch.setattr("app.services.team_manager._reassign_in_db", _noop)


async def test_team_manager_lead_move_links_the_lead_for_both_holders(
    recorder: _Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import team_manager

    previous, target = _telecaller(), _telecaller()
    _patch_team(monkeypatch, _team(TeamMemberRole.TELECALLER), SimpleNamespace())

    async def active_target(*_: Any) -> SimpleNamespace:
        return target

    monkeypatch.setattr(team_manager, "_active_target", active_target)
    db = _FakeDb(
        {
            (Lead, LEAD_ID): _lead(LeadStatus.ASSIGNED, previous.id),
            (StaffProfile, previous.id): previous,
        }
    )
    await team_manager.reassign_lead(
        db, TEAM_ID, uuid.uuid4(), LEAD_ID, target.id, actor_uuid=uuid.uuid4(), actor_role="x"
    )
    assert recorder.href_for(target.auth_user_uuid) == f"/dashboard/leads/{LEAD_ID}"
    assert recorder.href_for(previous.auth_user_uuid) == f"/dashboard/leads/{LEAD_ID}"


async def test_team_manager_task_move_links_the_task_for_both_holders(
    recorder: _Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import team_manager

    previous, target = _telecaller(), _telecaller()
    _patch_team(monkeypatch, _team(TeamMemberRole.EMPLOYEE), SimpleNamespace())

    async def active_target(*_: Any) -> SimpleNamespace:
        return target

    monkeypatch.setattr(team_manager, "_active_target", active_target)
    task = SimpleNamespace(
        id=TASK_ID,
        status=TaskStatus.ASSIGNED,
        business_line="loans",
        assigned_employee_profile_uuid=previous.id,
    )
    db = _FakeDb({(Task, TASK_ID): task, (StaffProfile, previous.id): previous})
    await team_manager.reassign_task(
        db, TEAM_ID, uuid.uuid4(), TASK_ID, target.id, actor_uuid=uuid.uuid4(), actor_role="x"
    )
    assert recorder.href_for(target.auth_user_uuid) == f"/dashboard/tasks/{TASK_ID}"
    assert recorder.href_for(previous.auth_user_uuid) == f"/dashboard/tasks/{TASK_ID}"


async def test_team_manager_edits_link_the_record(
    recorder: _Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.models.staff_team import TeamWorkNote
    from app.services import team_manager

    holder = uuid.uuid4()
    lead = _lead(LeadStatus.ASSIGNED, uuid.uuid4())
    task = SimpleNamespace(id=TASK_ID, status=TaskStatus.ASSIGNED, business_line="loans")
    note_id = uuid.uuid4()
    note = SimpleNamespace(
        id=note_id, author_name="M", body="b", follow_up_at=None, created_at=datetime.now(UTC)
    )

    async def my_team(*_: Any) -> SimpleNamespace:
        return _team(TeamMemberRole.TELECALLER)

    async def team_lead(*_: Any) -> tuple[Any, Any]:
        return lead, SimpleNamespace()

    async def team_task(*_: Any) -> tuple[Any, Any]:
        return task, SimpleNamespace()

    async def edit_in_db(*_: Any) -> uuid.UUID:
        return note_id

    async def member_auth_uuid(*_: Any) -> uuid.UUID:
        return holder

    monkeypatch.setattr(team_manager, "_my_team", my_team)
    monkeypatch.setattr(team_manager, "_team_lead", team_lead)
    monkeypatch.setattr(team_manager, "_team_task", team_task)
    monkeypatch.setattr(team_manager, "_edit_in_db", edit_in_db)
    monkeypatch.setattr(team_manager, "_member_auth_uuid", member_auth_uuid)
    db = _FakeDb({(TeamWorkNote, note_id): note})
    now = datetime.now(UTC)
    common = {"actor_uuid": uuid.uuid4(), "actor_role": "x"}

    await team_manager.set_lead_status(db, TEAM_ID, uuid.uuid4(), LEAD_ID, "working", **common)
    await team_manager.add_note(
        db,
        TEAM_ID,
        uuid.uuid4(),
        TeamNoteCreate(body="Call back"),
        lead_id=LEAD_ID,
        now=now,
        **common,
    )
    await team_manager.update_task(
        db,
        TEAM_ID,
        uuid.uuid4(),
        TASK_ID,
        TeamTaskUpdate(cancel_reason="Not needed"),
        now=now,
        **common,
    )
    await team_manager.update_task(
        db,
        TEAM_ID,
        uuid.uuid4(),
        TASK_ID,
        TeamTaskUpdate(due_at=now + timedelta(days=1)),
        now=now,
        **common,
    )
    await team_manager.add_note(
        db,
        TEAM_ID,
        uuid.uuid4(),
        TeamNoteCreate(body="Bring ID"),
        task_id=TASK_ID,
        now=now,
        **common,
    )
    hrefs = [call["href"] for call in recorder.calls]
    assert hrefs == [
        f"/dashboard/leads/{LEAD_ID}",
        f"/dashboard/leads/{LEAD_ID}",
        f"/dashboard/tasks/{TASK_ID}",
        f"/dashboard/tasks/{TASK_ID}",
        f"/dashboard/tasks/{TASK_ID}",
    ]
    for href in hrefs:
        _assert_valid(href)
    # Round 5: a manager's status edit or note on a lead is an update, not a
    # new assignment (LEAD_ASSIGNED raises the "new lead assigned" toast).
    assert [call["notification_type"] for call in recorder.calls] == [
        NotificationType.LEAD_UPDATED,
        NotificationType.LEAD_UPDATED,
        NotificationType.TASK_ASSIGNED,
        NotificationType.TASK_ASSIGNED,
        NotificationType.TASK_ASSIGNED,
    ]


# --- Every producer, by source -----------------------------------------------------


def _kwarg(call: ast.Call, *names: str) -> ast.expr | None:
    return next((kw.value for kw in call.keywords if kw.arg in names), None)


def _callee(call: ast.Call) -> str | None:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _lead_or_task_type(node: ast.expr) -> set[str]:
    return {
        sub.attr
        for sub in ast.walk(node)
        if isinstance(sub, ast.Attribute)
        and isinstance(sub.value, ast.Name)
        and sub.value.id == "NotificationType"
        and sub.attr in _LEAD_OR_TASK_TYPES
    }


def _list_links(node: ast.expr) -> list[str]:
    """Every list destination anywhere in an href expression, branches included."""
    found = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and sub.id in _LIST_NAMES:
            found.append(sub.id)
        elif isinstance(sub, ast.Attribute) and sub.attr in _LIST_NAMES:
            found.append(sub.attr)
        elif (
            isinstance(sub, ast.Constant)
            and isinstance(sub.value, str)
            and sub.value.split("?")[0].rstrip("/") in _LIST_HREFS
        ):
            found.append(sub.value)
    return found


def _lead_and_task_producers() -> list[tuple[str, int, set[str], list[str]]]:
    """(file, line, types, list links) for each notification about a lead or task.

    Covers ``emit_notification(...)`` and direct ``Notification(...)`` rows in
    services, jobs and routes.  Seed scripts write synthetic rows that name no
    particular lead, and tests are not producers.
    """
    producers = []
    for path in sorted(_APP.rglob("*.py")):
        relative = path.relative_to(_APP).as_posix()
        if relative.startswith(("tests/", "scripts/")):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call) or _callee(call) not in {
                "emit_notification",
                "Notification",
            }:
                continue
            kind = _kwarg(call, "notification_type", "type")
            if kind is None or not (types := _lead_or_task_type(kind)):
                continue
            href = _kwarg(call, "href")
            # A lead or task notification without a link opens nothing: flag it too.
            found = _list_links(href) if href is not None else ["<no href>"]
            producers.append((relative, call.lineno, types, found))
    return producers


def test_the_source_scan_finds_every_known_lead_and_task_producer() -> None:
    # Guards the scan below against passing because it matched nothing.
    by_file: dict[str, set[str]] = {}
    for relative, _, types, _ in _lead_and_task_producers():
        by_file.setdefault(relative, set()).update(types)
    assert by_file["services/leads.py"] >= {"LEAD_ASSIGNED", "LEAD_RELEASED"}
    assert by_file["services/team_manager.py"] >= {
        "LEAD_ASSIGNED",
        "LEAD_RELEASED",
        "LEAD_UPDATED",
        "TASK_ASSIGNED",
    }
    assert by_file["jobs/expire_agent_leads.py"] >= {"AGENT_LEAD_EXPIRED", "LEAD_RELEASED"}
    assert by_file["jobs/remind_agent_lead_expiry.py"] >= {"AGENT_LEAD_EXPIRY_REMINDER"}
    assert by_file["services/employee_assignment.py"] >= {"TASK_ASSIGNED", "FIELD_WORK_UPDATED"}
    assert by_file["services/field_work.py"] >= {
        "TASK_ASSIGNED",
        "FIELD_WORK_REQUESTED",
        "FIELD_WORK_UPDATED",
    }


def test_no_lead_or_task_notification_links_a_list() -> None:
    offenders = [
        f"{relative}:{line} {sorted(types)} -> {found}"
        for relative, line, types, found in _lead_and_task_producers()
        if found
    ]
    assert offenders == []
