"""Audit each Admin read of a staff member's overview.

Revision ID: f236a2b3c4e4
Revises: f235a2b3c4e3

Client feedback round 6: "Admin should have an option to view every detail
about employees." ``GET /api/v1/admin/staff/{staff_id}/overview`` brings one
staff member's profile, team, statutory, pay, attendance, leave, advances,
payslips and open work together for an Admin. Every read appends an
``audit_log`` entry with the actor, the target staff profile id and the names
of the sections returned; never a PAN, contact detail or amount.

This revision only adds the ``staff_overview_viewed`` label to the
``audit_action`` enum. It must land, and the api restart, before the route
ships (ADR-0004), like the other audit labels.

RLS and grants: not touched. No table or column changes.

Rollback: revert the app image. PostgreSQL cannot drop an enum label, so the
downgrade leaves it in place; an unused label is harmless.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f236a2b3c4e4"
down_revision: str | None = "f235a2b3c4e3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'staff_overview_viewed'")


def downgrade() -> None:
    # Enum labels cannot be removed; the code that writes it is reverted first.
    pass
