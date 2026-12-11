"""Identity-wide optional client profile details."""

import sqlalchemy as sa

from alembic import op

revision = "f224a2b3c4d8"
down_revision = "f223a2b3c4d7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("auth_users", sa.Column("date_of_birth", sa.Date()))
    op.add_column("auth_users", sa.Column("marital_status", sa.String(10)))
    op.create_check_constraint(
        op.f("ck_auth_users_marital_status"),
        "auth_users",
        "marital_status IN ('single', 'married', 'divorced', 'widowed')",
    )


def downgrade():
    op.drop_constraint(op.f("ck_auth_users_marital_status"), "auth_users", type_="check")
    op.drop_column("auth_users", "marital_status")
    op.drop_column("auth_users", "date_of_birth")
