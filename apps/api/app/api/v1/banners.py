"""Banners — Sub Admin create/edit/submit + Admin approve/reject.

Create/edit/submit run on the request session under RLS (narrow sub_admin-only
allowlist — migration a4b5c6d7e8f9). Approve/reject delegate to the bypass
service so the status flip is atomic and api_user never needs an UPDATE path for
the approval transition itself.
"""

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
    require_admin,
    require_assignment,
    require_platform_admin,
    require_sub_admin,
)
from app.db import session as db_session
from app.db.session import get_db
from app.models.audit_log import AuditAction
from app.models.banner import Banner, BannerPlacement, BannerStatus, BannerTemplate
from app.models.campaign_media import CampaignMediaAsset
from app.schemas.banners import (
    BannerCreate,
    BannerImageUploadRequest,
    BannerImageUploadResponse,
    BannerListResponse,
    BannerRead,
    BannerTemplateCreate,
    BannerTemplateListResponse,
    BannerTemplateRead,
    BannerUpdate,
    PendingBannerUpdate,
    RejectRequest,
    youtube_id_or_none,
)
from app.schemas.personalization import (
    AudienceRules,
    audience_rules_valid_for_banner,
)
from app.services import pincodes as pincode_service
from app.services.admin_powers import allowed_lines
from app.services.audit_log import record as record_audit
from app.services.banners import (
    IMAGE_MAX_BYTES,
    BannerAlreadyReviewed,
    BannerChanged,
    BannerHasReplacement,
    BannerInvalidAudience,
    BannerInvalidConfiguration,
    BannerIsLive,
    BannerNotOwned,
    UnsupportedImageType,
    approve_banner,
    archive_banner,
    create_template_version,
    delete_banner_before_live,
    presign_banner_image_upload,
    reject_banner,
    remove_banner,
    submit_banner,
    template_image_url,
    validate_banner_configuration,
)
from app.services.campaign_media import (
    CampaignMediaInvalid,
    asset_image_url,
    resolve_campaign_asset,
)
from app.services.campaign_review import enrich_review_details

media_view = require_assignment("media_sub_admin", "view", include_admin=True)
media_edit = require_assignment("media_sub_admin", "edit")
media_shared_edit = require_assignment("media_sub_admin", "edit")


async def shared_media_edit(user: CurrentUser = Depends(media_shared_edit)) -> CurrentUser:
    check_assignment_line(user, "media_sub_admin", "edit", "both")
    return user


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


def _read(banner: Banner) -> BannerRead:
    return BannerRead.model_validate(banner, from_attributes=True).model_copy(
        update={
            "image_url": asset_image_url(banner.image_key) if banner.image_key else None,
            "video_url": asset_image_url(banner.video_key) if banner.video_key else None,
        }
    )


async def _resolve_video_asset(
    db: AsyncSession,
    *,
    asset_id: UUID | None,
    business_line: str,
    placement: BannerPlacement,
) -> CampaignMediaAsset | None:
    """A banner video must be an active, processed `banner_video` asset for
    this line, on a placement that shows video. Raises 422 otherwise."""
    if asset_id is None:
        return None
    if placement not in campaign_artwork.VIDEO_PLACEMENTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This placement cannot carry a video.",
        )
    try:
        return await resolve_campaign_asset(
            db,
            asset_id=asset_id,
            business_line=business_line,
            allowed_usage_types={campaign_artwork.BANNER_VIDEO},
        )
    except CampaignMediaInvalid as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Choose an active banner video for this business line.",
        ) from exc


