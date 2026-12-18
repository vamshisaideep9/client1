"""Let an Admin set the late-login loss-of-pay rule as a dated policy version.

Revision ID: f235a2b3c4e3
Revises: f234a2b3c4e2

Client feedback round 6: "Admin should have an option to modify LOP days".
The rule was hard-coded: the first three unwaived late logins in a calendar
month are free, the fourth costs 1 day, the fifth ½ day and every later one
¼ day. ``attendance_policies.late_penalty_rule`` now holds it per version, in
quarter days::

    {"free": 3, "steps": [4, 2], "then": 1}

The first ``free`` late logins cost nothing, the next ones cost ``steps`` in
order and every later one costs ``then``. The server default is exactly the
old rule, so every existing version, every recorded ``lop_units`` and every
issued payslip stay as they are. A changed rule is a new version, which starts
after the day it is saved, so a recorded late day never changes.

``ck_attendance_policies_late_penalty_rule`` keeps the shape the API accepts:
an object with only those three keys, ``free`` a whole number from 0 to 31,
``then`` and at most five ``steps`` each 0, 1, 2 or 4 (none, ¼, ½ or 1 day).
Numbers are compared as text, so 4.0 or "4" is refused too.

RLS and grants: not touched. A column on an existing table keeps that table's
policies (Admin, attendance staff and Sub Admins read policy versions, and
only the owner session writes them). No new table, so no rls-exempt marker.

Rollback: revert the app image first, then ``alembic downgrade -1``. The
downgrade refuses while any version has a rule other than the default,
because dropping it would silently return those versions to the old rule.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "f235a2b3c4e3"
down_revision: str | Sequence[str] | None = "f234a2b3c4e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "attendance_policies"
COLUMN = "late_penalty_rule"
CHECK = "ck_attendance_policies_late_penalty_rule"
DEFAULT = '{"free": 3, "steps": [4, 2], "then": 1}'
MAX_STEPS = 5
QUARTERS = "('0', '1', '2', '4')"


def _quarter(path: str) -> str:
    return f"(jsonb_typeof({path}) = 'number' AND ({path})::text IN {QUARTERS})"


def _rule_check() -> str:
    rule = COLUMN
    steps = f"{rule}->'steps'"
    each_step = " AND ".join(
        f"({steps}->{index} IS NULL OR {_quarter(f'{steps}->{index}')})"
        for index in range(MAX_STEPS)
    )
    # CASE fixes the evaluation order, so jsonb_array_length only sees an array.
    # COALESCE turns a missing key's NULL into a refusal: a CHECK passes NULL.
    return f"""COALESCE(CASE
        WHEN jsonb_typeof({rule}) = 'object' AND jsonb_typeof({steps}) = 'array'
        THEN ({rule} - 'free' - 'steps' - 'then') = '{{}}'::jsonb
            AND jsonb_typeof({rule}->'free') = 'number'
            AND ({rule}->'free')::text ~ '^([0-9]|[12][0-9]|3[01])$'
            AND {_quarter(f"{rule}->'then'")}
            AND jsonb_array_length({steps}) <= {MAX_STEPS}
            AND {each_step}
        ELSE false
    END, false)"""


def upgrade() -> None:
    op.add_column(
        TABLE,
        sa.Column(
            COLUMN,
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text(f"'{DEFAULT}'::jsonb"),
        ),
    )
    op.create_check_constraint(op.f(CHECK), TABLE, _rule_check())


def downgrade() -> None:
    changed = op.get_bind().scalar(
        sa.text(f"SELECT EXISTS (SELECT 1 FROM {TABLE} WHERE {COLUMN} <> '{DEFAULT}'::jsonb)")
    )
    if changed:
        raise RuntimeError(
            "Rollback would return attendance policy versions with a changed late-login "
            "rule to the default rule."
        )
    op.drop_constraint(op.f(CHECK), TABLE, type_="check")
    op.drop_column(TABLE, COLUMN)
