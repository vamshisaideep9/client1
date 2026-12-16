"""Relationship Managers for Clients (client feedback round 4, slice 11).

A Relationship Manager (RM) is a Sub Admin with an active
``relationship_manager`` grant on a department. Each client profile (one per
department) has at most one RM, stored in ``client_relationship_managers``.

Who writes:

- **Automatically**, on the owner session, when a client profile has a record
  on its department (a lead bound to it, a loan application, a property deal,
  an enquiry or a site visit): ``ensure_assigned``, called from the lead
  binding paths in ``services/leads.py``. The Agent who introduced the Client
  decides first (that Agent's RM on the department); otherwise the active RM
  with the fewest clients on the department, ties broken by the RM assigned
  least recently (never assigned first) and then by staff profile id. With no
  RM the client stays unassigned. An explicit "no RM" from the Main Admin is
  never overridden.
- **The Main Admin** (``admin_set``), on their own RLS session.
- **On grant loss**: ``update_access`` releases the RM's clients on every
  department the RM no longer holds (``release_manager``): each moves to the
  least-loaded remaining RM, else becomes unassigned.
- **The backfill job** (``sweep``), on the owner session: assigns clients with
  activity and no RM, and repairs assignments whose RM was deactivated or
  deleted outside ``update_access``. Idempotent.

Every write takes the department's advisory lock
(``client-relationship:<line>``) before anything else that can block, so two
first records of one client cannot both assign, the least-loaded choice sees
every committed assignment, and a grant change cannot race an assignment to
the RM losing it. ``update_access`` takes the same locks before it locks the
Sub Admin's staff row.

Every change is audited as ``client_relationship_manager_set`` on the client
profile, with no actor when the system chose and never any contact detail.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.lead_reference import format_lead_ref
from app.core.record_reference import (
    format_application_ref,
    format_deal_ref,
    format_optional_enquiry_ref,
)
from app.models.audit_log import AuditAction, AuditLog
from app.models.client_relationship import ClientRelationshipManager, ClientRelationshipSource
from app.models.lead import Lead
from app.models.profile import (
    ClientProfile,
    ProfileStatus,
    StaffProfile,
    StaffRole,
    SubAdminAccessProfile,
)
from app.models.user import User, UserStatus
from app.schemas.client_relationships import (
    ClientRelationshipManagerName,
    ClientRelationshipManagerOption,
    ClientRelationshipManagerOptions,
    ClientRelationshipManagerRead,
    MyRelationshipManager,
    RelationshipClient,
    RelationshipClientList,
    RelationshipClientRecord,
    RelationshipClientRecords,
)
from app.schemas.sub_admin_access import RelationshipActivity, RelationshipActivityInput
from app.services.audit_log import record

logger = logging.getLogger(__name__)

LINES: tuple[str, ...] = ("loans", "real_estate")
ENTITY_TYPE = "client_profile"
_UNAVAILABLE_USER_STATUSES = (UserStatus.SOFT_DELETED, UserStatus.SUSPENDED)

# Audit reasons (``detail.reason``).
REASON_AUTO = "auto"  # the client's first records on the department
REASON_BACKFILL = "backfill"  # the backfill job
REASON_ADMIN = "admin"  # the Main Admin chose or cleared
REASON_GRANT_REMOVED = "grant_removed"  # update_access removed the RM's grant
REASON_MANAGER_UNAVAILABLE = "manager_unavailable"  # the job found the RM gone


class ClientProfileMissing(Exception):
    pass


class ClientProfileInactive(Exception):
    pass


class ClientRelationshipManagerUnavailable(Exception):
    """The chosen Sub Admin is not an active Relationship Manager on the
    client profile's department."""


@dataclass(frozen=True, slots=True)
class ManagerCandidate:
    staff_profile_id: UUID
    name: str | None
    staff_code: str
    client_count: int
    last_assigned_at: datetime | None


def _display_name(first: str | None, last: str | None) -> str | None:
    return " ".join(part for part in (first, last) if part).strip() or None


