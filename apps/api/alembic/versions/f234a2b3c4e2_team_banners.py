"""Team banners: hierarchy-targeted internal banners with Admin approval.

Revision ID: f234a2b3c4e2
Revises: f233a2b3c4e1

Client feedback round 5, item 2 (and item 3 for video). Banners "based on
teams": the creator decides the audience, and the audience is read from the
creator's CURRENT hierarchy every time the feed is read:

=================================  ==========================================
Creator                            Audience
=================================  ==========================================
Main Admin                         every active staff member and Agent
                                   (optionally only some roles and/or one
                                   department), never Clients
Additional Admin                   the Sub Admins they supervise, those Sub
                                   Admins' team members and RM Agents
Team Manager (Sub Admin grant)     members of the teams they manage
Relationship Manager (Sub Admin)   the Agents assigned to them
=================================  ==========================================

Main and Additional Admin banners are approved on creation. Team Manager and
Relationship Manager banners wait for the supervising Additional Admin or the
Main Admin; nobody decides their own banner.

Why not ``banners``: that table feeds public and personalization reads, its
policies and upload guard are Media Sub Admin only, and its media lives under
the anonymously readable ``public/`` prefix. Team banners are internal.

Tables
------
``team_banner_media``: one upload per row, owned by the uploading staff
profile and account. ``upload_key`` is the private staging object
(``private/team-banners/staging/<uuid>``); ``storage_key`` is the processed
canonical object (``private/team-banners/<uuid>/image.<ext>`` or
``video.mp4``), set only when the row becomes ``active``. Images are at most
5 MB; videos are processed MP4s of at most 20 MB and 60 seconds.

``team_banners``: ``creator_kind`` is derived by the server. CHECKs tie the
audience fields to the kind (``audience_roles`` Main Admin only, ``team_ids``
Team Manager only, a department required for Team Manager and Relationship
Manager banners), require exactly one of an image, an MP4 or a YouTube id,
bound the window (``ends_at > starts_at``, at most 366 days) and tie the
status to its fields (an approved Admin banner has no reviewer, an approved
Team Manager or RM banner has one, a rejection has a reviewer and a note, a
withdrawal has ``withdrawn_at``, the reviewer is never the creator).

Privileges
----------
RLS is enabled with no policy on both tables and ``PUBLIC`` and ``api_user``
are revoked (deny-all, like ``salary_advance_requests``). Every write and every
authoring or review read runs through ``services/team_banners.py`` on an owner
session that re-reads the caller's live hierarchy.

``team_banner_feed(timestamptz)`` is the only api_user path. SECURITY DEFINER
with a pinned search_path, revoked from PUBLIC, EXECUTE to api_user. It takes
the viewer from the request's RLS settings (``app.role``,
``app.auth_user_uuid``, ``app.staff_profile_uuid``/``app.agent_profile_uuid``)
cross-checked against an active staff or Agent profile and a live account, so
Clients and unknown sessions get nothing. It returns display fields only (never
the creator or the audience), at most 10 rows, approved banners whose window
contains the given time (start inclusive, end exclusive), and only while the
creator still holds the authority, grant, team, supervision or RM assignment
the audience comes from (fail closed). The given time must be within five
minutes of the database clock.

Media clock
-----------
A statement-level ``media_changed`` trigger runs ``advance_media_clock()`` on
every team banner write, and the scheduler's boundary query
(``jobs/media_clock.py``) includes approved team banner windows, so open
dashboards switch on time. The public media-events stream stays timestamp-only.

Enum DDL
--------
Five ``audit_action`` labels and two ``notification_type`` labels. Run against
postgres:5432, not through pgBouncer, and restart the API (twice under the
rolling procedure, ADR-0004) so pooled connections see the new labels.

Rollback drops the trigger, the function and both tables (team banners and
their uploads are lost; the private objects stay in storage). Postgres cannot
drop enum labels, so they stay unused.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f234a2b3c4e2"
down_revision: str | Sequence[str] | None = "f233a2b3c4e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BANNERS = "team_banners"
MEDIA = "team_banner_media"
FEED_FN = "team_banner_feed(timestamptz)"
FEED_LIMIT = 10
_DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp"

AUDIT_ACTIONS = (
    "team_banner_created",
    "team_banner_updated",
    "team_banner_withdrawn",
    "team_banner_approved",
    "team_banner_rejected",
)
NOTIFICATION_TYPES = ("team_banner_submitted", "team_banner_reviewed")

_UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
UPLOAD_KEY_PATTERN = rf"^private/team-banners/staging/{_UUID}$"
STORAGE_KEY_PATTERN = rf"^private/team-banners/{_UUID}/(image\.(jpg|png|webp)|video\.mp4)$"
# A same-site path: one leading slash, not "//" or "/\", no backslash or control.
CTA_PATH_PATTERN = r"^/([^/\\[:cntrl:]][^\\[:cntrl:]]*)?$"
AUDIENCE_ROLES = ("admin", "sub_admin", "telecaller", "employee", "agent")
_ROLE_LIST = ", ".join(f"'{role}'" for role in AUDIENCE_ROLES)
IMAGE_MAX_BYTES = 5 * 1024 * 1024
VIDEO_MAX_BYTES = 20 * 1024 * 1024
VIDEO_MAX_MS = 60_000

_LIVE_ACCOUNT = "status::text NOT IN ('soft_deleted', 'suspended')"

# The viewer holds an active Sub Admin grant (any assignment) on line ``{line}``.
_SUB_ADMIN_ON_LINE = """EXISTS (
    SELECT 1 FROM public.sub_admin_access AS va
    CROSS JOIN LATERAL jsonb_array_elements(va.grants) AS vg
    WHERE va.staff_profile_uuid = v_staff_id AND va.status = 'active'
      AND vg ->> 'business_line' = {line})"""

FEED_SQL = f"""
CREATE FUNCTION public.team_banner_feed(p_now timestamptz)
RETURNS TABLE (
    id uuid, title text, body text, cta_path text, cta_label text,
    media_kind text, media_key text, youtube_video_id text,
    starts_at timestamptz, ends_at timestamptz
)
LANGUAGE plpgsql STABLE {_DEFINER}
AS $$
DECLARE
    v_role text := coalesce(current_setting('app.role', true), '');
    v_staff_id uuid;
    v_agent_id uuid;
    v_line text;
