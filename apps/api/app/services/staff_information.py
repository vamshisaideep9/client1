from fastapi import HTTPException
from sqlalchemy import select

from app.models.attendance import AttendanceEmployment
from app.models.audit_log import AuditAction
from app.models.payment_run import PaymentDestination
from app.models.profile import ProfileStatus, StaffProfile, StaffRole
from app.models.staff_personal_details import StaffPersonalRecord
from app.models.staff_team import StaffTeam, StaffTeamMember
from app.models.statutory_profile import StaffStatutoryProfile
from app.models.user import User
from app.schemas.staff_information import (
    MyStaffProfile,
    StaffPersonalDetails,
    StaffReportingLine,
    completed_years,
    today_ist,
)
from app.services.audit_log import record
from app.services.statutory_profiles import read_model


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
    lines = set(reporting)
    if actor.sub_admin_access and actor.sub_admin_access.status == "active":
        lines.update(grant.business_line for grant in actor.sub_admin_access.grants)
    if staff.business_line == "both":
        lines.update(("loans", "real_estate"))
    elif staff.business_line:
        lines.add(staff.business_line)
    if employment:
        lines.add(employment.business_line)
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
