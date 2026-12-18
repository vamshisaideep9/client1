"""Team banners: hierarchy-targeted internal banners (round 5, items 2 and 3).

Who may create, and for whom (decided by the client):

* Main Admin: everyone in the staff hierarchy and every Agent, optionally only
  some roles (``audience_roles``) and/or one department. Never Clients.
* Additional Admin: the Sub Admins they supervise, those Sub Admins' team
  members and the Agents assigned to them as Relationship Manager.
* Team Manager (a Sub Admin with an active Team Manager grant): the members of
  the teams they manage in the banner's department, optionally some of them.
* Relationship Manager (a Sub Admin with an active RM grant): the Agents
  assigned to them in the banner's department.
* Telecallers, Officers, Agents and Clients cannot create banners.

Main and Additional Admin banners are approved on creation (no reviewer, audited
as ``auto_approved``) and go live at their start. Team Manager and Relationship
Manager banners wait for the Additional Admin who supervises the creator now, or
the Main Admin; nobody decides their own banner.

``team_banners`` and ``team_banner_media`` are deny-all for ``api_user``. Every
function here except :func:`feed` runs on an owner session and authorizes from
the caller's live records (active staff profile tied to the authenticated
account, Main Admin flag, ``admin_authorities``, ``sub_admin_access`` grants,
``sub_admin_supervision``, ``staff_teams``). :func:`feed` runs on the request's
RLS session and reads only through ``team_banner_feed``, which resolves the
audience from the creator's current hierarchy and returns display fields only.

Media are private uploads (``private/team-banners/``): a multipart POST with a
signed size cap to a staging key bound to the uploader's media row, then a
confirmation that scans and re-encodes the image (5 MB) or sends the MP4 through
the isolated video processor (20 MB, 60 seconds). A banner may use only active
media uploaded by its creator. Media are served only as 300-second signed links.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import UUID, uuid4

from fastapi import BackgroundTasks, HTTPException
from PIL import Image, UnidentifiedImageError
from sqlalchemy import column, exists, func, select, table, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.exc import DBAPIError

from app.cache.redis_keys import (
    TTL_TEAM_BANNER_MEDIA_PRESIGN,
    RedisCache,
    team_banner_media_presign_key,
)
from app.core.config import settings
from app.core.deps import CurrentUser
from app.models.audit_log import AuditAction
from app.models.notification import NotificationType
from app.models.profile import (
    ProfileScope,
    ProfileStatus,
    StaffProfile,
    StaffRole,
    SubAdminAccessProfile,
)
from app.models.staff_team import StaffTeam
from app.models.team_banner import TeamBanner, TeamBannerMedia
from app.models.user import User, UserStatus
from app.schemas.field_issues import FieldIssue, field_issues_error
from app.schemas.team_banners import (
    BUTTON_MESSAGE,
    IMAGE_MAX_BYTES,
    MAX_WINDOW_DAYS,
    VIDEO_MAX_BYTES,
    TeamBannerCreate,
    TeamBannerDecision,
    TeamBannerFeed,
    TeamBannerFeedItem,
    TeamBannerKindOption,
    TeamBannerMediaConfirm,
    TeamBannerMediaRead,
    TeamBannerOptions,
    TeamBannerRead,
    TeamBannerReviewItem,
    TeamBannerTeam,
    TeamBannerUpdate,
    TeamBannerUploadRequest,
    TeamBannerUploadResponse,
    TeamBannerVersion,
    missing_button_field,
)
from app.services import media_processing, storage
from app.services.audit_log import record
from app.services.notification_links import my_team_banners_href, team_banner_review_href
from app.services.notifications import emit_notification

logger = logging.getLogger(__name__)

LINES = ("loans", "real_estate")
ADMIN_KINDS = ("main_admin", "admin")
SUB_ADMIN_KINDS = ("team_manager", "relationship_manager")
AUDIENCE_ROLES = ["admin", "sub_admin", "telecaller", "employee", "agent"]
FEED_ROLES = ("admin", "sub_admin", "telecaller", "employee", "agent")
KIND_LABELS = {
    "main_admin": "Main Admin",
    "admin": "Admin",
    "team_manager": "Team Manager",
    "relationship_manager": "Relationship Manager",
}
STAGING_PREFIX = "private/team-banners/staging/"
MEDIA_PREFIX = "private/team-banners/"
_IMAGE_EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
PRESIGN_LIMIT_PER_HOUR = 20
# An upload must be confirmed within this long of asking for its upload link.
CONFIRM_WINDOW = timedelta(hours=1)
LIST_LIMIT = 100
REVIEW_LIMIT = 200

_SUPERVISION = table(
    "sub_admin_supervision",
    column("staff_id", PG_UUID(as_uuid=True)),
    column("supervisor_id", PG_UUID(as_uuid=True)),
)
_AUTHORITIES = table("admin_authorities", column("staff_id", PG_UUID(as_uuid=True)))
# Suspended and deleted accounts drop out; a pending password reset is still a
# live member of staff (as in Admin supervision and the staff hierarchy).
_LIVE_ACCOUNT = User.status.notin_((UserStatus.SUSPENDED, UserStatus.SOFT_DELETED))


@dataclass(frozen=True)
class Creator:
    kind: str
    staff_id: UUID
    user_id: UUID
    # Departments held for a Team Manager or RM kind; None for Admins.
    lines: frozenset[str] | None


class _InvalidUpload(Exception):
    pass


# ---------------------------------------------------------------------------
# Live authority
# ---------------------------------------------------------------------------


async def _staff(db, actor: CurrentUser, role: StaffRole) -> StaffProfile | None:
    """The caller's own active staff profile for ``role``, tied to their account."""
    if actor.staff_profile_uuid is None or actor.role != role.value:
        return None
    return await db.scalar(
        select(StaffProfile)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .where(
            StaffProfile.id == actor.staff_profile_uuid,
            StaffProfile.auth_user_uuid == actor.id,
            StaffProfile.role == role,
            StaffProfile.status == ProfileStatus.ACTIVE,
            _LIVE_ACCOUNT,
        )
    )