BEGIN
    IF p_now IS NULL
       OR abs(extract(epoch FROM (p_now - clock_timestamp()))) > 300 THEN
        RAISE EXCEPTION 'feed time must be within five minutes of now'
            USING ERRCODE = '22023';
    END IF;
    IF v_role IN ('admin', 'sub_admin', 'telecaller', 'employee') THEN
        SELECT viewer.id, viewer.business_line::text INTO v_staff_id, v_line
        FROM public.staff_profiles AS viewer
        JOIN public.auth_users AS account ON account.id = viewer.auth_user_uuid
        WHERE viewer.id::text = current_setting('app.staff_profile_uuid', true)
          AND viewer.auth_user_uuid::text = current_setting('app.auth_user_uuid', true)
          AND viewer.role::text = v_role
          AND viewer.status::text = 'active'
          AND account.{_LIVE_ACCOUNT};
    ELSIF v_role = 'agent' THEN
        SELECT viewer.id, viewer.business_line::text INTO v_agent_id, v_line
        FROM public.agent_profiles AS viewer
        JOIN public.auth_users AS account ON account.id = viewer.auth_user_uuid
        WHERE viewer.id::text = current_setting('app.agent_profile_uuid', true)
          AND viewer.auth_user_uuid::text = current_setting('app.auth_user_uuid', true)
          AND viewer.status::text = 'active'
          AND account.{_LIVE_ACCOUNT};
    END IF;
    IF v_staff_id IS NULL AND v_agent_id IS NULL THEN
        RETURN;  -- Clients, unknown or inactive sessions
    END IF;

    RETURN QUERY
    SELECT banner.id, banner.title::text, banner.body::text, banner.cta_path::text,
           banner.cta_label::text,
           CASE WHEN banner.youtube_video_id IS NOT NULL THEN 'youtube'
                ELSE media.kind::text END,
           media.storage_key::text, banner.youtube_video_id::text,
           banner.starts_at, banner.ends_at
    FROM public.team_banners AS banner
    JOIN public.staff_profiles AS creator
      ON creator.id = banner.creator_staff_uuid
     AND creator.auth_user_uuid = banner.creator_user_uuid
     AND creator.status::text = 'active'
    JOIN public.auth_users AS creator_account
      ON creator_account.id = creator.auth_user_uuid
     AND creator_account.{_LIVE_ACCOUNT}
    LEFT JOIN public.team_banner_media AS media
      ON media.id = coalesce(banner.image_media_id, banner.video_media_id)
    WHERE banner.status = 'approved'
      AND banner.starts_at <= p_now AND banner.ends_at > p_now
      AND banner.creator_staff_uuid IS DISTINCT FROM v_staff_id
      AND (
          banner.youtube_video_id IS NOT NULL
          OR (media.status = 'active'
              AND media.owner_staff_uuid = banner.creator_staff_uuid
              AND media.owner_user_uuid = banner.creator_user_uuid
              AND media.kind = CASE WHEN banner.image_media_id IS NOT NULL
                                    THEN 'image' ELSE 'video' END)
      )
      AND CASE banner.creator_kind
        WHEN 'main_admin' THEN
            creator.is_primary_admin AND creator.role::text = 'admin'
            AND (banner.audience_roles IS NULL OR v_role = ANY (banner.audience_roles))
            AND (banner.business_line IS NULL OR CASE v_role
                WHEN 'admin' THEN true
                WHEN 'sub_admin' THEN {_SUB_ADMIN_ON_LINE.format(line="banner.business_line")}
                ELSE v_line IN (banner.business_line, 'both') END)
        WHEN 'admin' THEN
            creator.role::text = 'admin' AND creator.scope::text = 'platform'
            AND NOT creator.is_primary_admin
            AND EXISTS (SELECT 1 FROM public.admin_authorities AS authority
                        WHERE authority.staff_id = creator.id)
            AND (
                -- A Sub Admin this Admin supervises now.
                (v_role = 'sub_admin'
                 AND EXISTS (SELECT 1 FROM public.sub_admin_supervision AS sup
                             WHERE sup.staff_id = v_staff_id
                               AND sup.supervisor_id = creator.id)
                 AND (banner.business_line IS NULL
                      OR {_SUB_ADMIN_ON_LINE.format(line="banner.business_line")}))
                -- A member of a team managed by one of those Sub Admins.
                OR (v_role IN ('telecaller', 'employee') AND EXISTS (
                    SELECT 1 FROM public.staff_team_members AS member
                    JOIN public.staff_teams AS team
                      ON team.id = member.team_uuid AND team.archived_at IS NULL
                    JOIN public.sub_admin_supervision AS sup
                      ON sup.staff_id = team.manager_staff_profile_uuid
                     AND sup.supervisor_id = creator.id
                    JOIN public.staff_profiles AS manager
                      ON manager.id = team.manager_staff_profile_uuid
                     AND manager.role::text = 'sub_admin'
                     AND manager.status::text = 'active'
                    JOIN public.auth_users AS manager_account
                      ON manager_account.id = manager.auth_user_uuid
                     AND manager_account.{_LIVE_ACCOUNT}
                    JOIN public.sub_admin_access AS manager_access
                      ON manager_access.staff_profile_uuid = manager.id
                     AND manager_access.status = 'active'
                    WHERE member.staff_profile_uuid = v_staff_id
                      AND team.member_role = v_role
                      AND (banner.business_line IS NULL
                           OR team.business_line::text = banner.business_line)
                      AND manager_access.grants @> jsonb_build_array(jsonb_build_object(
                          'assignment', 'team_manager',
                          'business_line', team.business_line::text))))
                -- An Agent assigned to one of those Sub Admins as Relationship Manager.
                OR (v_agent_id IS NOT NULL AND EXISTS (
                    SELECT 1 FROM public.sub_admin_supervision AS sup
                    JOIN public.staff_profiles AS manager
                      ON manager.id = sup.staff_id
                     AND manager.role::text = 'sub_admin'
                     AND manager.status::text = 'active'
                    JOIN public.auth_users AS manager_account
                      ON manager_account.id = manager.auth_user_uuid
                     AND manager_account.{_LIVE_ACCOUNT}
                    JOIN public.sub_admin_access AS manager_access
                      ON manager_access.staff_profile_uuid = manager.id
                     AND manager_access.status = 'active'
                    CROSS JOIN LATERAL jsonb_array_elements(manager_access.grants) AS rm
                    WHERE sup.supervisor_id = creator.id
                      AND rm ->> 'assignment' = 'relationship_manager'
                      AND (rm -> 'agent_profile_ids') ? v_agent_id::text
                      AND v_line IN (rm ->> 'business_line', 'both')
                      AND (banner.business_line IS NULL
                           OR rm ->> 'business_line' = banner.business_line)))
            )
        WHEN 'team_manager' THEN
            creator.role::text = 'sub_admin'
            AND v_role IN ('telecaller', 'employee')
            AND EXISTS (
                SELECT 1 FROM public.sub_admin_access AS creator_access
                WHERE creator_access.staff_profile_uuid = creator.id
                  AND creator_access.status = 'active'
                  AND creator_access.grants @> jsonb_build_array(jsonb_build_object(
                      'assignment', 'team_manager',
                      'business_line', banner.business_line)))
            AND EXISTS (
                SELECT 1 FROM public.staff_team_members AS member
                JOIN public.staff_teams AS team ON team.id = member.team_uuid
                WHERE member.staff_profile_uuid = v_staff_id
                  AND team.manager_staff_profile_uuid = creator.id
                  AND team.archived_at IS NULL
                  AND team.business_line::text = banner.business_line
                  AND team.member_role = v_role
                  AND (banner.team_ids IS NULL OR team.id = ANY (banner.team_ids)))
        WHEN 'relationship_manager' THEN
            creator.role::text = 'sub_admin'
            AND v_agent_id IS NOT NULL
            AND v_line IN (banner.business_line, 'both')
            AND EXISTS (
                SELECT 1 FROM public.sub_admin_access AS creator_access
                CROSS JOIN LATERAL jsonb_array_elements(creator_access.grants) AS rm
                WHERE creator_access.staff_profile_uuid = creator.id
                  AND creator_access.status = 'active'
                  AND rm ->> 'assignment' = 'relationship_manager'
                  AND rm ->> 'business_line' = banner.business_line
                  AND (rm -> 'agent_profile_ids') ? v_agent_id::text)
        ELSE false
      END
    ORDER BY banner.starts_at DESC, banner.id
    LIMIT {FEED_LIMIT};