@router.post("", response_model=BannerRead, status_code=status.HTTP_201_CREATED)
async def create_banner(
    payload: BannerCreate,
    current_user: CurrentUser = Depends(media_edit),
    db: AsyncSession = Depends(get_db),
) -> BannerRead:
    check_assignment_line(current_user, "media_sub_admin", "edit", payload.business_line)
    try:
        template, _, _ = await validate_banner_configuration(
            db,
            placement=payload.placement,
            business_line=payload.business_line,
            template_id=payload.template_id,
            offer_id=payload.offer_id,
            property_id=payload.property_id,
            allow_legacy="placement" not in payload.model_fields_set,
            has_media_asset=payload.media_asset_id is not None,
        )
    except BannerInvalidConfiguration as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Banner placement, template, business line, linked Offer, or property is invalid."
            ),
        ) from exc
    # A public campaign draws its artwork from exactly one source: a governed
    # category template, or a Media Library asset picked (or uploaded) for this
    # campaign alone. Accepting both would leave two images competing for one
    # slot with no rule for which wins.
    if template is not None and payload.media_asset_id is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Choose either a governed template or Media Library artwork, not both.",
        )
    try:
        media_asset = await resolve_campaign_asset(
            db,
            asset_id=payload.media_asset_id,
            business_line=payload.business_line,
            allowed_usage_types=campaign_artwork.BANNER_USAGE_TYPES_BY_PLACEMENT[payload.placement],
        )
    except CampaignMediaInvalid as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Choose an active banner asset for this business line.",
        ) from exc
    video_asset = await _resolve_video_asset(
        db,
        asset_id=payload.video_media_asset_id,
        business_line=payload.business_line,
        placement=payload.placement,
    )
    youtube_id = youtube_id_or_none(payload.youtube_url)
    if youtube_id is not None and payload.placement not in campaign_artwork.VIDEO_PLACEMENTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This placement cannot carry a video.",
        )
    values = payload.model_dump(exclude={"audience_rules", "youtube_url"})
    values["media_asset_id"] = template.media_asset_id if template else payload.media_asset_id
    if template is not None:
        values["image_key"] = None
    if media_asset is not None:
        values["image_key"] = media_asset.image_ref
    values["youtube_video_id"] = youtube_id
    values["video_key"] = video_asset.image_ref if video_asset else None
    values["audience_rules"] = await _stored_audience_rules(db, payload.audience_rules)
    values["category_key"] = template.category_key if template else None
    banner = Banner(created_by_uuid=current_user.id, **values)
    db.add(banner)
    await db.flush()
    await record_audit(
        db,
        action=AuditAction.BANNER_CREATED,
        entity_type="banner",
        entity_uuid=banner.id,
        actor_uuid=current_user.id,
        actor_role=current_user.role,
        business_line=banner.business_line,
        detail={"placement": banner.placement.value},
    )
    await db.commit()
    await db.refresh(banner)
    return _read(banner)


def _template_read(template: BannerTemplate) -> BannerTemplateRead:
    image_url = template_image_url(template.image_ref, version=template.version)
    if image_url is None:  # Stored rows are constrained; fail closed for legacy corruption.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Template image is invalid."
        )
    return BannerTemplateRead(
        id=template.id,
        placement=template.placement,
        category_key=template.category_key,
        label=template.label,
        version=template.version,
        image_url=image_url,
        media_asset_id=template.media_asset_id,
        active=template.active,
        created_at=template.created_at,
    )


@router.get("/templates", response_model=BannerTemplateListResponse)
async def list_banner_templates(
    active_only: bool = True,
    current_user: CurrentUser = Depends(media_view),
    db: AsyncSession = Depends(get_db),
) -> BannerTemplateListResponse:
    stmt = select(BannerTemplate).order_by(
        BannerTemplate.placement, BannerTemplate.category_key, BannerTemplate.version.desc()
    )
    if active_only:
        stmt = stmt.where(BannerTemplate.active.is_(True))
    templates = (await db.scalars(stmt)).all()
    return BannerTemplateListResponse(templates=[_template_read(item) for item in templates])


@router.post("/templates", response_model=BannerTemplateRead, status_code=status.HTTP_201_CREATED)
async def add_banner_template_version(
    payload: BannerTemplateCreate,
    current_user: CurrentUser = Depends(shared_media_edit),
    db: AsyncSession = Depends(get_db),
) -> BannerTemplateRead:
    try:
        template = await create_template_version(
            db, payload=payload, actor_uuid=current_user.id, actor_role=current_user.role
        )
    except BannerInvalidConfiguration as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Unknown category or unsafe template image reference.",
        ) from exc
    return _template_read(template)