def choose_least_loaded(
    candidates: Iterable[ManagerCandidate], *, exclude: Iterable[UUID] = ()
) -> ManagerCandidate | None:
    """The candidate with the fewest clients on the department; ties go to the
    one assigned least recently (never assigned first), then the lowest staff
    profile id."""
    excluded = set(exclude)
    pool = [item for item in candidates if item.staff_profile_id not in excluded]
    if not pool:
        return None
    return min(
        pool,
        key=lambda item: (
            item.client_count,
            item.last_assigned_at is not None,
            item.last_assigned_at or datetime.min.replace(tzinfo=UTC),
            str(item.staff_profile_id),
        ),
    )


async def lock_lines(db: AsyncSession, lines: Iterable[str]) -> None:
    """Serialise Relationship Manager writes per department, in one order."""
    for line in sorted({str(line) for line in lines} & set(LINES)):
        await db.scalar(
            select(
                func.pg_advisory_xact_lock(func.hashtextextended(f"client-relationship:{line}", 0))
            )
        )


def _rm_grant(line: str, **extra: Any) -> Any:
    return SubAdminAccessProfile.grants.contains(
        [{"assignment": "relationship_manager", "business_line": line, "actions": ["view"]} | extra]
    )


def _eligible_manager_filters(line: str) -> tuple[Any, ...]:
    return (
        StaffProfile.role == StaffRole.SUB_ADMIN,
        StaffProfile.status == ProfileStatus.ACTIVE,
        User.status.notin_(_UNAVAILABLE_USER_STATUSES),
        SubAdminAccessProfile.status == "active",
        _rm_grant(line),
    )


async def eligible_managers(db: AsyncSession, line: str) -> list[ManagerCandidate]:
    """Active Sub Admins with an active Relationship Manager grant on the
    department, with their client count and latest assignment there. On a
    request session this needs the Main Admin (``sub_admin_access`` RLS)."""
    if line not in LINES:
        return []
    assigned = ClientRelationshipManager
    client_count = (
        select(func.count())
        .select_from(assigned)
        .where(assigned.staff_profile_uuid == StaffProfile.id, assigned.business_line == line)
        .correlate(StaffProfile)
        .scalar_subquery()
    )
    last_assigned = (
        select(func.max(assigned.assigned_at))
        .where(assigned.staff_profile_uuid == StaffProfile.id, assigned.business_line == line)
        .correlate(StaffProfile)
        .scalar_subquery()
    )
    rows = await db.execute(
        select(
            StaffProfile.id,
            StaffProfile.staff_code,
            User.first_name,
            User.last_name,
            client_count.label("client_count"),
            last_assigned.label("last_assigned_at"),
        )
        .join(SubAdminAccessProfile, SubAdminAccessProfile.staff_profile_uuid == StaffProfile.id)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(*_eligible_manager_filters(line))
    )
    return [
        ManagerCandidate(
            staff_profile_id=row.id,
            name=_display_name(row.first_name, row.last_name),
            staff_code=row.staff_code,
            client_count=int(row.client_count or 0),
            last_assigned_at=row.last_assigned_at,
        )
        for row in rows.all()
    ]


async def _agent_manager(db: AsyncSession, client_profile_uuid: UUID, line: str) -> UUID | None:
    """The Relationship Manager of the Agent who introduced this client on the
    department: the Agent of the client's live Agent lead first, else the most
    recent one. Owner session (Agents' grants are read directly)."""
    agent_id = await db.scalar(
        select(Lead.origin_agent_profile_uuid)
        .where(
            Lead.client_profile_uuid == client_profile_uuid,
            Lead.business_line == line,
            Lead.origin_agent_profile_uuid.is_not(None),
        )
        .order_by(Lead.agent_expired_at.is_not(None), Lead.created_at.desc(), Lead.id)
        .limit(1)
    )
    if agent_id is None:
        return None
    return await db.scalar(
        select(StaffProfile.id)
        .join(SubAdminAccessProfile, SubAdminAccessProfile.staff_profile_uuid == StaffProfile.id)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(
            *_eligible_manager_filters(line),
            _rm_grant(line, agent_profile_ids=[str(agent_id)]),
        )
        .order_by(StaffProfile.staff_code, StaffProfile.id)
        .limit(1)
    )


