"""One active loan application per Client per loan type (client feedback round 5).

Revision ID: f227a2b3c4db
Revises: f226a2b3c4da

Client item 15: a Client can apply for another loan while an earlier
application is still being processed. The rule is now one active application
per Client profile per loan type, and a disbursed loan counts as finished. A
Client can run a Home Loan and a Personal Loan application together, but not
two active Home Loan applications.

``uq_loan_applications_client_profile_active`` (2b3c4d5e6f7a, UNIQUE on
client_profile_uuid WHERE status NOT IN ('closed', 'rejected')) is replaced
by ``uq_loan_applications_client_loan_type_active`` (UNIQUE on
client_profile_uuid, loan_type_id WHERE status NOT IN ('closed', 'rejected',
'disbursed')). Every row set the old index allowed is allowed by the new one,
so the upgrade cannot fail on existing data.

Rollback recreates the old index. It refuses with a clear message when any
Client already has more than one application the old index counts as active;
those rows must be closed or rejected before downgrading.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f227a2b3c4db"
down_revision: str | Sequence[str] | None = "f226a2b3c4da"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_INDEX = "uq_loan_applications_client_profile_active"
_OLD_PREDICATE = "status NOT IN ('closed', 'rejected')"
# Keep in step with app.models.loan.LOAN_APPLICATION_ACTIVE_PER_TYPE_INDEX.
_NEW_INDEX = "uq_loan_applications_client_loan_type_active"
_NEW_PREDICATE = "status NOT IN ('closed', 'rejected', 'disbursed')"


def upgrade() -> None:
    op.drop_index(_OLD_INDEX, table_name="loan_applications")
    op.create_index(
        _NEW_INDEX,
        "loan_applications",
        ["client_profile_uuid", "loan_type_id"],
        unique=True,
        postgresql_where=sa.text(_NEW_PREDICATE),
    )


def downgrade() -> None:
    connection = op.get_bind()
    clashes = connection.scalar(
        sa.text(
            "SELECT count(*) FROM ("
            "  SELECT client_profile_uuid FROM loan_applications"
            f"  WHERE {_OLD_PREDICATE}"
            "  GROUP BY client_profile_uuid HAVING count(*) > 1"
            ") AS clients"
        )
    )
    if clashes:
        raise RuntimeError(
            f"Cannot restore one active loan application per Client: {clashes} Client "
            "profile(s) have more than one application that is not closed or rejected. "
            "Close or reject the extra applications before downgrading."
        )
    op.drop_index(_NEW_INDEX, table_name="loan_applications")
    op.create_index(
        _OLD_INDEX,
        "loan_applications",
        ["client_profile_uuid"],
        unique=True,
        postgresql_where=sa.text(_OLD_PREDICATE),
    )
