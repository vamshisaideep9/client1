from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import column, func, select, table
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from app.models.attendance import AttendanceEmployment
from app.models.audit_log import AuditAction
from app.models.payment_run import PaymentDestination
from app.models.profile import (
    AgentProfile,
    ProfileStatus,
    StaffProfile,
    StaffRole,
    SubAdminAccessProfile,
)
from app.models.staff_personal_details import StaffPersonalRecord
from app.models.staff_team import StaffTeam, StaffTeamMember
from app.models.statutory_profile import StaffStatutoryProfile
from app.models.user import User, UserStatus
from app.schemas.staff_information import (
    HierarchyAgent,
    HierarchyDepartment,
    HierarchyLevel,
    HierarchyPerson,
    HierarchySubAdmin,
    HierarchyTeam,
    MyHierarchy,
    MyStaffProfile,
    StaffPersonalDetails,
    StaffReportingLine,
    completed_years,
    today_ist,
)
from app.schemas.sub_admin_access import ASSIGNMENT_ACTIONS
from app.services.audit_log import record
from app.services.statutory_profiles import read_model


def _department_lines(access, staff, employment, team_lines) -> set[str]:
    """The departments a staff member belongs to (My Profile, My Hierarchy and
    the Admin staff overview). ``access`` is that person's own Sub Admin access,
    or None."""
    lines = set(team_lines)
    if access and access.status == "active":
        lines.update(grant.business_line for grant in access.grants)
    if staff.business_line == "both":
        lines.update(("loans", "real_estate"))
    elif staff.business_line:
        lines.add(staff.business_line)
    if employment:
        lines.add(employment.business_line)
    return lines


async def my_staff_profile(db, actor, changes: StaffPersonalDetails | None = None):
    roles = (StaffRole.EMPLOYEE, StaffRole.TELECALLER, StaffRole.SUB_ADMIN)
    if actor.role not in roles:
        raise HTTPException(403, "Employee profile access required.")
    stmt = (
        select(StaffProfile, User)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(
            StaffProfile.id == actor.staff_profile_uuid,
            User.id == actor.id,
            StaffProfile.status == ProfileStatus.ACTIVE,
            StaffProfile.role == actor.role,
        )
    )
    if changes is not None:
        stmt = stmt.with_for_update(of=StaffProfile)
    result = (await db.execute(stmt)).one_or_none()
    if result is None:
        raise HTTPException(403, "Employee profile unavailable.")
    staff, user = result
    row = await db.get(StaffPersonalRecord, staff.id)
    if changes is not None:
        if changes.version != (row.version if row else 0):
            raise HTTPException(409, "Your profile has changed. Reload before saving.")
        if row is None:
            row = StaffPersonalRecord(staff_profile_uuid=staff.id, version=0)
            db.add(row)
        for key, value in changes.model_dump(
            mode="json", exclude={"version", "marriage_date"}
        ).items():
            setattr(row, key, value)
        row.marriage_date = changes.marriage_date
        row.version += 1
        await db.flush()
        await record(
            db,
            action=AuditAction.STAFF_PERSONAL_UPDATED,
            entity_type="staff_profile",
            entity_uuid=staff.id,
            actor_uuid=actor.id,
            actor_role=actor.role,
        )
    personal = (
        StaffPersonalDetails.model_validate(row, from_attributes=True)
        if row
        else StaffPersonalDetails(version=0)
    )
    employment = await db.get(AttendanceEmployment, staff.id)
    teams = (
        await db.execute(
            select(StaffTeam.business_line, StaffTeam.name, User.first_name, User.last_name)
            .select_from(StaffTeamMember)
            .join(StaffTeam, StaffTeam.id == StaffTeamMember.team_uuid)
            .join(StaffProfile, StaffProfile.id == StaffTeam.manager_staff_profile_uuid)
            .join(User, User.id == StaffProfile.auth_user_uuid)
            .where(
                StaffTeamMember.staff_profile_uuid == staff.id,
                StaffTeam.archived_at.is_(None),
                StaffProfile.status == ProfileStatus.ACTIVE,
            )
        )
    ).all()
    reporting = {line: (name, f"{first} {last}".strip()) for line, name, first, last in teams}
    hints = dict(
        (
            await db.execute(
                select(PaymentDestination.business_line, PaymentDestination.hint).where(
                    PaymentDestination.user_id == actor.id
                )
            )
        ).all()
    )
    lines = _department_lines(actor.sub_admin_access, staff, employment, reporting)
    departments = []
    for line in sorted(lines):
        team, manager = reporting.get(line, (None, None))
        departments.append(
            StaffReportingLine(
                department=line, team=team, manager=manager, payment_hint=hints.get(line)
            )
        )
    return MyStaffProfile(
        statutory=read_model(staff, user, await db.get(StaffStatutoryProfile, staff.id)),
        designation=staff.designation,
        date_of_joining=employment.start_day if employment else None,
        departments=departments,
        personal=personal,
        nominee_age=completed_years(personal.nominee.date_of_birth, today_ist())
        if personal.nominee
        else None,
    )


