"""Sub Admin offer authoring and Admin approval queue."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import campaign_artwork
from app.core.deps import (
    CurrentUser,
    check_assignment_line,
    get_personal_user,
    require_assignment,
    require_platform_admin,
    require_sub_admin,
    require_sub_admin_or_platform_admin,
)
from app.db.session import get_db
from app.models.audit_log import AuditAction
from app.models.offer import Offer, OfferStatus
from app.schemas.offers import (
    OfferCreate,
    OfferImageUploadRequest,
    OfferImageUploadResponse,
    OfferListResponse,
    OfferRead,
    OfferRejectRequest,
    OfferUpdate,
)
from app.schemas.personalization import AudienceRules
from app.services import pincodes as pincode_service
from app.services.audit_log import record as record_audit
from app.services.banners import IMAGE_MAX_BYTES, UnsupportedImageType, presign_banner_image_upload
from app.services.campaign_media import (
    CampaignMediaInvalid,
    asset_image_url,
    resolve_campaign_asset,
)
from app.services.campaign_review import enrich_review_details
from app.services.offers import (
    OfferIllegalTransition,
    OfferInvalidConfiguration,
    remove_offer,
    transition_offer,
)

media_view = require_assignment("media_sub_admin", "view", include_admin=True)
media_edit = require_assignment("media_sub_admin", "edit")


async def media_record_reader(user: CurrentUser = Depends(get_personal_user)) -> CurrentUser:
    if user.sub_admin_access is not None and not user.sub_admin_access.lines_for(
        "media_sub_admin", "view"
    ):
        raise HTTPException(403, detail="This operation requires a dashboard grant.")
    return user


router = APIRouter()


async def _stored_audience_rules(db: AsyncSession, rules: AudienceRules) -> dict:
    """CS-026: every pincode and city target must be on the reference list."""
    try:
        return await pincode_service.audience_rules_for_storage(db, rules)
    except pincode_service.UnknownAudiencePlaces as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Choose places from the list: {exc}.",
        ) from exc


_EDITABLE_STATUSES = (OfferStatus.DRAFT, OfferStatus.REJECTED)


def _read(offer: Offer) -> OfferRead:
    return OfferRead.model_validate(offer, from_attributes=True).model_copy(
        update={"image_url": asset_image_url(offer.image_key) if offer.image_key else None}
    )


@router.post("/image-upload-url", response_model=OfferImageUploadResponse)
async def get_offer_image_upload_url(
    payload: OfferImageUploadRequest,
    current_user: CurrentUser = Depends(media_edit),
) -> OfferImageUploadResponse:
    try:
        url, fields, object_key = presign_banner_image_upload(
            payload.content_type, payload.filename
        )
    except UnsupportedImageType as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image type. Use JPEG, PNG, or WEBP.",
        ) from exc
    return OfferImageUploadResponse(
        object_key=object_key,
        upload_url=url,
        fields=fields,
        max_bytes=IMAGE_MAX_BYTES,
    )


@router.post("", response_model=OfferRead, status_code=status.HTTP_201_CREATED)
async def create_offer(
    payload: OfferCreate,
    current_user: CurrentUser = Depends(media_edit),
    db: AsyncSession = Depends(get_db),
) -> OfferRead:
    check_assignment_line(current_user, "media_sub_admin", "edit", payload.business_line)
    try:
        media_asset = await resolve_campaign_asset(
            db,
            asset_id=payload.media_asset_id,
            business_line=payload.business_line,
            allowed_usage_types=campaign_artwork.OFFER_USAGE_TYPES,
        )
    except CampaignMediaInvalid as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Choose an active offer asset for this business line.",
        ) from exc
    values = payload.model_dump(exclude={"audience_rules"})
    if media_asset is not None:
        values["image_key"] = media_asset.image_ref
    values["audience_rules"] = await _stored_audience_rules(db, payload.audience_rules)
    offer = Offer(created_by_uuid=current_user.id, **values)
    db.add(offer)
    await db.flush()
    await record_audit(
        db,
        action=AuditAction.OFFER_CREATED,
        entity_type="offer",
        entity_uuid=offer.id,
        actor_uuid=current_user.id,
        actor_role=current_user.role,
        business_line=offer.business_line,
        detail={"status": offer.status.value},
    )
    await db.commit()
    await db.refresh(offer)
    return _read(offer)


@router.get("", response_model=OfferListResponse)
async def list_offers(
    status_filter: OfferStatus | None = None,
    current_user: CurrentUser = Depends(media_record_reader),
    db: AsyncSession = Depends(get_db),
) -> OfferListResponse:
    stmt = select(Offer).where(Offer.removed_at.is_(None)).order_by(Offer.created_at.desc())
    if status_filter is not None:
        stmt = stmt.where(Offer.status == status_filter)
    rows = (await db.execute(stmt)).scalars().all()
    records = [_read(row) for row in rows]
    if current_user.role == "admin":
        await enrich_review_details(db, records, AuditAction.OFFER_SUBMITTED)
    return OfferListResponse(offers=records)


@router.get("/{offer_id}", response_model=OfferRead)
async def get_offer(
    offer_id: UUID,
    current_user: CurrentUser = Depends(media_record_reader),
    db: AsyncSession = Depends(get_db),
) -> OfferRead:
    offer = await db.scalar(select(Offer).where(Offer.id == offer_id, Offer.removed_at.is_(None)))
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")
    result = _read(offer)
    if current_user.role == "admin":
        await enrich_review_details(db, [result], AuditAction.OFFER_SUBMITTED)
    return result


@router.patch("/{offer_id}", response_model=OfferRead)
async def update_offer(
    offer_id: UUID,
    payload: OfferUpdate,
    current_user: CurrentUser = Depends(media_edit),
    db: AsyncSession = Depends(get_db),
) -> OfferRead:
    offer = await db.scalar(
        select(Offer).where(Offer.id == offer_id, Offer.removed_at.is_(None)).with_for_update()
    )
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")
    if offer.status not in _EDITABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft or rejected offers can be edited.",
        )
    if payload.expected_version is not None and payload.expected_version != offer.version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This campaign changed after you opened it. Refresh before saving.",
        )
    media_asset = None
    if "media_asset_id" in payload.model_fields_set:
        try:
            media_asset = await resolve_campaign_asset(
                db,
                asset_id=payload.media_asset_id,
                business_line=offer.business_line,
                allowed_usage_types=campaign_artwork.OFFER_USAGE_TYPES,
            )
        except CampaignMediaInvalid as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Choose an active offer asset for this business line.",
            ) from exc
    values = payload.model_dump(exclude_unset=True, exclude={"audience_rules", "expected_version"})
    if "audience_rules" in payload.model_fields_set and payload.audience_rules is not None:
        values["audience_rules"] = await _stored_audience_rules(db, payload.audience_rules)
    if "media_asset_id" in payload.model_fields_set:
        values["image_key"] = media_asset.image_ref if media_asset else None
    for field, value in values.items():
        setattr(offer, field, value)
    if offer.starts_at and offer.ends_at and offer.ends_at <= offer.starts_at:
        raise HTTPException(422, "End must be after start.")
    if offer.discount_type == "percentage" and offer.discount_value > 100:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="discount_value cannot exceed 100 for a percentage offer.",
        )
    try:
        AudienceRules.model_validate(offer.audience_rules)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This offer has invalid audience rules.",
        ) from exc
    await record_audit(
        db,
        action=AuditAction.OFFER_UPDATED,
        entity_type="offer",
        entity_uuid=offer.id,
        actor_uuid=current_user.id,
        actor_role=current_user.role,
        business_line=offer.business_line,
        detail={"fields": sorted(values)},
    )
    offer.version += 1
    await db.commit()
    await db.refresh(offer)
    return _read(offer)


async def _transition(
    offer_id: UUID,
    target: OfferStatus,
    current_user: CurrentUser,
    db: AsyncSession,
    *,
    review_note: str | None = None,
) -> OfferRead:
    try:
        offer = await transition_offer(
            offer_id,
            current_user.id,
            current_user.role,
            target,
            db,
            review_note=review_note,
        )
    except OfferIllegalTransition as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This offer cannot move to that status from its current status.",
        ) from exc
    except OfferInvalidConfiguration as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Add a partner, HTTPS destination, coupon code, artwork, terms, and at least "
                "one audience role before review or activation."
            ),
        ) from exc
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")
    return _read(offer)


@router.post("/{offer_id}/submit", response_model=OfferRead)
async def submit(
    offer_id: UUID,
    current_user: CurrentUser = Depends(media_edit),
    db: AsyncSession = Depends(get_db),
) -> OfferRead:
    return await _transition(offer_id, OfferStatus.PENDING_APPROVAL, current_user, db)


@router.post("/{offer_id}/approve", response_model=OfferRead)
async def approve(
    offer_id: UUID,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> OfferRead:
    return await _transition(offer_id, OfferStatus.APPROVED, current_user, db)


@router.post("/{offer_id}/reject", response_model=OfferRead)
async def reject(
    offer_id: UUID,
    payload: OfferRejectRequest,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> OfferRead:
    return await _transition(
        offer_id, OfferStatus.REJECTED, current_user, db, review_note=payload.note
    )


@router.post("/{offer_id}/schedule", response_model=OfferRead)
async def schedule(
    offer_id: UUID,
    current_user: CurrentUser = Depends(require_sub_admin_or_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> OfferRead:
    return await _transition(offer_id, OfferStatus.SCHEDULED, current_user, db)


@router.post("/{offer_id}/activate", response_model=OfferRead)
async def activate(
    offer_id: UUID,
    current_user: CurrentUser = Depends(require_sub_admin_or_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> OfferRead:
    return await _transition(offer_id, OfferStatus.ACTIVE, current_user, db)


@router.post("/{offer_id}/archive", response_model=OfferRead)
async def archive(
    offer_id: UUID,
    current_user: CurrentUser = Depends(require_sub_admin),
    db: AsyncSession = Depends(get_db),
) -> OfferRead:
    return await _transition(offer_id, OfferStatus.ARCHIVED, current_user, db)


@router.delete("/{offer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_offer_draft(
    offer_id: UUID,
    current_user: CurrentUser = Depends(media_edit),
    db: AsyncSession = Depends(get_db),
) -> None:
    offer = await db.scalar(
        select(Offer).where(Offer.id == offer_id, Offer.removed_at.is_(None)).with_for_update()
    )
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")
    if offer.status != OfferStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only a never-submitted draft can be deleted.",
        )
    await record_audit(
        db,
        action=AuditAction.OFFER_DELETED,
        entity_type="offer",
        entity_uuid=offer.id,
        actor_uuid=current_user.id,
        actor_role=current_user.role,
        business_line=offer.business_line,
        detail={"mode": "draft_delete"},
    )
    await db.delete(offer)
    await db.commit()


@router.post("/{offer_id}/remove", response_model=OfferRead)
async def remove(
    offer_id: UUID,
    payload: OfferRejectRequest,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> OfferRead:
    offer = await remove_offer(offer_id, current_user.id, payload.note, db)
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")
    return _read(offer)
