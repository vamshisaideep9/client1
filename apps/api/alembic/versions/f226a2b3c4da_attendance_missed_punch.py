"""Allow the missed/wrong punch regularization (client feedback round 5).

"Attendance Regularization" replaces punch corrections. A missed or wrong punch
is a two-stage adjustment request for one day that marks the day present
without changing its recorded punches. Earlier correction rows keep their
original clause, so they can still be decided, undone and displayed.
"""

import sqlalchemy as sa

from alembic import op

revision = "f226a2b3c4da"
down_revision = "f225a2b3c4d9"
branch_labels = None
depends_on = None

# Copied unchanged from e1a3c5f7b9d2_attendance_regularizations.
_ORIGINAL_DETAILS = (
    "(kind = 'leave' AND leave_type IS NOT NULL AND requested_check_in IS NULL "
    "AND requested_check_out IS NULL AND (NOT half_day OR start_day = end_day)) OR "
    "(kind = 'correction' AND start_day = end_day AND leave_type IS NULL AND NOT half_day "
    "AND requested_check_in IS NOT NULL AND requested_check_out > requested_check_in "
    "AND requested_check_out IS NOT NULL)"
)


def _details(adjustment_types: str) -> str:
    return (
        f"(adjustment_type IS NULL AND ({_ORIGINAL_DETAILS})) OR "
        "(kind = 'adjustment' AND two_stage AND leave_type IS NULL AND NOT half_day "
        "AND requested_check_in IS NULL AND requested_check_out IS NULL "
        "AND adjustment_type IS NOT NULL "
        f"AND adjustment_type IN ({adjustment_types}) "
        "AND ((adjustment_type = 'comp_off' AND start_day < end_day) OR "
        "(adjustment_type <> 'comp_off' AND start_day = end_day)))"
    )


_PREVIOUS_TYPES = "'late_waiver','early_exit','on_duty','holiday_work','comp_off'"
_TYPES = "'late_waiver','early_exit','on_duty','holiday_work','comp_off','missed_punch'"


def upgrade() -> None:
    op.drop_constraint("attendance_request_details", "attendance_requests", type_="check")
    op.create_check_constraint(
        "attendance_request_details", "attendance_requests", _details(_TYPES)
    )


def downgrade() -> None:
    connection = op.get_bind()
    requested = sa.text(
        "SELECT 1 FROM attendance_requests WHERE adjustment_type = 'missed_punch' LIMIT 1"
    )
    applied = sa.text(
        "SELECT 1 FROM attendance_days WHERE adjustments ->> 'missed_punch' IS NOT NULL LIMIT 1"
    )
    if connection.scalar(requested) or connection.scalar(applied):
        raise RuntimeError("Rollback would discard missed/wrong punch regularizations.")
    op.drop_constraint("attendance_request_details", "attendance_requests", type_="check")
    op.create_check_constraint(
        "attendance_request_details", "attendance_requests", _details(_PREVIOUS_TYPES)
    )
