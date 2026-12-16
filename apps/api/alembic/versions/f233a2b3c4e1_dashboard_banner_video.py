"""Let signed-in dashboard banners carry a YouTube video or an uploaded MP4.

Revision ID: f233a2b3c4e1
Revises: f232a2b3c4e0

Client feedback round 5, item 3: video is allowed on the existing Client and
Agent dashboard banners (an MP4 of at most 60 seconds or a YouTube video).

banners:
  - ``ck_banners_video_public_only`` is dropped. It guarded one thing only: no
    ``youtube_video_id`` or ``video_media_asset_id`` on the ``dashboard``
    placement. Every other video invariant is a separate constraint and stays:
    ``ck_banners_single_video_source`` (at most one video source),
    ``ck_banners_youtube_video_id`` (the 11-character id pattern),
    ``ck_banners_video_key`` (only processed Media Library output under
    ``public/campaign-media/``) and ``fk_banners_video_media_asset_id``
    (RESTRICT, so an in-use video cannot be deleted).
  - The 60-second and 20 MB caps, MP4-only type and malware scan are enforced
    when a ``banner_video`` Media Library asset is created, independently of
    the banner's placement, so nothing about uploads changes here.

RLS and grants: not touched. banners policies are row-level (Sub Admin
authoring, draft/rejected-only updates, maker-checker approval), so a
dashboard video goes through the same Campaign approval as its artwork. No new
table, so no rls-exempt marker is needed.

Rollback: revert the app image first, then ``alembic downgrade -1``.
DATA LOSS ON DOWNGRADE: the original constraint cannot be restored while a
dashboard banner carries a video, so the downgrade first clears
``youtube_video_id``, ``video_media_asset_id`` and ``video_key`` on every
``dashboard`` banner (any status). The banners keep their artwork, copy,
audience and status; only the video link is lost. The Media Library
``banner_video`` assets themselves are not deleted. The constraint is then
recreated exactly as revision c3e5a7b9d1f4 defined it.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f233a2b3c4e1"
down_revision: str | None = "f232a2b3c4e0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Exactly the expression created by c3e5a7b9d1f4_banner_video.
_VIDEO_PUBLIC_ONLY = (
    "placement::text <> 'dashboard' OR (youtube_video_id IS NULL AND video_media_asset_id IS NULL)"
)

# Run before the constraint is restored; see "DATA LOSS ON DOWNGRADE" above.
CLEAR_DASHBOARD_VIDEO_SQL = (
    "UPDATE banners "
    "SET youtube_video_id = NULL, video_media_asset_id = NULL, video_key = NULL "
    "WHERE placement = 'dashboard' "
    "AND (youtube_video_id IS NOT NULL OR video_media_asset_id IS NOT NULL "
    "OR video_key IS NOT NULL)"
)


def upgrade() -> None:
    op.drop_constraint("ck_banners_video_public_only", "banners", type_="check")


def downgrade() -> None:
    op.execute(CLEAR_DASHBOARD_VIDEO_SQL)
    op.create_check_constraint("ck_banners_video_public_only", "banners", _VIDEO_PUBLIC_ONLY)