async def _admin(db, actor: CurrentUser) -> tuple[str, StaffProfile] | None:
    """``("main_admin", profile)``, ``("admin", profile)`` for an Additional
    Admin with an authority record, or None."""
    staff = await _staff(db, actor, StaffRole.ADMIN)
    if staff is None or staff.scope != ProfileScope.PLATFORM:
        return None
    if staff.is_primary_admin:
        return "main_admin", staff
    authority = await db.scalar(select(exists().where(_AUTHORITIES.c.staff_id == staff.id)))
    return ("admin", staff) if authority else None


async def _sub_admin(
    db, actor: CurrentUser
) -> tuple[StaffProfile | None, dict[str, frozenset[str]]]:
    """The caller's Sub Admin profile and the departments of each Team Manager
    or Relationship Manager grant on an active access record. A Sub Admin on
    legacy access (no record) holds neither."""
    staff = await _staff(db, actor, StaffRole.SUB_ADMIN)
    if staff is None:
        return None, {}
    access = await db.get(SubAdminAccessProfile, staff.id, populate_existing=True)
    kinds: dict[str, set[str]] = {}
    if access is not None and access.status == "active":
        for grant in access.grants or []:
            assignment, line = grant.get("assignment"), grant.get("business_line")
            if assignment in SUB_ADMIN_KINDS and line in LINES:
                kinds.setdefault(assignment, set()).add(line)
    return staff, {kind: frozenset(lines) for kind, lines in kinds.items()}


def _refused(field: str, message: str) -> HTTPException:
    """A 422 at the request field the rule is about."""
    return field_issues_error([FieldIssue((field,), message)])


async def creator_for(db, actor: CurrentUser, as_kind: str | None = None) -> Creator:
    """The kind of banner the caller may create now (never client-supplied,
    except that a Sub Admin holding both grants picks one they hold)."""
    admin = await _admin(db, actor)
    if admin is not None:
        if as_kind is not None:
            raise _refused("as_kind", "Only a Sub Admin chooses which assignment a banner is from.")
        kind, staff = admin
        return Creator(kind, staff.id, actor.id, None)
    staff, kinds = await _sub_admin(db, actor)
    if staff is not None and kinds:
        if as_kind is None:
            if len(kinds) > 1:
                raise _refused(
                    "as_kind",
                    "Choose whether this banner is from you as Team Manager or as "
                    "Relationship Manager.",
                )
            as_kind = next(iter(kinds))
        if as_kind not in kinds:
            raise HTTPException(403, "You do not hold that assignment.")
        return Creator(as_kind, staff.id, actor.id, kinds[as_kind])
    raise HTTPException(403, "Your role cannot create team banners.")


