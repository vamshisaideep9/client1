"""Call outcomes Not connected and Number does not exist; negative calls no
longer block closing a lead.

Revision ID: f240a2b3c4e8
Revises: f239a2b3c4e7

Client feedback round 6 (S10b). The lead progress people see (Open, Under
Process, Converted, Not Converted, ...) is derived in
``services/lead_progress.py``; nothing about it is stored. This migration only
adds the two call outcomes and relaxes the Team Manager database function to
the new lifecycle rule. No table, column, grant or policy changes, so no
rls-exempt marker is needed.

Enum DDL
--------
``call_disposition`` gains ``not_connected`` and ``number_not_exist``.
``ALTER TYPE ... ADD VALUE`` runs in an autocommit block first, like
f238a2b3c4e6. Run directly against postgres:5432, not through pgBouncer, and
restart the API and scheduler twice under the rolling procedure (ADR-0004, as
f228a2b3c4dc, f232a2b3c4e0 and f238a2b3c4e6 needed) so pooled connections see
the new labels. Until then an older API refuses the two outcomes at request
validation.

``team_manager_set_lead_status``
--------------------------------
Replaced with the same signature, SECURITY DEFINER, search_path and grants
(f229a2b3c4dd). Round 5 refused converting or closing when the lead's latest
call was ``not_interested``. Now, with the API rule in
``services/lead_lifecycle.py``:

* closing is allowed after any call (the lead reads Not Converted), still
  refused while a loan application or property deal on the lead is open;
* converting is refused while the latest decisive call (connected, callback
  requested, not interested, wrong number, number does not exist; the
  attempts no answer, busy, switched off and not connected are skipped) is
  negative.

Everything else is unchanged: row lock, team reach, closed is final,
converted -> closed only.

Rollback
--------
Postgres has no ``DROP VALUE`` for an enum, so the two labels stay. The
downgrade refuses while any call uses them, because the previous API cannot
read such a row and calls are immutable. Otherwise it restores the f229
function body verbatim.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f240a2b3c4e8"
down_revision: str | Sequence[str] | None = "f239a2b3c4e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_DISPOSITIONS = ("not_connected", "number_not_exist")

_DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp"
_SET_STATUS_FN = "team_manager_set_lead_status(uuid, text)"

# Verbatim from f229a2b3c4dd (restored on downgrade).
_PREVIOUS_SET_STATUS = f"""
        CREATE OR REPLACE FUNCTION team_manager_set_lead_status(
            target_lead_uuid uuid, new_status text
        )
        RETURNS text
        LANGUAGE plpgsql
        {_DEFINER}
        AS $$
        DECLARE
            lead_row public.leads%ROWTYPE;
            latest_call text;
        BEGIN
            SELECT * INTO lead_row FROM public.leads WHERE id = target_lead_uuid FOR UPDATE;
            IF NOT FOUND OR NOT team_manager_reaches(
                lead_row.assigned_telecaller_profile_uuid, lead_row.business_line::text
            ) THEN
                RAISE EXCEPTION 'lead is not in the caller''s team'
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF lead_row.status::text = 'closed' THEN
                RAISE EXCEPTION 'closed lead is final'
                    USING ERRCODE = 'check_violation';
            END IF;
            IF lead_row.status::text NOT IN ('assigned', 'working', 'converted') THEN
                RAISE EXCEPTION 'only open leads can be changed'
                    USING ERRCODE = 'check_violation';
            END IF;
            IF new_status IS NULL
               OR new_status NOT IN ('working', 'converted', 'closed')
               OR new_status = lead_row.status::text
               OR (lead_row.status::text = 'converted' AND new_status <> 'closed') THEN
                RAISE EXCEPTION 'unsupported lead status change'
                    USING ERRCODE = 'check_violation';
            END IF;
            -- Converted -> closed stays allowed after a Not interested call.
            IF lead_row.status::text <> 'converted'
               AND new_status IN ('converted', 'closed') THEN
                SELECT a.disposition::text INTO latest_call
                  FROM public.lead_activities AS a
                 WHERE a.lead_uuid = target_lead_uuid
                 ORDER BY a.created_at DESC, a.id DESC
                 LIMIT 1;
                IF latest_call = 'not_interested' THEN
                    RAISE EXCEPTION 'the latest call was not interested'
                        USING ERRCODE = 'check_violation';
                END IF;
            END IF;
            IF new_status = 'closed' AND (
                EXISTS (
                    SELECT 1 FROM public.loan_applications AS la
                    WHERE la.lead_uuid = target_lead_uuid
                      AND la.status::text NOT IN ('closed', 'rejected', 'disbursed')
                )
                OR EXISTS (
                    SELECT 1 FROM public.property_deals AS pd
                    WHERE pd.lead_uuid = target_lead_uuid
                      AND pd.status::text NOT IN ('closed', 'rejected')
                )
            ) THEN
                RAISE EXCEPTION 'an application or deal on the lead is still open'
                    USING ERRCODE = 'check_violation';
            END IF;
            UPDATE public.leads
               SET status = new_status::lead_status, updated_at = now()
             WHERE id = target_lead_uuid;
            RETURN lead_row.status::text;
        END;
        $$
        """

_PROGRESS_SET_STATUS = f"""
        CREATE OR REPLACE FUNCTION team_manager_set_lead_status(
            target_lead_uuid uuid, new_status text
        )
        RETURNS text
        LANGUAGE plpgsql
        {_DEFINER}
        AS $$
        DECLARE
            lead_row public.leads%ROWTYPE;
            latest_call text;
        BEGIN
            SELECT * INTO lead_row FROM public.leads WHERE id = target_lead_uuid FOR UPDATE;
            IF NOT FOUND OR NOT team_manager_reaches(
                lead_row.assigned_telecaller_profile_uuid, lead_row.business_line::text
            ) THEN
                RAISE EXCEPTION 'lead is not in the caller''s team'
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF lead_row.status::text = 'closed' THEN
                RAISE EXCEPTION 'closed lead is final'
                    USING ERRCODE = 'check_violation';
            END IF;
            IF lead_row.status::text NOT IN ('assigned', 'working', 'converted') THEN
                RAISE EXCEPTION 'only open leads can be changed'
                    USING ERRCODE = 'check_violation';
            END IF;
            IF new_status IS NULL
               OR new_status NOT IN ('working', 'converted', 'closed')
               OR new_status = lead_row.status::text
               OR (lead_row.status::text = 'converted' AND new_status <> 'closed') THEN
                RAISE EXCEPTION 'unsupported lead status change'
                    USING ERRCODE = 'check_violation';
            END IF;
            -- Round 6 S10b: a negative latest decisive call blocks converting
            -- only; closing as not converted stays allowed.
            IF new_status = 'converted' THEN
                SELECT a.disposition::text INTO latest_call
                  FROM public.lead_activities AS a
                 WHERE a.lead_uuid = target_lead_uuid
                   AND a.disposition::text IN (
                       'connected', 'callback_requested',
                       'not_interested', 'wrong_number', 'number_not_exist'
                   )
                 ORDER BY a.created_at DESC, a.id DESC
                 LIMIT 1;
                IF latest_call IN ('not_interested', 'wrong_number', 'number_not_exist') THEN
                    RAISE EXCEPTION 'the latest decisive call was negative'
                        USING ERRCODE = 'check_violation';
                END IF;
            END IF;
            IF new_status = 'closed' AND (
                EXISTS (
                    SELECT 1 FROM public.loan_applications AS la
                    WHERE la.lead_uuid = target_lead_uuid
                      AND la.status::text NOT IN ('closed', 'rejected', 'disbursed')
                )
                OR EXISTS (
                    SELECT 1 FROM public.property_deals AS pd
                    WHERE pd.lead_uuid = target_lead_uuid
                      AND pd.status::text NOT IN ('closed', 'rejected')
                )
            ) THEN
                RAISE EXCEPTION 'an application or deal on the lead is still open'
                    USING ERRCODE = 'check_violation';
            END IF;
            UPDATE public.leads
               SET status = new_status::lead_status, updated_at = now()
             WHERE id = target_lead_uuid;
            RETURN lead_row.status::text;
        END;
        $$
        """


def _grant_set_status() -> None:
    # CREATE OR REPLACE keeps the owner and privileges; restate them anyway so
    # the function's grants read exactly as b2d4f6a8c0e1 left them.
    op.execute(f"REVOKE ALL ON FUNCTION {_SET_STATUS_FN} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {_SET_STATUS_FN} TO api_user")


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for value in NEW_DISPOSITIONS:
            op.execute(f"ALTER TYPE call_disposition ADD VALUE IF NOT EXISTS '{value}'")
    op.execute(_PROGRESS_SET_STATUS)
    _grant_set_status()


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM lead_activities
                WHERE disposition::text IN ('not_connected', 'number_not_exist')
            ) THEN
                RAISE EXCEPTION
                    'calls were logged as Not connected or Number does not exist; the '
                    'previous API cannot read them, so f240a2b3c4e8 cannot be downgraded';
            END IF;
        END
        $$
        """
    )
    op.execute(_PREVIOUS_SET_STATUS)
    _grant_set_status()