async def _cleared_by_admin(db: AsyncSession, client_profile_uuid: UUID) -> bool:
    """True when the latest change was the Main Admin removing the RM."""
    detail = await db.scalar(
        select(AuditLog.detail)
        .where(
            AuditLog.action == AuditAction.CLIENT_RELATIONSHIP_MANAGER_SET,
            AuditLog.entity_type == ENTITY_TYPE,
            AuditLog.entity_uuid == client_profile_uuid,
        )
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(1)
    )
    return (
        isinstance(detail, dict)
        and detail.get("reason") == REASON_ADMIN
        and detail.get("to_staff_profile_id") is None
    )


async def _audit(
    db: AsyncSession,
    *,
    client_profile_uuid: UUID,
    line: str,
    reason: str,
    source: str | None,
    before: UUID | None,
    after: UUID | None,
    actor_id: UUID | None,
    actor_role: str | None,
) -> None:
    await record(
        db,
        action=AuditAction.CLIENT_RELATIONSHIP_MANAGER_SET,
        entity_type=ENTITY_TYPE,
        entity_uuid=client_profile_uuid,
        actor_uuid=actor_id,
        actor_role=actor_role,
        business_line=line,
        detail={
            "reason": reason,
            "source": source,
            "from_staff_profile_id": str(before) if before else None,
            "to_staff_profile_id": str(after) if after else None,
        },
    )


async def ensure_assigned(
    db: AsyncSession,
    *,
    client_profile_uuid: UUID,
    business_line: str,
    reason: str = REASON_AUTO,
) -> UUID | None:
    """Give an unassigned client profile its Relationship Manager.

    Owner session only (it reads every RM's grants and writes without an
    actor); never commits. A no-op when the client already has an RM, the
    Main Admin removed it, the profile or account is not active, or no RM is
    available on the department."""
    if business_line not in LINES:
        return None
    # The caller's pending lead binding must be visible to the Agent lookup.
    await db.flush()
    await lock_lines(db, (business_line,))
    current = await db.scalar(
        select(ClientRelationshipManager.staff_profile_uuid).where(
            ClientRelationshipManager.client_profile_uuid == client_profile_uuid
        )
    )
    if current is not None:
        return current
    profile = await db.get(ClientProfile, client_profile_uuid)
    if (
        profile is None
        or profile.business_line != business_line
        or profile.status != ProfileStatus.ACTIVE
    ):
        return None
    owner = await db.get(User, profile.auth_user_uuid)
    if owner is None or owner.status in _UNAVAILABLE_USER_STATUSES:
        return None
    if await _cleared_by_admin(db, client_profile_uuid):
        return None

    staff_id = await _agent_manager(db, client_profile_uuid, business_line)
    source = ClientRelationshipSource.AGENT
    if staff_id is None:
        choice = choose_least_loaded(await eligible_managers(db, business_line))
        if choice is None:
            return None
        staff_id, source = choice.staff_profile_id, ClientRelationshipSource.AUTO
    db.add(
        ClientRelationshipManager(
            client_profile_uuid=client_profile_uuid,
            staff_profile_uuid=staff_id,
            business_line=business_line,
            source=source.value,
            assigned_by=None,
        )
    )
    await db.flush()
    await _audit(
        db,
        client_profile_uuid=client_profile_uuid,
        line=business_line,
        reason=reason,
        source=source.value,
        before=None,
        after=staff_id,
        actor_id=None,
        actor_role=None,
    )
    return staff_id


async def ensure_assigned_best_effort(
    db: AsyncSession, *, client_profile_uuid: UUID, business_line: str
) -> UUID | None:
    """``ensure_assigned`` for the client journeys (registration, applications,
    enquiries, site visits, deals): a database failure here rolls back only its
    savepoint and is logged, so it never fails the client's own request. The
    backfill job assigns the client later."""
    # Flush the caller's own changes outside the savepoint, so their errors
    # surface to the caller rather than being swallowed here.
    await db.flush()
    try:
        async with db.begin_nested():
            return await ensure_assigned(
                db, client_profile_uuid=client_profile_uuid, business_line=business_line
            )
    except SQLAlchemyError:
        logger.warning(
            "client_relationship.auto_assign_failed client_profile=%s line=%s",
            client_profile_uuid,
            business_line,
            exc_info=True,
        )
        return None