@router.post("/templates/image-upload-url", response_model=BannerImageUploadResponse)
async def get_template_image_upload_url(
    payload: BannerImageUploadRequest,
    current_user: CurrentUser = Depends(shared_media_edit),
) -> BannerImageUploadResponse:
    try:
        url, fields, object_key = presign_banner_image_upload(
            payload.content_type, payload.filename, template=True
        )
    except UnsupportedImageType as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image type. Use JPEG, PNG, or WEBP.",
        ) from exc
    return BannerImageUploadResponse(
        object_key=object_key, upload_url=url, fields=fields, max_bytes=IMAGE_MAX_BYTES
    )


@router.post("/image-upload-url", response_model=BannerImageUploadResponse)
async def get_banner_image_upload_url(
    payload: BannerImageUploadRequest,
    current_user: CurrentUser = Depends(media_edit),
) -> BannerImageUploadResponse:
    # No DB row yet -- a banner may not exist until after the image is
    # picked (create_banner takes image_key as a plain field). The key
    # itself is the only thing that needs to exist ahead of time.
    try:
        url, fields, object_key = presign_banner_image_upload(
            payload.content_type, payload.filename
        )
    except UnsupportedImageType as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image type. Use JPEG, PNG, or WEBP.",
        ) from exc
    return BannerImageUploadResponse(
        object_key=object_key,
        upload_url=url,
        fields=fields,
        max_bytes=IMAGE_MAX_BYTES,
    )


@router.get("", response_model=BannerListResponse)
async def list_banners(
    status_filter: BannerStatus | None = None,
    current_user: CurrentUser = Depends(media_record_reader),
    db: AsyncSession = Depends(get_db),
) -> BannerListResponse:
    # RLS scopes the rows: sub_admin and admin see the shared queue, anyone else
    # sees nothing. Newest first.
    stmt = select(Banner).where(Banner.removed_at.is_(None)).order_by(Banner.created_at.desc())
    if status_filter is not None:
        stmt = stmt.where(Banner.status == status_filter)
    rows = (await db.execute(stmt)).scalars().all()
    records = [_read(r) for r in rows]
    if current_user.role == "admin":
        await enrich_review_details(db, records, AuditAction.BANNER_SUBMITTED)
    return BannerListResponse(banners=records)


@router.get("/{banner_id}", response_model=BannerRead)
async def get_banner(
    banner_id: UUID,
    current_user: CurrentUser = Depends(media_record_reader),
    db: AsyncSession = Depends(get_db),
) -> BannerRead:
    banner = await db.scalar(
        select(Banner).where(Banner.id == banner_id, Banner.removed_at.is_(None))
    )
    if banner is None:
        # 404, never 403: an RLS-filtered row is indistinguishable from missing.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found.")
    result = _read(banner)
    if current_user.role == "admin":
        await enrich_review_details(db, [result], AuditAction.BANNER_SUBMITTED)
    return result


@router.patch("/{banner_id}", response_model=BannerRead)
async def update_banner(
    banner_id: UUID,
    payload: BannerUpdate,
    current_user: CurrentUser = Depends(media_edit),
    db: AsyncSession = Depends(get_db),
) -> BannerRead:
    visible_banner = await db.scalar(
        select(Banner).where(Banner.id == banner_id, Banner.removed_at.is_(None))
    )
    if visible_banner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found.")
    # RLS and this application guard both restrict mutation to draft/rejected
    # rows. The queue is intentionally shared across the Sub Admin team, so
    # authorship is audit provenance rather than an edit-authorization boundary.
    check_assignment_line(current_user, "media_sub_admin", "edit", visible_banner.business_line)
    if visible_banner.status not in (BannerStatus.DRAFT, BannerStatus.REJECTED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This banner cannot be edited from its current status.",
        )
    banner = await db.scalar(
        select(Banner).where(Banner.id == banner_id, Banner.removed_at.is_(None)).with_for_update()
    )
    if banner is None or banner.status not in (BannerStatus.DRAFT, BannerStatus.REJECTED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This campaign changed after you opened it. Refresh before saving.",
        )
    return await _save_banner_edit(db, current_user, banner, payload)


