"""Private staff contact, family and identity summaries."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "f221a2b3c4d5"
down_revision = "f220e5a7b9c2"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'staff_personal_updated'")
    op.add_column("staff_statutory_profiles", sa.Column("aadhaar_last_four", sa.String(4)))
    op.create_check_constraint(
        "aadhaar_suffix_digits", "staff_statutory_profiles", "aadhaar_last_four ~ '^[0-9]{4}$'"
    )
    op.create_table(
        "staff_personal_details",
        sa.Column(
            "staff_profile_uuid",
            sa.UUID(),
            sa.ForeignKey("staff_profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("personal_email", sa.String(254)),
        sa.Column("mobile", sa.String(16)),
        sa.Column("alternative_number", sa.String(16)),
        sa.Column("marital_status", sa.String(10)),
        sa.Column("marriage_date", sa.Date()),
        sa.Column("nominee", JSONB()),
        sa.CheckConstraint(
            "marriage_date IS NULL OR marital_status IS NOT DISTINCT FROM 'married'",
            name="married_date",
        ),
    )
    op.execute("ALTER TABLE staff_personal_details ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON staff_personal_details FROM PUBLIC, api_user")


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM staff_personal_details) OR EXISTS
               (SELECT 1 FROM staff_statutory_profiles WHERE aadhaar_last_four IS NOT NULL) THEN
                RAISE EXCEPTION 'Preserve staff personal details before downgrade';
            END IF;
        END $$""")
    op.drop_table("staff_personal_details")
    op.drop_column("staff_statutory_profiles", "aadhaar_last_four")