async def _reassign_rows(
    db: AsyncSession,
    rows: list[ClientRelationshipManager],
    *,
    line: str,
    leaving: UUID,
    reason: str,
    actor_id: UUID | None,
    actor_role: str | None,
) -> int:
    """Move each row off ``leaving`` to the least-loaded remaining RM on the
    department, else delete it. The caller holds the department lock."""
    pool = {
        item.staff_profile_id: item
        for item in await eligible_managers(db, line)
        if item.staff_profile_id != leaving
    }
    now = datetime.now(UTC)
    for row in rows:
        choice = choose_least_loaded(pool.values())
        if choice is None:
            await db.delete(row)
            after = None
        else:
            row.staff_profile_uuid = choice.staff_profile_id
            row.source = ClientRelationshipSource.AUTO.value
            row.assigned_by = None
            row.assigned_at = now
            pool[choice.staff_profile_id] = replace(
                choice, client_count=choice.client_count + 1, last_assigned_at=now
            )
            after = choice.staff_profile_id
        await db.flush()
        await _audit(
            db,
            client_profile_uuid=row.client_profile_uuid,
            line=line,
            reason=reason,
            source=ClientRelationshipSource.AUTO.value if after else None,
            before=leaving,
            after=after,
            actor_id=actor_id,
            actor_role=actor_role,
        )
    return len(rows)


async def release_manager(
    db: AsyncSession,
    *,
    staff_id: UUID,
    lines: Iterable[str],
    actor_id: UUID,
    actor_role: str = "admin",
) -> int:
    """Release the Sub Admin's clients on ``lines`` (they no longer hold an
    active Relationship Manager grant there). Runs inside ``update_access`` on
    the Main Admin's session, which already holds the department locks.
    Never commits. Returns how many clients moved or became unassigned."""
    moved = 0
    for line in sorted(set(lines) & set(LINES)):
        rows = list(
            (
                await db.scalars(
                    select(ClientRelationshipManager)
                    .where(
                        ClientRelationshipManager.staff_profile_uuid == staff_id,
                        ClientRelationshipManager.business_line == line,
                    )
                    .order_by(
                        ClientRelationshipManager.assigned_at,
                        ClientRelationshipManager.client_profile_uuid,
                    )
                )
            ).all()
        )
        if rows:
            moved += await _reassign_rows(
                db,
                rows,
                line=line,
                leaving=staff_id,
                reason=REASON_GRANT_REMOVED,
                actor_id=actor_id,
                actor_role=actor_role,
            )
    return moved


def relationship_lines(grants: Iterable[Any], status: str) -> set[str]:
    """Departments on which a Sub Admin access state holds a Relationship
    Manager grant (none unless active)."""
    if status != "active":
        return set()
    return {grant.business_line for grant in grants if grant.assignment == "relationship_manager"}


# ---------------------------------------------------------------------------
# Main Admin
# ---------------------------------------------------------------------------


async def _client_profile(db: AsyncSession, client_profile_id: UUID) -> tuple[ClientProfile, User]:
    profile = await db.get(ClientProfile, client_profile_id, populate_existing=True)
    if profile is None or profile.business_line not in LINES:
        raise ClientProfileMissing
    owner = await db.get(User, profile.auth_user_uuid)
    if owner is None or owner.status == UserStatus.SOFT_DELETED:
        raise ClientProfileMissing
    return profile, owner