@router.patch("/{banner_id}/review", response_model=BannerRead)
async def edit_pending(
    banner_id: UUID,
    payload: PendingBannerUpdate,
    current_user: CurrentUser = Depends(require_admin),
) -> BannerRead:
    permitted = allowed_lines(current_user, "banners.approve")
    async with db_session.AsyncSessionLocal() as db:
        stmt = select(Banner).where(Banner.id == banner_id, Banner.removed_at.is_(None))
        if permitted is not None:
            visible = permitted | ({"both"} if {"loans", "real_estate"} <= permitted else set())
            stmt = stmt.where(Banner.business_line.in_(visible))
        banner = await db.scalar(stmt.with_for_update())
        if banner is None:
            raise HTTPException(404, "Banner not found.")
        if banner.status != BannerStatus.PENDING_APPROVAL:
            raise HTTPException(409, "Only banners awaiting approval can be edited here.")
        result = await _save_banner_edit(db, current_user, banner, payload)
        await enrich_review_details(db, [result], AuditAction.BANNER_SUBMITTED)
        return result


async def _save_banner_edit(
    db: AsyncSession, current_user: CurrentUser, banner: Banner, payload: BannerUpdate
) -> BannerRead:
    prospective_template_id = (
        payload.template_id if "template_id" in payload.model_fields_set else banner.template_id
    )
    prospective_offer_id = (
        payload.offer_id if "offer_id" in payload.model_fields_set else banner.offer_id
    )
    prospective_property_id = (
        payload.property_id if "property_id" in payload.model_fields_set else banner.property_id
    )
    prospective_media_asset_id = (
        payload.media_asset_id
        if "media_asset_id" in payload.model_fields_set
        else (None if banner.template_id else banner.media_asset_id)
    )
    try:
        template, _, _ = await validate_banner_configuration(
            db,
            placement=banner.placement,
            business_line=banner.business_line,
            template_id=prospective_template_id,
            offer_id=prospective_offer_id,
            property_id=prospective_property_id,
            # The legacy escape hatch exists for rows written before placements
            # and templates existed. A media-backed campaign also has no
            # template or category, so it must be excluded explicitly --
            # otherwise clearing media_asset_id would leave a public banner
            # with no artwork at all.
            allow_legacy=(
                banner.template_id is None
                and banner.category_key is None
                and banner.media_asset_id is None
            ),
            has_media_asset=prospective_media_asset_id is not None,
        )
    except BannerInvalidConfiguration as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Banner placement, template, business line, linked Offer, or property is invalid."
            ),
        ) from exc
    if template is not None and prospective_media_asset_id is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Choose either a governed template or Media Library artwork, not both.",
        )
    media_asset = None
    if "media_asset_id" in payload.model_fields_set:
        try:
            media_asset = await resolve_campaign_asset(
                db,
                asset_id=prospective_media_asset_id,
                business_line=banner.business_line,
                allowed_usage_types=campaign_artwork.BANNER_USAGE_TYPES_BY_PLACEMENT[
                    banner.placement
                ],
            )
        except CampaignMediaInvalid as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Choose an active banner asset for this business line.",
            ) from exc
    if payload.expected_version is not None and payload.expected_version != banner.version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This campaign changed after you opened it. Refresh before saving.",
        )
    video_asset = None
    if "video_media_asset_id" in payload.model_fields_set:
        video_asset = await _resolve_video_asset(
            db,
            asset_id=payload.video_media_asset_id,
            business_line=banner.business_line,
            placement=banner.placement,
        )
    youtube_id = (
        youtube_id_or_none(payload.youtube_url)
        if "youtube_url" in payload.model_fields_set
        else banner.youtube_video_id
    )
    if youtube_id is not None and banner.placement not in campaign_artwork.VIDEO_PLACEMENTS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This placement cannot carry a video.",
        )
    values = payload.model_dump(
        exclude_unset=True, exclude={"audience_rules", "expected_version", "youtube_url"}
    )
    if "audience_rules" in payload.model_fields_set and payload.audience_rules is not None:
        values["audience_rules"] = await _stored_audience_rules(db, payload.audience_rules)
    if "media_asset_id" in payload.model_fields_set:
        values["image_key"] = media_asset.image_ref if media_asset else None
    # One video source at a time: choosing either replaces the other.
    if "youtube_url" in payload.model_fields_set:
        values["youtube_video_id"] = youtube_id
        if youtube_id is not None:
            values["video_media_asset_id"] = None
            values["video_key"] = None
    if "video_media_asset_id" in payload.model_fields_set:
        values["video_key"] = video_asset.image_ref if video_asset else None
        if video_asset is not None:
            values["youtube_video_id"] = None
    # Template-backed campaigns mirror the template's asset; media-backed ones
    # keep the asset the author chose. Only the template branch may overwrite it.
    if template is not None:
        values["media_asset_id"] = template.media_asset_id
        values["image_key"] = None
    for field, value in values.items():
        setattr(banner, field, value)
    if banner.starts_at and banner.ends_at and banner.ends_at <= banner.starts_at:
        raise HTTPException(422, "End must be after start.")
    banner.category_key = template.category_key if template else None
    try:
        rules = AudienceRules.model_validate(banner.audience_rules)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This banner has invalid audience rules.",
        ) from exc
    if not audience_rules_valid_for_banner(banner.banner_type, rules):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Personalized banners require at least one user type."
                if banner.banner_type == "personalized"
                else "Default and action banners cannot carry audience rules."
            ),
        )
    await record_audit(
        db,
        action=AuditAction.BANNER_UPDATED,
        entity_type="banner",
        entity_uuid=banner.id,
        actor_uuid=current_user.id,
        actor_role=current_user.role,
        business_line=banner.business_line,
        detail={"placement": banner.placement.value},
    )
    banner.version += 1
    await db.commit()
    await db.refresh(banner)
    return _read(banner)


