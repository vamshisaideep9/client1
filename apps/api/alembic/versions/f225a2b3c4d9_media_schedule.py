"""Placement schedules and transactional publication change detection."""

from alembic import op

revision = "f225a2b3c4d9"
down_revision = "f224a2b3c4d8"
branch_labels = None
depends_on = None

# A single revision counter lets the scheduler observe committed writes through
# transaction-mode pgBouncer, including work from outside the HTTP process.
TABLES = (
    "banners",
    "offers",
    "properties",
    "property_media",
    "website_revisions",
    "campaign_media_assets",
    "banner_templates",
)


def upgrade() -> None:
    # Website publishing and library management are separate grants. Expose
    # only option labels to editors and lock selected assets during publication.
    op.execute("""
        CREATE FUNCTION website_media_options(requested uuid[])
        RETURNS TABLE (id uuid, title text, mime_type text)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE main boolean := current_setting('app.website_main_admin', true) = 'true';
        BEGIN
            IF requested IS NOT NULL THEN
                IF main THEN
                    RETURN QUERY SELECT a.id, a.title, a.mime_type
                        FROM public.campaign_media_assets a
                        WHERE a.active AND a.id = ANY(requested) ORDER BY a.id FOR SHARE OF a;
                END IF;
            ELSIF main OR (current_setting('app.role', true) IN ('admin','sub_admin') AND EXISTS (
                SELECT 1 FROM public.website_editor_grants
                WHERE profile_id = NULLIF(current_setting('app.staff_profile_uuid', true), '')::uuid
            )) THEN
                RETURN QUERY SELECT a.id, a.title, a.mime_type FROM public.campaign_media_assets a
                    WHERE a.active ORDER BY a.title, a.id;
            END IF;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION website_media_options(uuid[]) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION website_media_options(uuid[]) TO api_user")
    op.execute("""
        CREATE FUNCTION guard_published_website_asset() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            IF EXISTS (SELECT 1 FROM public.website_documents d JOIN public.website_revisions r
                ON r.key = d.key AND r.revision = d.published_revision
                WHERE r.content->'media' @>
                    jsonb_build_array(jsonb_build_object('asset_id', OLD.id::text))) THEN
                RAISE EXCEPTION 'Published website media is in use'
                    USING ERRCODE = '23503', CONSTRAINT = 'published_website_asset';
            END IF;
            RETURN OLD;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION guard_published_website_asset() FROM PUBLIC")
    op.execute("""CREATE TRIGGER published_website_asset BEFORE DELETE ON campaign_media_assets
        FOR EACH ROW EXECUTE FUNCTION guard_published_website_asset()""")
    op.execute("ALTER TABLE properties ADD COLUMN media_windows jsonb")
    op.execute(
        "CREATE TABLE media_publication_clock (singleton boolean PRIMARY KEY CHECK (singleton), "
        "version bigint NOT NULL)"
    )
    op.execute("INSERT INTO media_publication_clock VALUES (true, 0)")
    op.execute("ALTER TABLE media_publication_clock ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE FUNCTION advance_media_clock() RETURNS trigger LANGUAGE plpgsql
        SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            UPDATE public.media_publication_clock SET version = version + 1;
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION advance_media_clock() FROM PUBLIC")
    for table in TABLES:
        op.execute(
            f"CREATE TRIGGER media_changed AFTER INSERT OR UPDATE OR DELETE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION advance_media_clock()"
        )


def downgrade() -> None:
    op.execute("DROP TRIGGER published_website_asset ON campaign_media_assets")
    op.execute("DROP FUNCTION guard_published_website_asset()")
    op.execute("DROP FUNCTION website_media_options(uuid[])")
    for table in TABLES:
        op.execute(f"DROP TRIGGER media_changed ON {table}")
    op.execute("DROP FUNCTION advance_media_clock()")
    op.execute("DROP TABLE media_publication_clock")
    op.execute("ALTER TABLE properties DROP COLUMN media_windows")
