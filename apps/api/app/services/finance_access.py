"""Live, department-scoped finance permissions on the private service session."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentUser
from app.models.profile import StaffProfile, SubAdminAccessProfile
from app.models.user import User
from app.services.sub_admin_access import read_access


async def finance_access(
    db: AsyncSession,
    actor: CurrentUser,
    line: str,
    *,
    prepare=False,
    payroll=False,
    admin_only=False,
) -> StaffProfile:
    staff = await db.scalar(
        select(StaffProfile)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(
            StaffProfile.id == actor.staff_profile_uuid,
            StaffProfile.auth_user_uuid == actor.id,
            StaffProfile.role == actor.role,
            StaffProfile.scope == "platform",
            StaffProfile.status == "active",
            User.status == "active",
        )
        .with_for_update(read=True, of=StaffProfile)
    )
    if staff and staff.role == "admin" and actor.platform_scope == "true":
        if actor.admin_grants is not None:
            from app.services.admin_powers import limit_line

            limit_line(actor, actor.admin_action, line)
        return staff
    if staff and staff.role == "sub_admin" and not admin_only:
        access = read_access(
            await db.get(SubAdminAccessProfile, staff.id, with_for_update={"read": True})
        )
        if (
            access
            and line in access.lines_for("account_manager", "prepare" if prepare else "view")
            and (not payroll or line in access.lines_for("account_manager", "payroll"))
        ):
            return staff
    raise HTTPException(403, "Your current assignments do not allow this finance action.")


async def person_name(db: AsyncSession, user_id: UUID) -> str:
    name = (
        await db.execute(select(User.first_name, User.last_name).where(User.id == user_id))
    ).one_or_none()
    return " ".join(part for part in name if part).strip() if name else "Former account"