# ---------------------------------------------------------------------------
# Job hierarchy (GET /finance/me/hierarchy)
#
# The finance session has no row-level context, so every read below starts
# from the caller's own staff profile (validated against the authenticated
# account) and follows only that profile's teams, supervisor, Relationship
# Manager grant and supervised Sub Admins. Responses carry names, role labels,
# designations and staff/agent codes; never contacts, pay or internal ids.
# ---------------------------------------------------------------------------

HIERARCHY_LIMIT = 200
ROLE_LABELS = {
    StaffRole.ADMIN: "Admin",
    StaffRole.SUB_ADMIN: "Sub Admin",
    StaffRole.TELECALLER: "Telecaller",
    StaffRole.EMPLOYEE: "Officer",
}
_SUPERVISION = table(
    "sub_admin_supervision",
    column("staff_id", PG_UUID(as_uuid=True)),
    column("supervisor_id", PG_UUID(as_uuid=True)),
)
_NAME = func.concat_ws(" ", User.first_name, User.last_name)
# Suspended and deleted accounts drop out; a pending password reset is still a
# live member of staff (as in Admin supervision transfers).
_LIVE_ACCOUNT = User.status.notin_((UserStatus.SUSPENDED, UserStatus.SOFT_DELETED))


def _role_label(role, primary: bool) -> str:
    return "Main Admin" if primary else ROLE_LABELS.get(role, str(role))


def _person(row) -> dict:
    return {
        "name": row.name,
        "role_label": _role_label(row.role, row.is_primary_admin),
        "designation": row.designation,
        "code": row.staff_code,
    }


def _person_columns():
    return (
        StaffProfile.role,
        StaffProfile.is_primary_admin,
        StaffProfile.designation,
        StaffProfile.staff_code,
        _NAME.label("name"),
    )


async def _active_people(db, ids) -> dict:
    ids = {staff_id for staff_id in ids if staff_id is not None}
    if not ids:
        return {}
    rows = await db.execute(
        select(StaffProfile.id, *_person_columns())
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(
            StaffProfile.id.in_(list(ids)),
            StaffProfile.status == ProfileStatus.ACTIVE,
            _LIVE_ACCOUNT,
        )
    )
    return {row.id: row for row in rows}


async def _managed_teams(db, access, me_id) -> list[HierarchyTeam]:
    """Non-archived teams the Sub Admin manages on lines their grant shows."""
    lines = None if access is None else access.lines_for("team_manager", "view")
    if lines is not None and not lines:
        return []
    stmt = select(
        StaffTeam.id, StaffTeam.name, StaffTeam.business_line, StaffTeam.member_role
    ).where(StaffTeam.manager_staff_profile_uuid == me_id, StaffTeam.archived_at.is_(None))
    if lines is not None:
        stmt = stmt.where(StaffTeam.business_line.in_(sorted(lines)))
    teams = (
        await db.execute(stmt.order_by(StaffTeam.name, StaffTeam.id).limit(HIERARCHY_LIMIT))
    ).all()
    if not teams:
        return []
    ranked = (
        select(
            StaffTeamMember.team_uuid.label("team"),
            *_person_columns(),
            func.row_number()
            .over(
                partition_by=StaffTeamMember.team_uuid,
                order_by=(_NAME, StaffProfile.staff_code),
            )
            .label("rank"),
        )
        .join(StaffProfile, StaffProfile.id == StaffTeamMember.staff_profile_uuid)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(
            StaffTeamMember.team_uuid.in_([team.id for team in teams]),
            StaffProfile.status == ProfileStatus.ACTIVE,
            _LIVE_ACCOUNT,
        )
        .subquery()
    )
    members = defaultdict(list)
    for row in await db.execute(
        select(ranked).where(ranked.c.rank <= HIERARCHY_LIMIT).order_by(ranked.c.rank)
    ):
        members[row.team].append(HierarchyPerson(**_person(row)))
    return [
        HierarchyTeam(
            name=team.name,
            department=team.business_line,
            member_role=team.member_role,
            members=members[team.id],
        )
        for team in teams
    ]


