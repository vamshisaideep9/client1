"""Show the Agent each loan's disbursements and pending final amount.

Revision ID: f242a2b3c4ea
Revises: f241a2b3c4e9

Round 6, Agent lead history (user decision of 2026-12-18). An Agent keeps
seeing the requested and sanctioned amounts, call outcomes and call notes of a
lead they introduced. Round 6 S13 already added the confirmed final loan
amount. The history now also carries the S11 disbursement records of each loan
application:

- ``final_amount_pending``: the loan is disbursed and its final amount still
  awaits the Telecaller's confirmation;
- ``disbursements``: one entry per disbursed loan with its product, bank,
  disbursal date, type (``bt``, ``bt_fresh`` or ``fresh``), balance-transfer
  and direct amounts, and each cheque's status.

Each disbursement is rebuilt key by key, so the interest rate and tenure stay
out. The private S11 intake (``loan_application_details.information``:
income, employment, credit history, running loans and the applicant's
personal details) is never read here, and documents and KYC are not part of
this function. The API applies the Admin's Agent rules on top: the amounts
and the pending flag follow the deal amount rule.

Reach
-----
``agent_lead_history`` is the confined SECURITY DEFINER function from
``e8b0d2f4a6c9``. Its checks are unchanged: an Agent request context, a lead
this Agent introduced through their own profile and account, and the
request's business line. The new values come only from applications that the
function already returns for that lead. ``loan_application_details`` gets no
new policy or grant, so the Agent's own session still cannot read it. The
function is patched in place from ``pg_get_functiondef``, as
``d9f1b3c5e7a2`` did, so earlier changes to its body are kept. Its signature
and grants do not change.

Rollback
--------
The downgrade removes the two keys again. No data changes in either direction.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f242a2b3c4ea"
down_revision: str | Sequence[str] | None = "f241a2b3c4e9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_HISTORY = "public.agent_lead_history(uuid)"
_MARKER = "'final_amount_pending'"
# The last key of each application object, which occurs once in the body.
_ANCHOR = "'disbursed_at', la.disbursed_at\n"
_ADDITION = """'disbursed_at', la.disbursed_at,
                    'final_amount_pending', la.final_amount_pending,
                    'disbursements', (
                        SELECT coalesce(jsonb_agg(jsonb_build_object(
                            'product', d.item -> 'product',
                            'bank', d.item -> 'bank',
                            'disbursed_on', d.item -> 'disbursed_on',
                            'kind', d.item -> 'kind',
                            'bt_amount', d.item -> 'bt_amount',
                            'direct_amount', d.item -> 'direct_amount',
                            'bt_cheque', d.item -> 'bt_cheque',
                            'direct_cheque', d.item -> 'direct_cheque'
                        ) ORDER BY d.position), '[]'::jsonb)
                        FROM public.loan_application_details AS lad
                        CROSS JOIN LATERAL jsonb_array_elements(
                            CASE WHEN jsonb_typeof(lad.disbursements) = 'array'
                                THEN lad.disbursements ELSE '[]'::jsonb END
                        ) WITH ORDINALITY AS d(item, position)
                        WHERE lad.application_id = la.id
                          AND jsonb_typeof(d.item) = 'object'
                    )
"""


def _patch(*, reverse: bool) -> None:
    connection = op.get_bind()
    definition = connection.execute(
        sa.text("SELECT pg_get_functiondef(CAST(:signature AS regprocedure))"),
        {"signature": _HISTORY},
    ).scalar_one()
    if (_MARKER in definition) != reverse:
        return  # Already in the requested shape (a resumed run).
    old, new = (_ADDITION, _ANCHOR) if reverse else (_ANCHOR, _ADDITION)
    if definition.count(old) != 1:
        raise RuntimeError(f"Unexpected definition of {_HISTORY}.")
    # CREATE OR REPLACE keeps the owner, SECURITY DEFINER, search_path and
    # the EXECUTE grant to api_user.
    op.execute(definition.replace(old, new, 1))


def upgrade() -> None:
    _patch(reverse=False)


def downgrade() -> None:
    _patch(reverse=True)