async def _uploader(db, actor: CurrentUser) -> UUID:
    """Anyone who may create a banner of some kind may upload media for it."""
    admin = await _admin(db, actor)
    if admin is not None:
        return admin[1].id
    staff, kinds = await _sub_admin(db, actor)
    if staff is not None and kinds:
        return staff.id
    raise HTTPException(403, "Your role cannot create team banners.")


async def _reviewer(db, actor: CurrentUser) -> tuple[str, StaffProfile]:
    admin = await _admin(db, actor)
    if admin is None:
        raise HTTPException(403, "Only the Main Admin or a supervising Admin reviews team banners.")
    return admin


async def _reviewer_accounts(db, creator_staff_id: UUID) -> list[UUID]:
    """The Main Admin and the Additional Admin supervising the creator now."""
    rows = await db.execute(
        text("""
        SELECT u.id FROM staff_profiles p JOIN auth_users u ON u.id = p.auth_user_uuid
        WHERE p.role = 'admin' AND p.scope = 'platform' AND p.status = 'active'
          AND u.status NOT IN ('soft_deleted', 'suspended')
          AND (p.is_primary_admin OR (
              EXISTS (SELECT 1 FROM sub_admin_supervision s
                      WHERE s.staff_id = :creator AND s.supervisor_id = p.id)
              AND EXISTS (SELECT 1 FROM admin_authorities a WHERE a.staff_id = p.id)))
          AND p.id <> :creator
        ORDER BY p.is_primary_admin DESC, u.id
        """),
        {"creator": creator_staff_id},
    )
    return [row[0] for row in rows]


# ---------------------------------------------------------------------------
# Validation and reads
# ---------------------------------------------------------------------------


async def _validate(
    db,
    creator: Creator,
    *,
    line: str | None,
    audience_roles: list[str] | None,
    team_ids: list[UUID] | None,
    image_media_id: UUID | None,
    video_media_id: UUID | None,
    starts_at: datetime,
    ends_at: datetime,
    now: datetime,
) -> None:
    if creator.kind in SUB_ADMIN_KINDS:
        if line is None:
            raise _refused("business_line", "Choose the department this banner is for.")
        if line not in (creator.lines or ()):
            raise HTTPException(403, "You do not hold this assignment in that department.")
    if audience_roles is not None and creator.kind != "main_admin":
        raise _refused("audience_roles", "Only the Main Admin chooses roles for a banner.")
    if team_ids is not None:
        if creator.kind != "team_manager":
            raise _refused("team_ids", "Only a Team Manager chooses teams for a banner.")
        found = await db.scalar(
            select(func.count())
            .select_from(StaffTeam)
            .where(
                StaffTeam.id.in_(team_ids),
                StaffTeam.manager_staff_profile_uuid == creator.staff_id,
                StaffTeam.archived_at.is_(None),
                StaffTeam.business_line == line,
            )
        )
        if found != len(team_ids):
            raise _refused("team_ids", "Choose teams you manage in this department.")
    if ends_at <= starts_at:
        raise _refused("ends_at", "The end must be after the start.")
    if ends_at - starts_at > timedelta(days=MAX_WINDOW_DAYS):
        raise _refused("ends_at", f"A banner can run for at most {MAX_WINDOW_DAYS} days.")
    if ends_at <= now:
        raise _refused("ends_at", "The end must be in the future.")
    for media_id, kind in ((image_media_id, "image"), (video_media_id, "video")):
        if media_id is None:
            continue
        media = await db.get(TeamBannerMedia, media_id, populate_existing=True)
        if (
            media is None
            or media.owner_staff_uuid != creator.staff_id
            or media.owner_user_uuid != creator.user_id
            or media.status != "active"
            or media.kind != kind
        ):
            article = "an" if kind == "image" else "a"
            raise _refused(
                f"{kind}_media_id", f"Choose {article} {kind} you uploaded and that passed checks."
            )


def _signed(key: str | None) -> str | None:
    if not key or not key.startswith(MEDIA_PREFIX) or key.startswith(STAGING_PREFIX):
        return None
    return storage.presign_preview(key)