@router.post("/{banner_id}/submit", response_model=BannerRead)
async def submit(
    banner_id: UUID,
    current_user: CurrentUser = Depends(media_edit),
    db: AsyncSession = Depends(get_db),
) -> BannerRead:
    try:
        banner = await submit_banner(banner_id, current_user.id, db, can_manage_any=True)
    except BannerNotOwned as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only submit banners you created.",
        ) from exc
    except BannerAlreadyReviewed as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This banner cannot be submitted from its current status.",
        ) from exc
    except BannerInvalidAudience as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This banner has invalid audience rules.",
        ) from exc
    except BannerInvalidConfiguration as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This banner no longer has a valid active template or Offer.",
        ) from exc
    if banner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found.")
    return _read(banner)


_LIVE_NEEDS_ADMIN = "Live banners can only be taken down by an Admin."


@router.delete("/{banner_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_banner_draft(  # name kept: it is the published operationId
    banner_id: UUID,
    current_user: CurrentUser = Depends(media_edit),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Sub Admin hard-deletes a banner until it goes live (draft, pending
    approval, rejected or approved). Live banners come down only through the
    Admin's soft Remove; archived and removed rows are kept."""
    try:
        deleted = await delete_banner_before_live(db, banner_id, current_user.id, current_user.role)
    except BannerIsLive as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_LIVE_NEEDS_ADMIN) from exc
    except BannerAlreadyReviewed as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Archived banners are kept for the record and cannot be deleted.",
        ) from exc
    except BannerHasReplacement as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another campaign is set to replace this banner. Delete that one first.",
        ) from exc
    except BannerChanged as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This banner changed after you opened it. Refresh and try again.",
        ) from exc
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found.")


@router.post("/{banner_id}/archive", response_model=BannerRead)
async def archive(
    banner_id: UUID,
    current_user: CurrentUser = Depends(require_sub_admin),
) -> BannerRead:
    try:
        banner = await archive_banner(banner_id, current_user.id, current_user.role)
    except BannerIsLive as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_LIVE_NEEDS_ADMIN) from exc
    except BannerAlreadyReviewed as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This banner cannot be archived from its current status.",
        ) from exc
    if banner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found.")
    return _read(banner)


