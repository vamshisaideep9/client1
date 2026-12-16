"""Add sequential, human-readable references to loans, deals and enquiries.

Revision ID: d9f1b3c5e7a2
Revises: b3d5f7a9c1e4

Client feedback round 4, slice 5 ("Loan-id ... any loan or any property or
any insurance or credit card ... should reflect wherever it's possible").
Mirrors the lead reference (``0d26342db0ba``, ``LD-00000123``):

- ``loan_applications.application_number`` -> ``LN-00000123``;
- ``property_deals.deal_number`` -> ``RE-00000123``;
- ``financial_service_enquiries.enquiry_number`` -> ``CC-00000123`` for a
  credit card and ``IN-00000123`` for insurance.

Each column is ``BIGINT NOT NULL UNIQUE`` with its own sequence as the column
default, so every insert path (client submission, Telecaller deal creation,
seed scripts) is numbered by the database and no application code assigns a
number. The API formats references in ``app/core/record_reference.py``. The
UUID stays the primary key and the target of every foreign key.

Credit-card and insurance enquiries share one sequence and the prefix is
chosen by ``product_category``. That is simpler than one sequence per
category (a column default cannot depend on another column, so per-category
numbering would need an insert trigger) and still gives every reference
exactly one record: numbers are unique across the table, and the immutability
trigger freezes ``product_category`` together with the number, so ``CC-`` can
never become ``IN-``. The only cost is that one prefix skips the numbers the
other one used.

Privileges
----------
``api_user`` gets USAGE on each sequence (nextval for the column default,
because client and staff requests insert under ``SET LOCAL ROLE api_user``)
and nothing else, so it cannot call setval. The tables keep their existing
grants: table-level SELECT and INSERT, and column-level UPDATE that does not
include the new columns. No RLS policy changes: the new column is read through
the same row policies as the rest of each row. The ``BEFORE UPDATE`` triggers
reject a changed number (and, for enquiries, a changed category) for every
role, including the owner.

Backfill
--------
Existing rows are numbered from 1 in creation order: ``(opened_at, id)`` for
applications and deals, ``(submitted_at, id)`` for enquiries. These tables
hold one row per progressed lead, orders of magnitude fewer than ``leads``,
so each table is numbered in one statement inside the migration transaction
(writers wait for the table lock for that short time; readers are blocked by
the ``ADD COLUMN`` lock only). Each step is idempotent, so a failed run can
simply be repeated, and numbering continues after the highest number already
assigned.

Confined Agent reads
--------------------
``agent_lead_history`` gains each application's, enquiry's and deal's number,
and ``agent_commission_ledger`` and ``agent_transaction_detail`` gain the
number of the loan application or property deal behind each commission. They
return only rows they already return. Patched in place from
``pg_get_functiondef``, as ``0d26342db0ba`` did, so earlier changes to the
bodies are preserved.

Rollback
--------
The downgrade restores the three functions and drops the triggers, the
constraints and the columns with their sequences (metadata only). The numbers
are discarded; upgrading again renumbers from 1, so avoid downgrading after
references have been shared.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import sqlalchemy as sa

from alembic import op

revision: str = "d9f1b3c5e7a2"
down_revision: str | Sequence[str] | None = "b3d5f7a9c1e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


@dataclass(frozen=True)
class _Reference:
    table: str
    column: str
    order_column: str
    # Columns the guard freezes, the number first.
    frozen: tuple[str, ...]

    @property
    def sequence(self) -> str:
        return f"{self.table}_{self.column}_seq"

    @property
    def unique(self) -> str:
        return f"uq_{self.table}_{self.column}"

    @property
    def guard_function(self) -> str:
        return f"enforce_{self.table}_{self.column}_immutable"

    @property
    def guard_trigger(self) -> str:
        return f"trg_{self.table}_{self.column}_immutable"


_REFERENCES = (
    _Reference("loan_applications", "application_number", "opened_at", ("application_number",)),
    _Reference("property_deals", "deal_number", "opened_at", ("deal_number",)),
    _Reference(
        "financial_service_enquiries",
        "enquiry_number",
        "submitted_at",
        ("enquiry_number", "product_category"),
    ),
)


def _number_existing_rows(connection: sa.engine.Connection, ref: _Reference) -> None:
    """Number every unnumbered row, in creation order, after the highest
    number already assigned. ``ref.table`` is unqualified, so a test can point
    it at a temporary shadow table."""
    connection.execute(
        sa.text(
            f"""
        WITH highest AS (
            SELECT coalesce(max({ref.column}), 0) AS assigned FROM {ref.table}
        ), pending AS (
            SELECT id, row_number() OVER (ORDER BY {ref.order_column}, id) AS position
            FROM {ref.table}
            WHERE {ref.column} IS NULL
        )
        UPDATE {ref.table} AS t
        SET {ref.column} = highest.assigned + pending.position
        FROM pending, highest
        WHERE t.id = pending.id
        """
        )
    )


def _guard_sql(ref: _Reference) -> str:
    checks = "\n".join(
        f"""    IF NEW.{column} IS DISTINCT FROM OLD.{column} THEN
        RAISE EXCEPTION '{ref.table}.{column} is immutable once assigned'
            USING ERRCODE = 'check_violation';
    END IF;"""
        for column in ref.frozen
    )
    return f"""