async def _reads(db, banners: list[TeamBanner]) -> list[TeamBannerRead]:
    media_ids = {
        media_id
        for banner in banners
        for media_id in (banner.image_media_id, banner.video_media_id)
        if media_id is not None
    }
    team_ids = {team_id for banner in banners for team_id in (banner.team_ids or [])}
    keys = (
        dict(
            (
                await db.execute(
                    select(TeamBannerMedia.id, TeamBannerMedia.storage_key).where(
                        TeamBannerMedia.id.in_(media_ids)
                    )
                )
            ).all()
        )
        if media_ids
        else {}
    )
    names = (
        dict(
            (
                await db.execute(
                    select(StaffTeam.id, StaffTeam.name).where(StaffTeam.id.in_(team_ids))
                )
            ).all()
        )
        if team_ids
        else {}
    )
    reads = []
    for banner in banners:
        media_id = banner.image_media_id or banner.video_media_id
        reads.append(
            TeamBannerRead(
                id=banner.id,
                creator_kind=banner.creator_kind,
                business_line=banner.business_line,
                audience_roles=banner.audience_roles,
                teams=None
                if banner.team_ids is None
                else [
                    TeamBannerTeam(id=team_id, name=names[team_id])
                    for team_id in banner.team_ids
                    if team_id in names
                ],
                title=banner.title,
                body=banner.body,
                cta_path=banner.cta_path,
                cta_label=banner.cta_label,
                media_kind="youtube"
                if banner.youtube_video_id
                else ("image" if banner.image_media_id else "video"),
                image_media_id=banner.image_media_id,
                video_media_id=banner.video_media_id,
                media_url=_signed(keys.get(media_id)) if media_id else None,
                youtube_video_id=banner.youtube_video_id,
                starts_at=banner.starts_at,
                ends_at=banner.ends_at,
                status=banner.status,
                auto_approved=banner.creator_kind in ADMIN_KINDS,
                decision_note=banner.decision_note,
                decided_at=banner.decided_at,
                withdrawn_at=banner.withdrawn_at,
                version=banner.version,
                created_at=banner.created_at,
                updated_at=banner.updated_at,
                media_expires_in=storage.PRESIGN_EXPIRE_SECONDS,
            )
        )
    return reads