async def _relationship_agents(db, access) -> dict[str, list[HierarchyAgent]]:
    """Active Agents on the Sub Admin's own Relationship Manager grant, per line."""
    if access is None or access.status != "active":
        return {}
    agents = {}
    for grant in access.grants:
        if grant.assignment != "relationship_manager" or not grant.agent_profile_ids:
            continue
        rows = await db.execute(
            select(_NAME.label("name"), AgentProfile.agent_code)
            .join(User, User.id == AgentProfile.auth_user_uuid)
            .where(
                AgentProfile.id.in_(grant.agent_profile_ids),
                AgentProfile.business_line.in_((grant.business_line, "both")),
                AgentProfile.status == ProfileStatus.ACTIVE,
                _LIVE_ACCOUNT,
            )
            .order_by(_NAME, AgentProfile.agent_code)
            .limit(HIERARCHY_LIMIT)
        )
        agents[grant.business_line] = [
            HierarchyAgent(name=row.name, code=row.agent_code) for row in rows
        ]
    return agents


async def _supervised_sub_admins(db, me_id) -> list[HierarchySubAdmin]:
    rows = await db.execute(
        select(
            _NAME.label("name"),
            StaffProfile.staff_code,
            StaffProfile.designation,
            SubAdminAccessProfile.status,
            SubAdminAccessProfile.grants,
        )
        .select_from(_SUPERVISION)
        .join(StaffProfile, StaffProfile.id == _SUPERVISION.c.staff_id)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .outerjoin(
            SubAdminAccessProfile,
            SubAdminAccessProfile.staff_profile_uuid == StaffProfile.id,
        )
        .where(
            _SUPERVISION.c.supervisor_id == me_id,
            StaffProfile.role == StaffRole.SUB_ADMIN,
            StaffProfile.status == ProfileStatus.ACTIVE,
            _LIVE_ACCOUNT,
        )
        .order_by(_NAME, StaffProfile.staff_code)
        .limit(HIERARCHY_LIMIT)
    )
    return [
        HierarchySubAdmin(
            name=row.name,
            code=row.staff_code,
            designation=row.designation,
            assignments=sorted(
                {
                    grant.get("assignment")
                    for grant in (row.grants or [])
                    if grant.get("assignment") in ASSIGNMENT_ACTIONS
                }
            )
            if row.status == "active"
            else [],
        )
        for row in rows
    ]


async def my_hierarchy(db, actor) -> MyHierarchy:
    roles = (StaffRole.EMPLOYEE, StaffRole.TELECALLER, StaffRole.SUB_ADMIN, StaffRole.ADMIN)
    if actor.role not in roles or actor.staff_profile_uuid is None:
        raise HTTPException(403, "Staff hierarchy access required.")
    me_id = actor.staff_profile_uuid
    found = (
        await db.execute(
            select(StaffProfile, _NAME)
            .join(User, User.id == StaffProfile.auth_user_uuid)
            .where(
                StaffProfile.id == me_id,
                User.id == actor.id,
                StaffProfile.role == actor.role,
                StaffProfile.status == ProfileStatus.ACTIVE,
                _LIVE_ACCOUNT,
            )
        )
    ).one_or_none()
    if found is None:
        raise HTTPException(403, "Staff profile unavailable.")
    staff, name = found
    # Same roster rule as Admin supervision (overview and the RLS read policy on
    # sub_admin_supervision): Main Admin, or an Admin on reviewed grants with
    # roster viewing. This session bypasses RLS, so the rule is applied here.
    roster = staff.role == StaffRole.ADMIN and (
        staff.is_primary_admin
        or (
            actor.admin_grants is not None
            and any(grant.action == "staff.view" for grant in actor.admin_grants)
        )
    )
    return await staff_hierarchy(db, staff, name, actor.sub_admin_access, roster=roster)


