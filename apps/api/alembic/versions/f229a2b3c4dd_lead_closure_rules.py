"""Closed leads are final; a Not interested lead can't be closed or converted.

Revision ID: f229a2b3c4dd
Revises: f228a2b3c4dc

Client feedback round 5, items 11 and 12 (rules in services/lead_lifecycle.py,
which the API applies first with people-facing messages):

- ``team_manager_set_lead_status`` (migration b2d4f6a8c0e1) is replaced with
  the same signature, SECURITY DEFINER, search_path and grants. Under the same
  row lock and team-reach check it now allows converted -> closed, refuses
  converting or closing when the lead's latest call was ``not_interested``
  (converted -> closed excepted), refuses closing while a loan application
  (not closed, rejected or disbursed) or a property deal (not closed or
  rejected) on the lead is open, and changes nothing on a closed lead.
- ``trg_leads_closed_is_final`` (BEFORE UPDATE OF status ON leads) refuses any
  status change out of ``closed``, for every role and job. It is a backstop
  only; the Not interested and open-work rules are not duplicated there.
  Updates that leave the status alone (a client claiming an unclaimed lead,
  account-deletion contact erasure) and closed -> closed are unaffected.

No table, column, policy or grant on a table changes.

Rollback restores the previous function body verbatim and drops the trigger
and its function.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f229a2b3c4dd"
down_revision: str | Sequence[str] | None = "f228a2b3c4dc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DEFINER = "SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp"
_SET_STATUS_FN = "team_manager_set_lead_status(uuid, text)"
_GUARD_FN = "leads_closed_is_final"
_GUARD_TRIGGER = "trg_leads_closed_is_final"

# Verbatim from b2d4f6a8c0e1 (restored on downgrade).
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
        BEGIN
            SELECT * INTO lead_row FROM public.leads WHERE id = target_lead_uuid FOR UPDATE;
            IF NOT FOUND OR NOT team_manager_reaches(
                lead_row.assigned_telecaller_profile_uuid, lead_row.business_line::text
            ) THEN
                RAISE EXCEPTION 'lead is not in the caller''s team'
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF lead_row.status::text NOT IN ('assigned', 'working') THEN
                RAISE EXCEPTION 'only open leads can be changed'
                    USING ERRCODE = 'check_violation';
            END IF;
            IF new_status IS NULL
               OR new_status NOT IN ('working', 'converted', 'closed')
               OR new_status = lead_row.status::text THEN
                RAISE EXCEPTION 'unsupported lead status change'
                    USING ERRCODE = 'check_violation';
            END IF;
            UPDATE public.leads
               SET status = new_status::lead_status, updated_at = now()
             WHERE id = target_lead_uuid;
            RETURN lead_row.status::text;
        END;
        $$
        """

_LIFECYCLE_SET_STATUS = f"""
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

_GUARD = f"""
        CREATE FUNCTION {_GUARD_FN}()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, public, pg_temp
        AS $$
        BEGIN
            IF OLD.status = 'closed' AND NEW.status IS DISTINCT FROM OLD.status THEN
                RAISE EXCEPTION 'closed lead is final'
                    USING DETAIL = 'A closed lead cannot be reopened or moved to another status.';
            END IF;
            RETURN NEW;
        END;
        $$
        """


def _grant_set_status() -> None:
    # CREATE OR REPLACE keeps the owner and privileges; restate them anyway so
    # the function's grants read exactly as b2d4f6a8c0e1 left them.
    op.execute(f"REVOKE ALL ON FUNCTION {_SET_STATUS_FN} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {_SET_STATUS_FN} TO api_user")


def upgrade() -> None:
    op.execute(_LIFECYCLE_SET_STATUS)
    _grant_set_status()

    op.execute(_GUARD)
    op.execute(f"REVOKE ALL ON FUNCTION {_GUARD_FN}() FROM PUBLIC")
    op.execute(
        f"CREATE TRIGGER {_GUARD_TRIGGER} "
        f"BEFORE UPDATE OF status ON leads "
        f"FOR EACH ROW EXECUTE FUNCTION {_GUARD_FN}()"
    )


def downgrade() -> None:
    op.execute(f"DROP TRIGGER IF EXISTS {_GUARD_TRIGGER} ON leads")
    op.execute(f"DROP FUNCTION IF EXISTS {_GUARD_FN}()")
    op.execute(_PREVIOUS_SET_STATUS)
    _grant_set_status()
