"""Shared response projection helpers for managed property media."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.property import Property
from app.models.property_media import PropertyMedia
from app.schemas.media_window import placement_visible
from app.schemas.properties import PropertyMediaRead
from app.services import storage


async def get_active_property(db: AsyncSession, property_id: UUID) -> Property | None:
    """Resolve a canonical active listing for an authenticated action.

    The session's RLS context still decides which rows the caller may see; the
    explicit active predicate prevents staff-visible drafts from being used as
    client action targets.
    """

    return await db.scalar(
        select(Property).where(
            Property.id == property_id,
            Property.active.is_(True),
        )
    )


async def campaign_property_images(
    db: AsyncSession, property_ids: list[UUID]
) -> dict[UUID, list[str]]:
    """Artwork for an eligible property campaign follows that campaign's own window."""
    result: dict[UUID, list[str]] = {}
    if property_ids:
        rows = await db.execute(
            select(PropertyMedia.property_uuid, PropertyMedia.object_key)
            .where(PropertyMedia.property_uuid.in_(property_ids), PropertyMedia.kind == "image")
            .order_by(PropertyMedia.position, PropertyMedia.id)
        )
        for property_id, object_key in rows:
            if url := storage.public_asset_url(object_key):
                result.setdefault(property_id, []).append(url)
    return result


def image_urls(media: dict[UUID, list[PropertyMediaRead]]) -> dict[UUID, list[str]]:
    return {
        key: [item.url for item in items if item.kind == "image"] for key, items in media.items()
    }


def cover_fields(prop: Property) -> dict:
    visible = placement_visible(prop.media_windows, "cover")
    return {
        "cover_visible": visible,
        "image": prop.image if visible else None,
        "cover_ends_at": ((prop.media_windows or {}).get("cover") or {}).get("ends_at"),
    }


async def media_by_property(
    db: AsyncSession, property_ids: list[UUID]
) -> dict[UUID, list[PropertyMediaRead]]:
    result: dict[UUID, list[PropertyMediaRead]] = {property_id: [] for property_id in property_ids}
    if not property_ids:
        return result
    rows = (
        await db.execute(
            select(PropertyMedia, Property.media_windows)
            .join(Property, Property.id == PropertyMedia.property_uuid)
            .where(PropertyMedia.property_uuid.in_(property_ids))
            .order_by(PropertyMedia.position, PropertyMedia.id)
        )
    ).all()
    for asset, windows in rows:
        key = str(asset.id)
        if not placement_visible(windows, key):
            continue
        url = storage.public_asset_url(asset.object_key)
        if url is not None:
            result.setdefault(asset.property_uuid, []).append(
                PropertyMediaRead(
                    kind=asset.kind,
                    url=url,
                    ends_at=((windows or {}).get(key) or {}).get("ends_at"),
                    content_type=asset.content_type,
                )
            )
    return result