async def staff_hierarchy(db, staff, name: str, access, *, roster: bool) -> MyHierarchy:
    """The reporting chain, teams and supervised people of one staff profile.

    Shared by My Hierarchy (the caller's own profile) and the Admin staff
    overview (round 6 S5), whose service authorizes the Admin and the target
    first. ``access`` is that person's own Sub Admin access (None for legacy
    access and other roles); ``roster`` lists the Sub Admins an Admin
    supervises. Runs on the finance session, so it reads only from ``staff``.
    """
    me_id = staff.id
    admin = staff.role == StaffRole.ADMIN
    sub_admin = staff.role == StaffRole.SUB_ADMIN
    main = await db.scalar(select(StaffProfile.id).where(StaffProfile.is_primary_admin))

    # The caller's own team in each department (Telecallers and Officers).
    membership = {
        line: (team, manager)
        for line, team, manager in (
            await db.execute(
                select(
                    StaffTeam.business_line,
                    StaffTeam.name,
                    StaffTeam.manager_staff_profile_uuid,
                )
                .join(StaffTeamMember, StaffTeamMember.team_uuid == StaffTeam.id)
                .where(
                    StaffTeamMember.staff_profile_uuid == me_id,
                    StaffTeam.archived_at.is_(None),
                )
            )
        ).all()
    }
    managers = {manager for _, manager in membership.values()}
    supervised = managers | ({me_id} if sub_admin else set())
    supervisor_of = (
        dict(
            (
                await db.execute(
                    select(_SUPERVISION.c.staff_id, _SUPERVISION.c.supervisor_id).where(
                        _SUPERVISION.c.staff_id.in_(list(supervised))
                    )
                )
            ).all()
        )
        if supervised
        else {}
    )
    people = await _active_people(db, {*managers, *supervisor_of.values(), main})

    def above_sub_admin(staff_id) -> list[tuple[str, object]]:
        levels = []
        supervisor = supervisor_of.get(staff_id)
        row = people.get(supervisor)
        if supervisor != main and row is not None and row.role == StaffRole.ADMIN:
            levels.append(("Supervising Admin", supervisor))
        return [*levels, ("Main Admin", main)]

    def chain(levels) -> list[HierarchyLevel]:
        seen, result = {me_id}, []
        for relation, staff_id in levels:
            row = people.get(staff_id)
            if row is None or staff_id in seen:
                continue  # inactive, missing or repeated people are skipped
            seen.add(staff_id)
            result.append(HierarchyLevel(relation=relation, **_person(row)))
        return result

    teams = await _managed_teams(db, access, me_id) if sub_admin else []
    agents = await _relationship_agents(db, access) if sub_admin else {}
    if admin:
        lines: list[str | None] = [None]
    else:
        employment = await db.get(AttendanceEmployment, me_id)
        derived = _department_lines(
            access, staff, employment, {*membership, *(team.department for team in teams)}
        )
        lines = sorted(derived) or [None]

    departments = []
    for line in lines:
        team, manager = membership.get(line, (None, None))
        if sub_admin:
            levels = above_sub_admin(me_id)
        elif manager is not None:
            levels = [("Team Manager", manager), *above_sub_admin(manager)]
        else:
            levels = [("Main Admin", main)]
        departments.append(
            HierarchyDepartment(
                department=line,
                team=team,
                chain=chain(levels),
                teams=[item for item in teams if item.department == line],
                agents=agents.get(line, []) if line else [],
            )
        )
    return MyHierarchy(
        me=HierarchyPerson(
            name=name,
            role_label=_role_label(staff.role, staff.is_primary_admin),
            designation=staff.designation,
            code=staff.staff_code,
        ),
        departments=departments,
        sub_admins=await _supervised_sub_admins(db, me_id) if roster else [],
    )
