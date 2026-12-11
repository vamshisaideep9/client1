"""Add lead_updated to the notification_type enum (client feedback round 5).

Revision ID: f228a2b3c4dc
Revises: f227a2b3c4db

NOTE: Run directly against postgres:5432, NOT through pgBouncer, and follow the
rolling-restart procedure for connection-holding services (ADR-0004). Enum DDL
needs a direct connection, and a pooled connection prepared before this runs
will not see the new label.

Client item 10: a notification about a lead opens that lead. A Team Manager's
status edit or note on a lead the Telecaller still holds was sent as
``lead_assigned``, which also raised the "new lead assigned" toast. It now has
its own ``lead_updated`` type (services/team_manager.py). Additive only: no
existing row's type changes.

Rollback: Postgres has no DROP VALUE for an enum, so downgrade is a no-op. The
label can stay unused, the same as every other additive enum value here.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f228a2b3c4dc"
down_revision: str | Sequence[str] | None = "f227a2b3c4db"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'lead_updated'")


def downgrade() -> None:
    pass