@router.post("/{banner_id}/remove", response_model=BannerRead)
async def remove(
    banner_id: UUID,
    payload: RejectRequest,
    current_user: CurrentUser = Depends(require_platform_admin),
) -> BannerRead:
    banner = await remove_banner(
        banner_id,
        current_user.id,
        payload.note,
        permitted_lines=allowed_lines(current_user, "banners.remove"),
    )
    if banner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found.")
    return _read(banner)


@router.post(
    "/{banner_id}/replacement", response_model=BannerRead, status_code=status.HTTP_201_CREATED
)
async def create_replacement(
    banner_id: UUID,
    current_user: CurrentUser = Depends(media_edit),
    db: AsyncSession = Depends(get_db),
) -> BannerRead:
    source = await db.scalar(select(Banner).where(Banner.id == banner_id))
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found.")
    check_assignment_line(current_user, "media_sub_admin", "edit", source.business_line)
    if source.status not in (BannerStatus.APPROVED, BannerStatus.LIVE, BannerStatus.ARCHIVED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only reviewed banners can be used as a replacement source.",
        )
    template_id = source.template_id
    if source.category_key is not None:
        active_template = await db.scalar(
            select(BannerTemplate).where(
                BannerTemplate.placement == source.placement,
                BannerTemplate.category_key == source.category_key,
                BannerTemplate.active.is_(True),
            )
        )
        if active_template is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This category has no active template.",
            )
        template_id = active_template.id
    replacement = Banner(
        business_line=source.business_line,
        placement=source.placement,
        category_key=source.category_key,
        template_id=template_id,
        offer_id=source.offer_id,
        property_id=source.property_id,
        replaces_banner_id=source.id,
        banner_type=source.banner_type,
        title=source.title,
        subtitle=source.subtitle,
        cta_label=source.cta_label,
        image_key=source.image_key if source.template_id is None else None,
        media_asset_id=source.media_asset_id,
        youtube_video_id=source.youtube_video_id,
        video_media_asset_id=source.video_media_asset_id,
        video_key=source.video_key,
        deep_link=source.deep_link,
        audience_rules=source.audience_rules,
        priority=source.priority,
        status=BannerStatus.DRAFT,
        created_by_uuid=current_user.id,
        starts_at=None,
        ends_at=None,
    )
    db.add(replacement)
    await db.flush()
    await record_audit(
        db,
        action=AuditAction.BANNER_CREATED,
        entity_type="banner",
        entity_uuid=replacement.id,
        actor_uuid=current_user.id,
        actor_role=current_user.role,
        business_line=replacement.business_line,
        detail={"placement": replacement.placement.value, "replacement": True},
    )
    await db.commit()
    await db.refresh(replacement)
    return _read(replacement)


@router.post("/{banner_id}/approve", response_model=BannerRead)
async def approve(
    banner_id: UUID,
    expected_version: int,
    current_user: CurrentUser = Depends(require_admin),
) -> BannerRead:
    try:
        banner = await approve_banner(
            banner_id,
            current_user.id,
            permitted_lines=allowed_lines(current_user, "banners.approve"),
            expected_version=expected_version,
        )
    except BannerChanged as exc:
        raise HTTPException(
            409, "This banner changed. Review the latest version before approval."
        ) from exc
    except BannerAlreadyReviewed as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This banner has already been reviewed.",
        ) from exc
    except BannerInvalidAudience as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This banner has invalid audience rules.",
        ) from exc
    except BannerInvalidConfiguration as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This banner no longer has a valid active template or Offer.",
        ) from exc
    if banner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found.")
    return _read(banner)


@router.post("/{banner_id}/reject", response_model=BannerRead)
async def reject(
    banner_id: UUID,
    payload: RejectRequest,
    current_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> BannerRead:
    try:
        banner = await reject_banner(
            banner_id,
            current_user.id,
            payload.note,
            permitted_lines=allowed_lines(current_user, "banners.reject"),
        )
    except BannerAlreadyReviewed as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This banner has already been reviewed.",
        ) from exc
    if banner is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Banner not found.")
    return _read(banner)