async def managers_for_profiles(
    db: AsyncSession, client_profile_ids: Iterable[UUID]
) -> dict[UUID, ClientRelationshipManagerName]:
    """Each listed client profile's RM (platform Admin session)."""
    ids = list(set(client_profile_ids))
    if not ids:
        return {}
    rows = await db.execute(
        select(
            ClientRelationshipManager.client_profile_uuid,
            StaffProfile.id,
            StaffProfile.staff_code,
            User.first_name,
            User.last_name,
        )
        .join(StaffProfile, StaffProfile.id == ClientRelationshipManager.staff_profile_uuid)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(ClientRelationshipManager.client_profile_uuid.in_(ids))
    )
    return {
        row.client_profile_uuid: ClientRelationshipManagerName(
            staff_profile_id=row.id,
            name=_display_name(row.first_name, row.last_name),
            staff_code=row.staff_code,
        )
        for row in rows.all()
    }


async def _read(db: AsyncSession, profile: ClientProfile) -> ClientRelationshipManagerRead:
    row = await db.get(ClientRelationshipManager, profile.id, populate_existing=True)
    manager = (await managers_for_profiles(db, [profile.id])).get(profile.id)
    return ClientRelationshipManagerRead(
        client_profile_id=profile.id,
        business_line=str(profile.business_line),
        relationship_manager=manager,
        source=row.source if row is not None else None,
        assigned_at=row.assigned_at if row is not None else None,
    )


async def admin_options(
    db: AsyncSession, client_profile_id: UUID
) -> ClientRelationshipManagerOptions:
    """The client profile's RM and the eligible RMs on its department, with
    their client counts. Main Admin session."""
    profile, _owner = await _client_profile(db, client_profile_id)
    current = await _read(db, profile)
    current_id = (
        current.relationship_manager.staff_profile_id if current.relationship_manager else None
    )
    options = [
        ClientRelationshipManagerOption(
            staff_profile_id=item.staff_profile_id,
            name=item.name,
            staff_code=item.staff_code,
            client_count=item.client_count,
            current=item.staff_profile_id == current_id,
        )
        for item in await eligible_managers(db, str(profile.business_line))
    ]
    options.sort(key=lambda option: ((option.name or "").lower(), option.staff_code))
    return ClientRelationshipManagerOptions(**current.model_dump(), options=options)


async def admin_set(
    db: AsyncSession,
    *,
    client_profile_id: UUID,
    sub_admin_profile_id: UUID | None,
    actor_id: UUID,
) -> ClientRelationshipManagerRead:
    """Make one RM the client profile's Relationship Manager, or remove it
    (None). Main Admin only: the route checks, and RLS lets only the Main
    Admin write. Commits."""
    profile, owner = await _client_profile(db, client_profile_id)
    line = str(profile.business_line)
    await lock_lines(db, (line,))
    row = await db.get(ClientRelationshipManager, profile.id, populate_existing=True)
    before = row.staff_profile_uuid if row is not None else None

    if sub_admin_profile_id is None:
        if row is not None:
            await db.delete(row)
            await db.flush()
        # Recorded even when nothing was assigned: the explicit "no RM"
        # keeps automatic assignment from choosing one later.
        await _audit(
            db,
            client_profile_uuid=profile.id,
            line=line,
            reason=REASON_ADMIN,
            source=None,
            before=before,
            after=None,
            actor_id=actor_id,
            actor_role="admin",
        )
        await db.commit()
        return await _read(db, profile)

    if profile.status != ProfileStatus.ACTIVE or owner.status in _UNAVAILABLE_USER_STATUSES:
        raise ClientProfileInactive
    eligible = {item.staff_profile_id for item in await eligible_managers(db, line)}
    if sub_admin_profile_id not in eligible:
        raise ClientRelationshipManagerUnavailable
    if (
        row is not None
        and row.staff_profile_uuid == sub_admin_profile_id
        and row.source == ClientRelationshipSource.ADMIN.value
    ):
        await db.commit()
        return await _read(db, profile)
    if row is None:
        db.add(
            ClientRelationshipManager(
                client_profile_uuid=profile.id,
                staff_profile_uuid=sub_admin_profile_id,
                business_line=line,
                source=ClientRelationshipSource.ADMIN.value,
                assigned_by=actor_id,
            )
        )
    else:
        row.staff_profile_uuid = sub_admin_profile_id
        row.source = ClientRelationshipSource.ADMIN.value
        row.assigned_by = actor_id
        row.assigned_at = datetime.now(UTC)
    await db.flush()
    await _audit(
        db,
        client_profile_uuid=profile.id,
        line=line,
        reason=REASON_ADMIN,
        source=ClientRelationshipSource.ADMIN.value,
        before=before,
        after=sub_admin_profile_id,
        actor_id=actor_id,
        actor_role="admin",
    )
    await db.commit()
    return await _read(db, profile)


