"""Team banners (client feedback round 5, items 2 and 3).

Internal banners whose audience follows the creator's current hierarchy (see
migration f234a2b3c4e2). Both tables are deny-all for ``api_user``: every write
and every authoring or review read goes through ``services/team_banners.py`` on
an owner session, and viewers read only through ``team_banner_feed``.
"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import ARRAY, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

CREATOR_KINDS = ("main_admin", "admin", "team_manager", "relationship_manager")
BANNER_STATUSES = ("pending_approval", "approved", "rejected", "withdrawn")
MEDIA_STATUSES = ("pending", "active", "rejected")


class TeamBannerMedia(Base):
    """One private upload, owned by the uploading staff profile and account."""

    __tablename__ = "team_banner_media"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_staff_uuid: Mapped[UUID] = mapped_column(ForeignKey("staff_profiles.id"))
    owner_user_uuid: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))
    kind: Mapped[str] = mapped_column(String(8))
    content_type: Mapped[str] = mapped_column(String(16))
    # The private staging object the browser uploads to.
    upload_key: Mapped[str] = mapped_column(String(80), unique=True)
    # The processed canonical object; set only when the upload becomes active.
    storage_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    bytes: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TeamBanner(Base):
    __tablename__ = "team_banners"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    creator_staff_uuid: Mapped[UUID] = mapped_column(ForeignKey("staff_profiles.id"))
    creator_user_uuid: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))
    # Derived by the server from the creator's live authority, never the client.
    creator_kind: Mapped[str] = mapped_column(String(24))
    business_line: Mapped[str | None] = mapped_column(String(12))
    audience_roles: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    # Team Manager banners only: a subset of the creator's teams (no FK on arrays;
    # the feed re-checks each team's manager, line and archive state live).
    team_ids: Mapped[list[UUID] | None] = mapped_column(ARRAY(PG_UUID(as_uuid=True)))
    title: Mapped[str] = mapped_column(String(80))
    body: Mapped[str | None] = mapped_column(String(200))
    cta_path: Mapped[str | None] = mapped_column(String(300))
    cta_label: Mapped[str | None] = mapped_column(String(40))
    image_media_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("team_banner_media.id", ondelete="RESTRICT")
    )
    video_media_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("team_banner_media.id", ondelete="RESTRICT")
    )
    youtube_video_id: Mapped[str | None] = mapped_column(String(11))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20))
    reviewer_user_uuid: Mapped[UUID | None] = mapped_column(ForeignKey("auth_users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(240))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