END
$$
"""


def upgrade() -> None:
    for action in AUDIT_ACTIONS:
        op.execute(f"ALTER TYPE audit_action ADD VALUE IF NOT EXISTS '{action}'")
    for kind in NOTIFICATION_TYPES:
        op.execute(f"ALTER TYPE notification_type ADD VALUE IF NOT EXISTS '{kind}'")

    op.create_table(
        MEDIA,
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("owner_staff_uuid", sa.UUID(), nullable=False),
        sa.Column("owner_user_uuid", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("content_type", sa.String(16), nullable=False),
        sa.Column("upload_key", sa.String(80), nullable=False, unique=True),
        sa.Column("storage_key", sa.String(80), unique=True),
        sa.Column("bytes", sa.Integer()),
        sa.Column("duration_ms", sa.Integer()),
        sa.Column("width", sa.Integer()),
        sa.Column("height", sa.Integer()),
        sa.Column("status", sa.String(10), nullable=False, server_default="pending"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["owner_staff_uuid"], ["staff_profiles.id"]),
        sa.ForeignKeyConstraint(["owner_user_uuid"], ["auth_users.id"]),
        sa.CheckConstraint("kind IN ('image', 'video')", name="kind"),
        sa.CheckConstraint(
            "(kind = 'image' AND content_type IN ('image/jpeg', 'image/png', 'image/webp')) "
            "OR (kind = 'video' AND content_type = 'video/mp4')",
            name="content_type",
        ),
        sa.CheckConstraint("status IN ('pending', 'active', 'rejected')", name="status"),
        sa.CheckConstraint(f"upload_key ~ '{UPLOAD_KEY_PATTERN}'", name="upload_key"),
        sa.CheckConstraint(
            f"storage_key IS NULL OR storage_key ~ '{STORAGE_KEY_PATTERN}'", name="storage_key"
        ),
        sa.CheckConstraint(
            r"storage_key IS NULL OR (kind = 'video') = (storage_key ~ '/video\.mp4$')",
            name="storage_key_kind",
        ),
        sa.CheckConstraint(
            f"bytes IS NULL OR (bytes >= 1 AND bytes <= CASE WHEN kind = 'video' "
            f"THEN {VIDEO_MAX_BYTES} ELSE {IMAGE_MAX_BYTES} END)",
            name="bytes",
        ),
        sa.CheckConstraint(
            f"duration_ms IS NULL OR (kind = 'video' AND duration_ms BETWEEN 1 AND {VIDEO_MAX_MS})",
            name="duration",
        ),
        sa.CheckConstraint(
            "(width IS NULL) = (height IS NULL) "
            "AND (width IS NULL OR (kind = 'image' AND width > 0 AND height > 0))",
            name="dimensions",
        ),
        sa.CheckConstraint(
            "(status = 'active') = (storage_key IS NOT NULL AND bytes IS NOT NULL "
            "AND confirmed_at IS NOT NULL)",
            name="active_fields",
        ),
        sa.CheckConstraint(
            "status <> 'active' OR (kind = 'video' AND duration_ms IS NOT NULL) "
            "OR (kind = 'image' AND width IS NOT NULL)",
            name="active_measurements",
        ),
    )
    op.create_index(f"ix_{MEDIA}_owner", MEDIA, ["owner_staff_uuid", "created_at"])

    op.create_table(
        BANNERS,
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("creator_staff_uuid", sa.UUID(), nullable=False),
        sa.Column("creator_user_uuid", sa.UUID(), nullable=False),
        sa.Column("creator_kind", sa.String(24), nullable=False),
        sa.Column("business_line", sa.String(12)),
        sa.Column("audience_roles", sa.ARRAY(sa.Text())),
        sa.Column("team_ids", sa.ARRAY(sa.UUID())),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column("body", sa.String(200)),
        sa.Column("cta_path", sa.String(300)),
        sa.Column("cta_label", sa.String(40)),
        sa.Column("image_media_id", sa.UUID()),
        sa.Column("video_media_id", sa.UUID()),
        sa.Column("youtube_video_id", sa.String(11)),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reviewer_user_uuid", sa.UUID()),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("decision_note", sa.String(240)),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True)),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["creator_staff_uuid"], ["staff_profiles.id"]),
        sa.ForeignKeyConstraint(["creator_user_uuid"], ["auth_users.id"]),
        sa.ForeignKeyConstraint(["reviewer_user_uuid"], ["auth_users.id"]),
        sa.ForeignKeyConstraint(["image_media_id"], [f"{MEDIA}.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["video_media_id"], [f"{MEDIA}.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "creator_kind IN ('main_admin', 'admin', 'team_manager', 'relationship_manager')",
            name="creator_kind",
        ),
        sa.CheckConstraint(
            "business_line IS NULL OR business_line IN ('loans', 'real_estate')", name="line"
        ),
        sa.CheckConstraint(
            "business_line IS NOT NULL OR creator_kind IN ('main_admin', 'admin')",
            name="line_required",
        ),
        sa.CheckConstraint(
            "audience_roles IS NULL OR (creator_kind = 'main_admin' "
            "AND cardinality(audience_roles) BETWEEN 1 AND 5 "
            "AND array_position(audience_roles, NULL) IS NULL "
            f"AND audience_roles <@ ARRAY[{_ROLE_LIST}]::text[])",
            name="audience_roles",
        ),
        sa.CheckConstraint(
            "team_ids IS NULL OR (creator_kind = 'team_manager' "
            "AND cardinality(team_ids) BETWEEN 1 AND 50 "
            "AND array_position(team_ids, NULL) IS NULL)",
            name="team_ids",
        ),
        sa.CheckConstraint("length(btrim(title)) BETWEEN 1 AND 80", name="title"),
        sa.CheckConstraint("body IS NULL OR length(btrim(body)) BETWEEN 1 AND 200", name="body"),
        sa.CheckConstraint("(cta_path IS NULL) = (cta_label IS NULL)", name="cta_pair"),
        sa.CheckConstraint(f"cta_path IS NULL OR cta_path ~ '{CTA_PATH_PATTERN}'", name="cta_path"),
        sa.CheckConstraint(
            "cta_label IS NULL OR length(btrim(cta_label)) BETWEEN 1 AND 40", name="cta_label"
        ),
        sa.CheckConstraint(
            "num_nonnulls(image_media_id, video_media_id, youtube_video_id) = 1",
            name="one_media",
        ),
        sa.CheckConstraint(
            "youtube_video_id IS NULL OR youtube_video_id ~ '^[A-Za-z0-9_-]{11}$'",
            name="youtube_video_id",
        ),
        sa.CheckConstraint(
            "ends_at > starts_at AND ends_at <= starts_at + interval '366 days'",
            name="window",
        ),
        sa.CheckConstraint(
            "status IN ('pending_approval', 'approved', 'rejected', 'withdrawn')", name="status"
        ),
        sa.CheckConstraint("version > 0", name="version"),
        # Admin banners go live directly: never pending or rejected, no reviewer.
        sa.CheckConstraint(
            "creator_kind IN ('team_manager', 'relationship_manager') "
            "OR (status IN ('approved', 'withdrawn') AND reviewer_user_uuid IS NULL "
            "AND decided_at IS NOT NULL)",
            name="admin_auto_approved",
        ),
        sa.CheckConstraint(
            "status <> 'pending_approval' OR (reviewer_user_uuid IS NULL "
            "AND decided_at IS NULL AND decision_note IS NULL)",
            name="pending_undecided",
        ),
        sa.CheckConstraint(
            "status NOT IN ('approved', 'rejected') OR decided_at IS NOT NULL", name="decided"
        ),
        sa.CheckConstraint(
            "status <> 'approved' OR creator_kind IN ('main_admin', 'admin') "
            "OR reviewer_user_uuid IS NOT NULL",
            name="approved_reviewer",
        ),
        sa.CheckConstraint(
            "status <> 'rejected' OR (reviewer_user_uuid IS NOT NULL "
            "AND decision_note IS NOT NULL)",
            name="rejected_reviewer",
        ),
        sa.CheckConstraint(
            "decision_note IS NULL OR length(btrim(decision_note)) BETWEEN 1 AND 240",
            name="decision_note",
        ),
        sa.CheckConstraint(
            "reviewer_user_uuid IS NULL OR reviewer_user_uuid <> creator_user_uuid",
            name="not_self_reviewed",
        ),
        sa.CheckConstraint("(status = 'withdrawn') = (withdrawn_at IS NOT NULL)", name="withdrawn"),
    )
    op.create_index(f"ix_{BANNERS}_live", BANNERS, ["status", "ends_at", "starts_at"])
    op.create_index(f"ix_{BANNERS}_creator", BANNERS, ["creator_staff_uuid", "created_at"])
    op.create_index(
        f"ix_{BANNERS}_pending",
        BANNERS,
        ["created_at"],
        postgresql_where=sa.text("status = 'pending_approval'"),
    )

    op.execute(f"REVOKE ALL ON {MEDIA} FROM PUBLIC, api_user")
    op.execute(f"REVOKE ALL ON {BANNERS} FROM PUBLIC, api_user")
    op.execute("ALTER TABLE team_banner_media ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE team_banners ENABLE ROW LEVEL SECURITY")

    op.execute(
        f"CREATE TRIGGER media_changed AFTER INSERT OR UPDATE OR DELETE ON {BANNERS} "
        "FOR EACH STATEMENT EXECUTE FUNCTION advance_media_clock()"
    )

    op.execute(FEED_SQL)
    op.execute(f"REVOKE ALL ON FUNCTION {FEED_FN} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {FEED_FN} TO api_user")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION IF EXISTS {FEED_FN}")
    op.execute(f"DROP TRIGGER IF EXISTS media_changed ON {BANNERS}")
    op.drop_table(BANNERS)
    op.drop_table(MEDIA)