# ---------------------------------------------------------------------------
# Relationship Manager reads (confined SECURITY DEFINER functions)
# ---------------------------------------------------------------------------

_CLIENTS_SQL = text(
    "SELECT * FROM public.relationship_clients("
    "CAST(:search AS text), CAST(:line AS text), CAST(:client AS uuid), "
    "CAST(:limit AS integer), CAST(:offset AS integer))"
)


def _client(row: Any) -> RelationshipClient:
    return RelationshipClient(
        id=row.id,
        name=row.name,
        customer_code=row.customer_code,
        mobile=row.mobile,
        business_line=row.business_line,
        lead_count=row.lead_count,
        application_count=row.application_count,
        deal_count=row.deal_count,
        enquiry_count=row.enquiry_count,
        latest_kind=row.latest_kind,
        latest_status=row.latest_status,
        latest_at=row.latest_at,
        assigned_at=row.assigned_at,
    )


async def list_clients(
    db: AsyncSession,
    *,
    search: str | None,
    line: str | None,
    limit: int,
    offset: int,
) -> RelationshipClientList:
    """The calling RM's clients, newest activity first."""
    params = {"search": search or None, "line": line, "client": None}
    rows = (await db.execute(_CLIENTS_SQL, {**params, "limit": limit, "offset": offset})).all()
    if rows:
        total = int(rows[0].total_count)
    elif offset > 0:
        probe = (await db.execute(_CLIENTS_SQL, {**params, "limit": 1, "offset": 0})).first()
        total = int(probe.total_count) if probe is not None else 0
    else:
        total = 0
    return RelationshipClientList(clients=[_client(row) for row in rows], total=total)


async def can_access(db: AsyncSession, client_profile_id: UUID, action: str) -> bool:
    return bool(
        await db.scalar(
            text("SELECT public.client_relationship_can_access(:client, :action)"),
            {"client": client_profile_id, "action": action},
        )
    )


def _record_ref(kind: str, number: int | None, category: str | None) -> str | None:
    if number is None:
        return None
    if kind == "lead":
        return format_lead_ref(number)
    if kind == "loan_application":
        return format_application_ref(number)
    if kind == "property_deal":
        return format_deal_ref(number)
    if kind == "service_enquiry":
        return format_optional_enquiry_ref(category, number)
    return None


