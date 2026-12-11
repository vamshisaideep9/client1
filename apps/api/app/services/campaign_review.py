"""Staff provenance for campaigns already authorized by the review queue's RLS read."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditAction, AuditLog
from app.models.user import User
from app.schemas.banners import BannerRead
from app.schemas.offers import OfferRead


async def enrich_review_details(
    session: AsyncSession, records: Sequence[BannerRead | OfferRead], submitted_action: AuditAction
) -> None:
    if not records:
        return
    # Use only creator/entity IDs from the scoped rows. Read precisely the name
    # and submission timestamp; the review grant does not grant user/audit browsing.
    names = {
        uid: " ".join(part for part in (first, last) if part).strip()
        for uid, first, last in await session.execute(
            select(User.id, User.first_name, User.last_name).where(
                User.id.in_({item.created_by_uuid for item in records})
            )
        )
    }
    times = dict(
        (
            await session.execute(
                select(AuditLog.entity_uuid, func.max(AuditLog.created_at))
                .where(
                    AuditLog.action == submitted_action,
                    AuditLog.entity_uuid.in_([item.id for item in records]),
                )
                .group_by(AuditLog.entity_uuid)
            )
        ).all()
    )
    for item in records:
        item.creator_name = names.get(item.created_by_uuid) or None
        item.submitted_at = times.get(item.id)