async def _locked(db, banner_id: UUID) -> TeamBanner | None:
    return await db.scalar(
        select(TeamBanner)
        .where(TeamBanner.id == banner_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _own(banner: TeamBanner | None, actor: CurrentUser) -> TeamBanner:
    if (
        banner is None
        or banner.creator_user_uuid != actor.id
        or banner.creator_staff_uuid != actor.staff_profile_uuid
    ):
        raise HTTPException(404, "Team banner not found.")
    return banner


def _check_version(banner: TeamBanner, expected: int) -> None:
    if banner.version != expected:
        raise HTTPException(409, "This banner changed. Refresh and review it again.")


async def _audit(db, actor: CurrentUser, banner: TeamBanner, action: AuditAction, **detail):
    await record(
        db,
        action=action,
        entity_type="team_banner",
        entity_uuid=banner.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=banner.business_line,
        detail={
            "creator_kind": banner.creator_kind,
            "status": banner.status,
            "version": banner.version,
            **detail,
        },
    )


# ---------------------------------------------------------------------------
# Authoring
# ---------------------------------------------------------------------------


async def options(db, actor: CurrentUser) -> TeamBannerOptions:
    admin = await _admin(db, actor)
    kinds: list[TeamBannerKindOption] = []
    if admin is not None:
        kind, _ = admin
        kinds.append(
            TeamBannerKindOption(
                kind=kind,
                lines=None,
                teams=[],
                audience_roles=AUDIENCE_ROLES if kind == "main_admin" else [],
            )
        )
    else:
        staff, held = await _sub_admin(db, actor)
        for kind in SUB_ADMIN_KINDS:
            if kind not in held:
                continue
            teams = []
            if kind == "team_manager":
                rows = await db.execute(
                    select(StaffTeam.id, StaffTeam.name)
                    .where(
                        StaffTeam.manager_staff_profile_uuid == staff.id,
                        StaffTeam.archived_at.is_(None),
                        StaffTeam.business_line.in_(sorted(held[kind])),
                    )
                    .order_by(StaffTeam.name, StaffTeam.id)
                    .limit(LIST_LIMIT)
                )
                teams = [TeamBannerTeam(id=row.id, name=row.name) for row in rows]
            kinds.append(
                TeamBannerKindOption(
                    kind=kind, lines=sorted(held[kind]), teams=teams, audience_roles=[]
                )
            )
    return TeamBannerOptions(kinds=kinds, can_review=admin is not None)


async def create(
    db, actor: CurrentUser, data: TeamBannerCreate, tasks: BackgroundTasks
) -> TeamBannerRead:
    creator = await creator_for(db, actor, data.as_kind)
    now = datetime.now(UTC)
    await _validate(
        db,
        creator,
        line=data.business_line,
        audience_roles=data.audience_roles,
        team_ids=data.team_ids,
        image_media_id=data.image_media_id,
        video_media_id=data.video_media_id,
        starts_at=data.starts_at,
        ends_at=data.ends_at,
        now=now,
    )
    auto = creator.kind in ADMIN_KINDS
    banner = TeamBanner(
        id=uuid4(),
        creator_staff_uuid=creator.staff_id,
        creator_user_uuid=creator.user_id,
        creator_kind=creator.kind,
        business_line=data.business_line,
        audience_roles=data.audience_roles,
        team_ids=data.team_ids,
        title=data.title,
        body=data.body,
        cta_path=data.cta_path,
        cta_label=data.cta_label,
        image_media_id=data.image_media_id,
        video_media_id=data.video_media_id,
        youtube_video_id=data.youtube_video_id,
        starts_at=data.starts_at,
        ends_at=data.ends_at,
        status="approved" if auto else "pending_approval",
        decided_at=now if auto else None,
        version=1,
        created_at=now,
        updated_at=now,
    )
    db.add(banner)
    await db.flush()
    await _audit(db, actor, banner, AuditAction.TEAM_BANNER_CREATED, auto_approved=auto)
    reviewers = [] if auto else await _reviewer_accounts(db, creator.staff_id)
    await db.commit()
    for user_id in reviewers:
        if user_id == actor.id:
            continue
        tasks.add_task(
            emit_notification,
            user_uuid=user_id,
            notification_type=NotificationType.TEAM_BANNER_SUBMITTED,
            title="Team banner awaiting approval",
            body=(
                f'A {KIND_LABELS[creator.kind]} banner, "{banner.title}", is waiting for your '
                "approval."
            ),
            href=team_banner_review_href(),
        )
    return (await _reads(db, [banner]))[0]


_EDITABLE = (
    "business_line",
    "audience_roles",
    "team_ids",
    "title",
    "body",
    "cta_path",
    "cta_label",
    "starts_at",
    "ends_at",
)
_MEDIA_FIELDS = {"image_media_id", "video_media_id", "youtube_url"}


async def update(db, actor: CurrentUser, banner_id: UUID, data: TeamBannerUpdate) -> TeamBannerRead:
    banner = _own(await _locked(db, banner_id), actor)
    _check_version(banner, data.expected_version)
    if banner.status != "pending_approval":
        raise HTTPException(409, "Only a banner waiting for approval can be edited.")
    creator = await creator_for(
        db, actor, banner.creator_kind if banner.creator_kind in SUB_ADMIN_KINDS else None
    )
    if creator.kind != banner.creator_kind or creator.staff_id != banner.creator_staff_uuid:
        raise HTTPException(403, "You no longer hold the assignment this banner is from.")
    sent = data.model_fields_set
    values = {name: getattr(banner, name) for name in _EDITABLE}
    values.update({name: getattr(data, name) for name in _EDITABLE if name in sent})
    media = {
        "image_media_id": banner.image_media_id,
        "video_media_id": banner.video_media_id,
        "youtube_video_id": banner.youtube_video_id,
    }
    if sent & _MEDIA_FIELDS:
        media = {
            "image_media_id": data.image_media_id,
            "video_media_id": data.video_media_id,
            "youtube_video_id": data.youtube_video_id,
        }
    if missing := missing_button_field(values["cta_path"], values["cta_label"]):
        raise _refused(missing, BUTTON_MESSAGE)
    await _validate(
        db,
        creator,
        line=values["business_line"],
        audience_roles=values["audience_roles"],
        team_ids=values["team_ids"],
        image_media_id=media["image_media_id"],
        video_media_id=media["video_media_id"],
        starts_at=values["starts_at"],
        ends_at=values["ends_at"],
        now=datetime.now(UTC),
    )
    changed = sorted(
        name for name, value in {**values, **media}.items() if getattr(banner, name) != value
    )
    for name, value in {**values, **media}.items():
        setattr(banner, name, value)
    if changed:
        banner.version += 1
        banner.updated_at = datetime.now(UTC)
        await db.flush()
        await _audit(db, actor, banner, AuditAction.TEAM_BANNER_UPDATED, fields=changed)
    await db.commit()
    return (await _reads(db, [banner]))[0]


async def withdraw(
    db, actor: CurrentUser, banner_id: UUID, data: TeamBannerVersion
) -> TeamBannerRead:
    banner = _own(await _locked(db, banner_id), actor)
    _check_version(banner, data.expected_version)
    if banner.status not in ("pending_approval", "approved"):
        raise HTTPException(409, "This banner is no longer waiting or live.")
    now = datetime.now(UTC)
    previous = banner.status
    banner.status = "withdrawn"
    banner.withdrawn_at = now
    banner.updated_at = now
    banner.version += 1
    await db.flush()
    await _audit(db, actor, banner, AuditAction.TEAM_BANNER_WITHDRAWN, previous=previous)
    await db.commit()
    return (await _reads(db, [banner]))[0]


async def mine(db, actor: CurrentUser) -> list[TeamBannerRead]:
    role = {"admin": StaffRole.ADMIN, "sub_admin": StaffRole.SUB_ADMIN}.get(actor.role)
    staff = await _staff(db, actor, role) if role else None
    if staff is None:
        raise HTTPException(403, "Your role cannot create team banners.")
    banners = (
        await db.scalars(
            select(TeamBanner)
            .where(
                TeamBanner.creator_staff_uuid == staff.id,
                TeamBanner.creator_user_uuid == actor.id,
            )
            .order_by(TeamBanner.created_at.desc(), TeamBanner.id)
            .limit(LIST_LIMIT)
        )
    ).all()
    return await _reads(db, list(banners))


# ---------------------------------------------------------------------------
# Review
# ---------------------------------------------------------------------------


async def review_queue(db, actor: CurrentUser) -> list[TeamBannerReviewItem]:
    kind, staff = await _reviewer(db, actor)
    stmt = (
        select(TeamBanner, StaffProfile.staff_code, User.first_name, User.last_name)
        .join(StaffProfile, StaffProfile.id == TeamBanner.creator_staff_uuid)
        .join(User, User.id == TeamBanner.creator_user_uuid)
        .where(
            TeamBanner.status == "pending_approval",
            TeamBanner.creator_user_uuid != actor.id,
            TeamBanner.creator_staff_uuid != staff.id,
        )
        .order_by(TeamBanner.created_at, TeamBanner.id)
        .limit(REVIEW_LIMIT)
    )
    if kind == "admin":
        stmt = stmt.where(
            TeamBanner.creator_staff_uuid.in_(
                select(_SUPERVISION.c.staff_id).where(_SUPERVISION.c.supervisor_id == staff.id)
            )
        )
    rows = (await db.execute(stmt)).all()
    reads = await _reads(db, [row[0] for row in rows])
    return [
        TeamBannerReviewItem(
            **read.model_dump(),
            creator_name=" ".join(part for part in (first, last) if part) or None,
            creator_code=code,
            creator_role_label=KIND_LABELS[read.creator_kind],
        )
        for read, (_, code, first, last) in zip(reads, rows, strict=True)
    ]


async def decide(
    db,
    actor: CurrentUser,
    banner_id: UUID,
    data: TeamBannerDecision,
    *,
    approve: bool,
    tasks: BackgroundTasks,
) -> TeamBannerRead:
    kind, staff = await _reviewer(db, actor)
    banner = await _locked(db, banner_id)
    if banner is None:
        raise HTTPException(404, "Team banner not found.")
    if banner.creator_user_uuid == actor.id or banner.creator_staff_uuid == staff.id:
        raise HTTPException(403, "You cannot decide your own banner.")
    if kind == "admin":
        # Re-read supervision now and hold it until commit, so a transfer cannot
        # interleave with the decision.
        supervises = await db.scalar(
            text(
                "SELECT true FROM sub_admin_supervision "
                "WHERE staff_id = :creator AND supervisor_id = :me FOR SHARE"
            ),
            {"creator": banner.creator_staff_uuid, "me": staff.id},
        )
        if not supervises:
            raise HTTPException(404, "Team banner not found.")
    _check_version(banner, data.expected_version)
    if banner.status != "pending_approval":
        raise HTTPException(409, "This banner has already been decided or withdrawn.")
    if not approve and data.note is None:
        raise HTTPException(422, "Add a note explaining why the banner is rejected.")
    now = datetime.now(UTC)
    if approve and banner.ends_at <= now:
        raise HTTPException(409, "This banner's end time has passed. Ask for a new banner.")
    banner.status = "approved" if approve else "rejected"
    banner.reviewer_user_uuid = actor.id
    banner.decided_at = now
    banner.decision_note = data.note
    banner.updated_at = now
    banner.version += 1
    await db.flush()
    await _audit(
        db,
        actor,
        banner,
        AuditAction.TEAM_BANNER_APPROVED if approve else AuditAction.TEAM_BANNER_REJECTED,
        reviewer="main_admin" if kind == "main_admin" else "supervising_admin",
    )
    await db.commit()
    body = (
        f'"{banner.title}" was approved and shows from its start time.'
        if approve
        else f'"{banner.title}" was rejected: {banner.decision_note}'
    )
    tasks.add_task(
        emit_notification,
        user_uuid=banner.creator_user_uuid,
        notification_type=NotificationType.TEAM_BANNER_REVIEWED,
        title="Team banner approved" if approve else "Team banner rejected",
        body=body,
        href=my_team_banners_href(),
    )
    return (await _reads(db, [banner]))[0]


# ---------------------------------------------------------------------------
# Media
# ---------------------------------------------------------------------------


async def presign_upload(
    db, cache: RedisCache, actor: CurrentUser, data: TeamBannerUploadRequest
) -> TeamBannerUploadResponse:
    staff_id = await _uploader(db, actor)
    count = await cache.incr_with_expire(
        team_banner_media_presign_key(str(actor.id)), TTL_TEAM_BANNER_MEDIA_PRESIGN
    )
    if count > PRESIGN_LIMIT_PER_HOUR:
        raise HTTPException(429, "Too many upload attempts. Try again later.")
    video = data.content_type == "video/mp4"
    max_bytes = VIDEO_MAX_BYTES if video else IMAGE_MAX_BYTES
    media_id = uuid4()
    key = f"{STAGING_PREFIX}{media_id}"
    url, fields = storage.presign_upload_post(key, data.content_type, max_bytes=max_bytes)
    db.add(
        TeamBannerMedia(
            id=media_id,
            owner_staff_uuid=staff_id,
            owner_user_uuid=actor.id,
            kind="video" if video else "image",
            content_type=data.content_type,
            upload_key=key,
            status="pending",
        )
    )
    await db.commit()
    return TeamBannerUploadResponse(
        media_id=media_id,
        upload_url=url,
        fields=fields,
        max_bytes=max_bytes,
        expires_in=storage.PRESIGN_EXPIRE_SECONDS,
    )


def _dimensions(key: str) -> tuple[int, int]:
    content = storage.read_object_bytes(key, max_bytes=IMAGE_MAX_BYTES)
    if content is None:
        raise _InvalidUpload
    try:
        with Image.open(BytesIO(content)) as image:
            image.load()
            return image.size
    except (OSError, UnidentifiedImageError) as exc:
        raise _InvalidUpload from exc


async def _delete(key: str) -> None:
    try:
        await asyncio.to_thread(storage.delete_object, key)
    except Exception:  # best effort; orphans stay under the private prefix
        logger.warning("team_banner_media.delete_failed", exc_info=True)


def _media_read(media: TeamBannerMedia) -> TeamBannerMediaRead:
    return TeamBannerMediaRead(
        id=media.id,
        kind=media.kind,
        content_type=media.content_type,
        bytes=media.bytes,
        duration_seconds=None if media.duration_ms is None else media.duration_ms // 1000,
        width=media.width,
        height=media.height,
        preview_url=_signed(media.storage_key),
        media_expires_in=storage.PRESIGN_EXPIRE_SECONDS,
    )


async def confirm_upload(
    db, actor: CurrentUser, data: TeamBannerMediaConfirm
) -> TeamBannerMediaRead:
    staff_id = await _uploader(db, actor)
    try:
        media = await db.scalar(
            select(TeamBannerMedia)
            .where(
                TeamBannerMedia.id == data.media_id,
                TeamBannerMedia.owner_user_uuid == actor.id,
                TeamBannerMedia.owner_staff_uuid == staff_id,
            )
            .with_for_update(nowait=True)
            .execution_options(populate_existing=True)
        )
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) == "55P03":
            raise HTTPException(409, "This upload is already being checked.") from None
        raise
    if media is None:
        raise HTTPException(404, "Upload not found.")
    if media.status == "active":
        return _media_read(media)
    if media.status != "pending":
        raise HTTPException(422, "This upload was rejected. Upload the file again.")
    if datetime.now(UTC) - media.created_at > CONFIRM_WINDOW:
        raise HTTPException(422, "This upload link expired. Upload the file again.")
    upload_key = media.upload_key
    video = media.kind == "video"
    cap = VIDEO_MAX_BYTES if video else IMAGE_MAX_BYTES
    name = "video.mp4" if video else f"image.{_IMAGE_EXTENSIONS[media.content_type]}"
    destination = f"{MEDIA_PREFIX}{uuid4()}/{name}"
    invalid = (
        "Upload an MP4 video of up to 60 seconds and 20 MB."
        if video
        else "Upload a JPEG, PNG or WebP image of up to 5 MB."
    )
    try:
        size = await asyncio.to_thread(storage.head_object, upload_key)
        if size is None:
            raise HTTPException(422, "Upload the file before confirming it.")
        if not 1 <= size <= cap or not await asyncio.to_thread(
            storage.content_matches_declared_type, upload_key, media.content_type
        ):
            raise _InvalidUpload
        if video:
            result = await asyncio.to_thread(
                media_processing.process_video_object,
                upload_key,
                destination,
                policy=media_processing.VideoPolicy(
                    max_bytes=cap,
                    max_duration_seconds=settings.BANNER_VIDEO_MAX_DURATION_SECONDS,
                ),
            )
            if result.duration_seconds > settings.BANNER_VIDEO_MAX_DURATION_SECONDS:
                raise _InvalidUpload
            media.bytes = result.size_bytes
            media.duration_ms = result.duration_seconds * 1000
        else:
            media.bytes = await asyncio.to_thread(
                media_processing.canonicalize_object,
                upload_key,
                destination,
                media.content_type,
                max_bytes=cap,
            )
            media.width, media.height = await asyncio.to_thread(_dimensions, destination)
    except HTTPException:
        raise
    except (
        media_processing.ScannerUnavailable,
        media_processing.MediaProcessorUnavailable,
    ) as exc:
        await _delete(destination)
        raise HTTPException(503, "Media checks are unavailable. Try again shortly.") from exc
    except (media_processing.MediaProcessingError, _InvalidUpload):
        await db.rollback()
        await db.execute(
            TeamBannerMedia.__table__.update()
            .where(TeamBannerMedia.id == data.media_id, TeamBannerMedia.status == "pending")
            .values(status="rejected", bytes=None, duration_ms=None, width=None, height=None)
        )
        await db.commit()
        await _delete(upload_key)
        await _delete(destination)
        raise HTTPException(422, invalid) from None
    except Exception as exc:
        await _delete(destination)
        raise HTTPException(502, "Could not verify the upload. Try again.") from exc
    media.storage_key = destination
    media.status = "active"
    media.confirmed_at = datetime.now(UTC)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        await _delete(destination)
        raise
    await _delete(upload_key)
    return _media_read(media)


# ---------------------------------------------------------------------------
# Feed
# ---------------------------------------------------------------------------

_FEED_SQL = text("SELECT * FROM public.team_banner_feed(:now)")


async def feed(rls_db, actor: CurrentUser) -> TeamBannerFeed:
    """The caller's live team banners through ``team_banner_feed`` on the
    request's RLS session. Clients (and any other role) get an empty list."""
    items: list[TeamBannerFeedItem] = []
    if actor.role in FEED_ROLES:
        rows = (await rls_db.execute(_FEED_SQL, {"now": datetime.now(UTC)})).mappings().all()
        for row in rows:
            url = None
            if row["media_kind"] in ("image", "video"):
                url = _signed(row["media_key"])
                if url is None:
                    continue  # never serve an unexpected object
            items.append(
                TeamBannerFeedItem(
                    id=row["id"],
                    title=row["title"],
                    body=row["body"],
                    cta_path=row["cta_path"],
                    cta_label=row["cta_label"],
                    media_kind=row["media_kind"],
                    media_url=url,
                    youtube_video_id=row["youtube_video_id"],
                    starts_at=row["starts_at"],
                    ends_at=row["ends_at"],
                )
            )
    return TeamBannerFeed(items=items, media_expires_in=storage.PRESIGN_EXPIRE_SECONDS)