async def client_records(
    db: AsyncSession, client_profile_id: UUID
) -> RelationshipClientRecords | None:
    """One assigned client's summary and read-only records; None when the
    client is not assigned to the caller."""
    summary = (
        await db.execute(
            _CLIENTS_SQL,
            {"search": None, "line": None, "client": client_profile_id, "limit": 1, "offset": 0},
        )
    ).first()
    if summary is None:
        return None
    rows = (
        await db.execute(
            text("SELECT * FROM public.relationship_client_records(:client)"),
            {"client": client_profile_id},
        )
    ).all()
    return RelationshipClientRecords(
        client=_client(summary),
        records=[
            RelationshipClientRecord(
                kind=row.kind,
                id=row.id,
                ref=_record_ref(row.kind, row.ref_number, row.ref_category),
                business_line=row.business_line,
                status=row.status,
                product_label=row.product_label,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            for row in rows
        ],
    )


async def list_notes(db: AsyncSession, client_profile_id: UUID) -> list[RelationshipActivity]:
    rows = await db.execute(
        text("""
            SELECT id, kind, note, created_at
            FROM relationship_activity WHERE client_profile_id = :client
            ORDER BY created_at DESC, id DESC LIMIT 100
        """),
        {"client": client_profile_id},
    )
    return [RelationshipActivity.model_validate(row) for row in rows.mappings().all()]


async def add_note(
    db: AsyncSession,
    *,
    client_profile_id: UUID,
    staff_profile_id: UUID | None,
    payload: RelationshipActivityInput,
) -> RelationshipActivity:
    """RLS (``relationship_activity_client_insert``) re-checks the follow-up
    grant and the assignment. Commits."""
    result = await db.execute(
        text("""
            INSERT INTO relationship_activity
                (id, client_profile_id, staff_profile_id, kind, note)
            VALUES (:id, :client, :staff, :kind, :note)
            RETURNING id, kind, note, created_at
        """),
        {
            "id": uuid4(),
            "client": client_profile_id,
            "staff": staff_profile_id,
            **payload.model_dump(),
        },
    )
    item = RelationshipActivity.model_validate(result.mappings().one())
    await db.commit()
    return item


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


async def my_relationship_managers(db: AsyncSession) -> list[MyRelationshipManager]:
    """The calling Client's RM per department: name and staff code only."""
    rows = await db.execute(text("SELECT * FROM public.my_client_relationship_managers()"))
    return [
        MyRelationshipManager(
            business_line=row.business_line, name=row.name, staff_code=row.staff_code
        )
        for row in rows.all()
    ]


# ---------------------------------------------------------------------------
# Backfill and repair (owner session, idempotent)
# ---------------------------------------------------------------------------

# Assignments whose RM no longer holds an active Relationship Manager grant on
# the row's department, was deactivated or was deleted. A suspended RM keeps
# their clients (suspension is reversible), as Agents stay listed in a
# suspended RM's grants.
_ORPHANED_FROM = """
    FROM client_relationship_managers assignment
    JOIN staff_profiles staff ON staff.id = assignment.staff_profile_uuid
    JOIN auth_users manager ON manager.id = staff.auth_user_uuid
    LEFT JOIN sub_admin_access access ON access.staff_profile_uuid = staff.id
    WHERE NOT (
        staff.role::text = 'sub_admin'
        AND manager.status::text <> 'soft_deleted'
        AND staff.status::text IN ('active', 'suspended')
        AND coalesce(access.status, '') = 'active'
        AND access.grants @> jsonb_build_array(jsonb_build_object(
            'assignment', 'relationship_manager',
            'business_line', assignment.business_line::text
        ))
    )
"""
_ORPHANED_SQL = text(
    f"""
    SELECT assignment.client_profile_uuid {_ORPHANED_FROM}
      AND (CAST(:only AS uuid[]) IS NULL
           OR assignment.client_profile_uuid = ANY (CAST(:only AS uuid[])))
    ORDER BY assignment.business_line, assignment.staff_profile_uuid,
             assignment.client_profile_uuid
    LIMIT :limit
    """  # noqa: S608 - constant SQL, no interpolated input
)
_STILL_ORPHANED_SQL = text(
    f"""
    SELECT 1 {_ORPHANED_FROM} AND assignment.client_profile_uuid = :client
    """  # noqa: S608 - constant SQL, no interpolated input
)

# Active client profiles with a record on their department and no RM, on the
# departments that have an RM, skipping the Main Admin's explicit "no RM".
_UNASSIGNED_SQL = text("""
    SELECT client.id, client.business_line::text AS line
    FROM client_profiles client
    JOIN auth_users identity ON identity.id = client.auth_user_uuid
    WHERE client.status::text = 'active'
      AND identity.status::text NOT IN ('soft_deleted', 'suspended')
      AND client.business_line::text = ANY (CAST(:lines AS text[]))
      AND (CAST(:only AS uuid[]) IS NULL OR client.id = ANY (CAST(:only AS uuid[])))
      AND NOT EXISTS (
          SELECT 1 FROM client_relationship_managers assignment
          WHERE assignment.client_profile_uuid = client.id
      )
      AND (
          EXISTS (SELECT 1 FROM leads lead
                  WHERE lead.client_profile_uuid = client.id
                    AND lead.business_line = client.business_line)
          OR EXISTS (SELECT 1 FROM loan_applications application
                     WHERE application.client_profile_uuid = client.id)
          OR EXISTS (SELECT 1 FROM property_deals deal
                     WHERE deal.client_profile_uuid = client.id)
          OR EXISTS (SELECT 1 FROM financial_service_enquiries enquiry
                     WHERE enquiry.client_profile_uuid = client.id)
          OR EXISTS (SELECT 1 FROM enquiries enquiry
                     WHERE enquiry.user_uuid = client.auth_user_uuid
                       AND enquiry.business_line = client.business_line)
      )
      AND NOT EXISTS (
          SELECT 1 FROM (
              SELECT entry.detail FROM audit_log entry
              WHERE entry.action = 'client_relationship_manager_set'
                AND entry.entity_type = 'client_profile'
                AND entry.entity_uuid = client.id
              ORDER BY entry.created_at DESC, entry.id DESC
              LIMIT 1
          ) AS latest
          WHERE latest.detail ->> 'reason' = 'admin'
            AND latest.detail ->> 'to_staff_profile_id' IS NULL
      )
    ORDER BY client.created_at, client.id
    LIMIT :limit
""")

# A run handles at most this many batches of ``limit`` clients per phase; a
# larger backlog continues on the next run.
_MAX_BATCHES = 20


@dataclass(frozen=True, slots=True)
class SweepResult:
    repaired: int
    assigned: int


async def _repair_batch(db: AsyncSession, *, limit: int, only: list[UUID] | None) -> int:
    repaired = 0
    orphaned = list((await db.scalars(_ORPHANED_SQL, {"limit": limit, "only": only})).all())
    for client_profile_id in orphaned:
        row = await db.get(ClientRelationshipManager, client_profile_id, populate_existing=True)
        if row is None:
            continue
        line = str(row.business_line)
        await lock_lines(db, (line,))
        # Re-check under the lock: a concurrent change may have repaired it.
        still = await db.scalar(_STILL_ORPHANED_SQL, {"client": client_profile_id})
        row = await db.get(ClientRelationshipManager, client_profile_id, populate_existing=True)
        if row is None or still is None:
            await db.commit()
            continue
        repaired += await _reassign_rows(
            db,
            [row],
            line=line,
            leaving=row.staff_profile_uuid,
            reason=REASON_MANAGER_UNAVAILABLE,
            actor_id=None,
            actor_role=None,
        )
        await db.commit()
    return repaired


async def _assign_batch(
    db: AsyncSession, *, lines: list[str], limit: int, only: list[UUID] | None
) -> tuple[int, int]:
    candidates = (
        await db.execute(_UNASSIGNED_SQL, {"lines": lines, "limit": limit, "only": only})
    ).all()
    assigned = 0
    for client_profile_id, line in candidates:
        staff_id = await ensure_assigned(
            db, client_profile_uuid=client_profile_id, business_line=line, reason=REASON_BACKFILL
        )
        assigned += staff_id is not None
        await db.commit()
    return len(candidates), assigned


async def sweep(
    db: AsyncSession,
    *,
    limit: int = 500,
    client_profile_ids: Iterable[UUID] | None = None,
) -> SweepResult:
    """Repair orphaned assignments, then assign unassigned clients with
    activity; optionally only the given client profiles. Owner session;
    commits per client so one failure never rolls back the rest and locks are
    held briefly. A second run with nothing changed in between does nothing."""
    only = list(client_profile_ids) if client_profile_ids is not None else None
    repaired = 0
    for _ in range(_MAX_BATCHES):
        moved = await _repair_batch(db, limit=limit, only=only)
        repaired += moved
        # A full batch that moved nothing means the rest is not repairable now.
        if moved == 0 or moved < limit:
            break

    lines = [line for line in LINES if await eligible_managers(db, line)]
    await db.commit()
    assigned = 0
    if lines:
        for _ in range(_MAX_BATCHES):
            seen, done = await _assign_batch(db, lines=lines, limit=limit, only=only)
            assigned += done
            # Stop on a short batch, or when nothing in a full batch could be
            # assigned (it would be selected again).
            if seen < limit or done == 0:
                break
    return SweepResult(repaired=repaired, assigned=assigned)
