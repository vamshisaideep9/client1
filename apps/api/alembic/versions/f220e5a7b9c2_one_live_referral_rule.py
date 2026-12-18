"""Keep the effective referral rule for each department and retire duplicate live rules.

Downgrading removes the uniqueness constraint. Retirements and their audit
entries remain, so reverting the schema cannot reactivate superseded rewards.
"""

import sqlalchemy as sa

from alembic import op

revision = "f220e5a7b9c2"
down_revision = "c4e8a2d6f0b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # One transaction keeps concurrent writers out from ranking through index creation.
    op.execute("LOCK TABLE referral_bonus_config IN SHARE ROW EXCLUSIVE MODE")
    op.execute(
        """
        WITH ranked AS (
            SELECT id, row_number() OVER (
                PARTITION BY business_line ORDER BY updated_at DESC, id DESC
            ) AS position
            FROM referral_bonus_config WHERE active
        ), retired AS (
            UPDATE referral_bonus_config AS config SET active = FALSE, updated_at = now()
            FROM ranked WHERE config.id = ranked.id AND ranked.position > 1
            RETURNING config.id, config.business_line
        )
        INSERT INTO audit_log
            (id, action, entity_type, entity_uuid, business_line, detail, created_at)
        SELECT gen_random_uuid(), 'referral_rule_updated', 'referral_bonus_config',
               id, business_line,
               jsonb_build_object('active', false, 'reason',
                                  'Superseded live rule during migration'),
               now()
        FROM retired
        """
    )
    op.create_index(
        "uq_referral_bonus_config_live_line",
        "referral_bonus_config",
        ["business_line"],
        unique=True,
        postgresql_where=sa.text("active"),
    )


def downgrade() -> None:
    op.drop_index("uq_referral_bonus_config_live_line", table_name="referral_bonus_config")