CREATE OR REPLACE FUNCTION {ref.guard_function}() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
BEGIN
{checks}
    RETURN NEW;
END;
$$
"""


def _add_reference(ref: _Reference) -> None:
    connection = op.get_bind()
    op.execute(f"ALTER TABLE {ref.table} ADD COLUMN IF NOT EXISTS {ref.column} bigint")
    op.execute(
        f"CREATE SEQUENCE IF NOT EXISTS {ref.sequence} AS bigint OWNED BY {ref.table}.{ref.column}"
    )
    op.execute(f"REVOKE ALL ON SEQUENCE {ref.sequence} FROM PUBLIC")
    op.execute(f"GRANT USAGE ON SEQUENCE {ref.sequence} TO api_user")

    # Writers wait while the existing rows are numbered and the default is
    # installed; readers continue.
    op.execute(f"LOCK TABLE {ref.table} IN SHARE ROW EXCLUSIVE MODE")
    _number_existing_rows(connection, ref)
    assigned = connection.execute(
        sa.text(f"SELECT coalesce(max({ref.column}), 0) FROM {ref.table}")
    ).scalar_one()
    # A resumed run may find the default already handing out numbers; never
    # move the sequence backwards.
    handed_out = connection.execute(
        sa.text(f"SELECT CASE WHEN is_called THEN last_value ELSE 0 END FROM {ref.sequence}")
    ).scalar_one()
    highest = max(assigned, handed_out)
    connection.execute(
        sa.text(f"SELECT setval('{ref.sequence}', :value, :called)"),
        {"value": max(highest, 1), "called": highest > 0},
    )
    op.execute(
        f"ALTER TABLE {ref.table} ALTER COLUMN {ref.column} "
        f"SET DEFAULT nextval('{ref.sequence}'::regclass)"
    )
    op.execute(f"ALTER TABLE {ref.table} ALTER COLUMN {ref.column} SET NOT NULL")
    exists = connection.execute(
        sa.text(
            "SELECT 1 FROM pg_constraint "
            "WHERE conrelid = CAST(:table AS regclass) AND conname = :name"
        ),
        {"table": f"public.{ref.table}", "name": ref.unique},
    ).scalar()
    if not exists:
        op.execute(f"ALTER TABLE {ref.table} ADD CONSTRAINT {ref.unique} UNIQUE ({ref.column})")

    op.execute(_guard_sql(ref))
    op.execute(f"DROP TRIGGER IF EXISTS {ref.guard_trigger} ON {ref.table}")
    op.execute(
        f"CREATE TRIGGER {ref.guard_trigger} BEFORE UPDATE ON {ref.table} "
        f"FOR EACH ROW EXECUTE FUNCTION {ref.guard_function}()"
    )


def _drop_reference(ref: _Reference) -> None:
    op.execute(f"DROP TRIGGER IF EXISTS {ref.guard_trigger} ON {ref.table}")
    op.execute(f"DROP FUNCTION IF EXISTS {ref.guard_function}()")
    op.execute(f"ALTER TABLE {ref.table} DROP CONSTRAINT IF EXISTS {ref.unique}")
    # Drops the column default and the sequence the column owns.
    op.execute(f"ALTER TABLE {ref.table} DROP COLUMN IF EXISTS {ref.column}")
    op.execute(f"DROP SEQUENCE IF EXISTS {ref.sequence}")


# Confined Agent reads. Each patch target occurs exactly once in the current
# body; ``marker`` tells whether a function is already patched.
_HISTORY = "public.agent_lead_history(uuid)"
_JSON_INDENT = "\n                    "
_HISTORY_PATCHES = (
    ("'id', la.id,", f"'id', la.id,{_JSON_INDENT}'application_number', la.application_number,"),
    ("'id', e.id,", f"'id', e.id,{_JSON_INDENT}'enquiry_number', e.enquiry_number,"),
    ("'id', pd.id,", f"'id', pd.id,{_JSON_INDENT}'deal_number', pd.deal_number,"),
)
_LEDGER = "public.agent_commission_ledger()"
_LEDGER_PATCHES = (
    ("lead_number bigint)", "lead_number bigint, record_number bigint)"),
    (
        "l.lead_number\n    FROM public.commissions AS c",
        "l.lead_number,\n        coalesce(la.application_number, pd.deal_number)\n"
        "    FROM public.commissions AS c",
    ),
)
_TRANSACTION = "public.agent_transaction_detail(uuid)"
_TRANSACTION_PATCHES = (
    (
        "'lead_number', l.lead_number,",
        "'lead_number', l.lead_number,\n"
        "            'record_number', coalesce(la.application_number, pd.deal_number),",
    ),
)


def _patch_function(
    signature: str,
    patches: tuple[tuple[str, str], ...],
    *,
    marker: str,
    reverse: bool,
    replace_signature: bool,
) -> None:
    connection = op.get_bind()
    definition = connection.execute(
        sa.text("SELECT pg_get_functiondef(CAST(:signature AS regprocedure))"),
        {"signature": signature},
    ).scalar_one()
    if (marker in definition) != reverse:
        return  # Already in the requested shape (a resumed run).
    for old, new in patches:
        if reverse:
            old, new = new, old
        if definition.count(old) != 1:
            raise RuntimeError(f"Unexpected definition of {signature}.")
        definition = definition.replace(old, new, 1)
    if replace_signature:
        # A changed RETURNS TABLE needs a drop; the grant is restored below.
        op.execute(f"DROP FUNCTION {signature}")
    op.execute(definition)
    if replace_signature:
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO api_user")


def upgrade() -> None:
    for ref in _REFERENCES:
        _add_reference(ref)
    _patch_function(
        _HISTORY,
        _HISTORY_PATCHES,
        marker="application_number",
        reverse=False,
        replace_signature=False,
    )
    _patch_function(
        _LEDGER, _LEDGER_PATCHES, marker="record_number", reverse=False, replace_signature=True
    )
    _patch_function(
        _TRANSACTION,
        _TRANSACTION_PATCHES,
        marker="record_number",
        reverse=False,
        replace_signature=False,
    )


def downgrade() -> None:
    _patch_function(
        _TRANSACTION,
        _TRANSACTION_PATCHES,
        marker="record_number",
        reverse=True,
        replace_signature=False,
    )
    _patch_function(
        _LEDGER, _LEDGER_PATCHES, marker="record_number", reverse=True, replace_signature=True
    )
    _patch_function(
        _HISTORY,
        _HISTORY_PATCHES,
        marker="application_number",
        reverse=True,
        replace_signature=False,
    )
    for ref in reversed(_REFERENCES):
        _drop_reference(ref)
