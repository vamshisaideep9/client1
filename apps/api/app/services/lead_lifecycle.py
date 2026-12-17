"""Lead lifecycle rules (client feedback round 5, items 11 and 12; round 6 S10b).

The one place that decides what may still change on a lead:

- Closed is final for everyone (Telecaller, Team Manager, Admin, jobs): no
  status change out of closed, no new call, task or property deal, no loan or
  deal progress from the lead and no detail or note edit. System updates that
  are not user edits (a client claiming an unclaimed lead) stay allowed.
- When the lead's latest decisive call (the newest positive or negative
  ``lead_activities`` row, by anyone) was negative (Not interested, Wrong
  number, Number does not exist), the lead can't be converted until a later
  positive call. Closing it (as not converted) stays allowed. Round 6 S10b
  replaced the round 5 rule that also refused closing after Not interested.
  Converted -> closed is always allowed.
- Closing is refused while a loan application (not closed, rejected or
  disbursed) or a property deal (not closed or rejected) on the lead is still
  open. Enquiries do not block closing.
- Moves: assigned/working -> working/converted/closed; converted -> closed;
  nothing out of closed. Admin assignment and release keep their own rules
  (services/leads.py).

The Team Manager path re-checks the same rules under a row lock inside
``team_manager_set_lead_status``, and ``trg_leads_closed_is_final`` refuses
any status change out of closed at the database (migration f229a2b3c4dd).

The facts (latest decisive call, open work) are read on the owner session. A
Telecaller's own session sees only the calls they logged
(``lead_activities_rls``), while the rule is about the lead's latest call by
anyone, so a reassigned lead would otherwise escape it. Callers pass only lead
ids they have already been authorized for, and nothing but derived answers (a
flag, record references the caller already sees on the lead) leaves here.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.record_reference import format_application_ref, format_deal_ref
from app.db import session as db_session
from app.models.lead import Lead, LeadStatus
from app.models.lead_activity import (
    DECISIVE_CALLS,
    NEGATIVE_CALLS,
    CallDisposition,
    LeadActivity,
)
from app.models.loan import LoanApplication, LoanStatus
from app.models.property_deal import PropertyDeal, PropertyDealStatus
from app.schemas.telecaller import LeadLifecycleRead, LeadStatusChoice

CLOSED_MESSAGE = "This lead is closed. It can't be changed or reopened."
_NEGATIVE_CALL_LABEL = {
    CallDisposition.NOT_INTERESTED: "Not interested",
    CallDisposition.WRONG_NUMBER: "Wrong number",
    CallDisposition.NUMBER_NOT_EXIST: "Number does not exist",
}
CONVERTED_MESSAGE = "A converted lead can only be closed."
NOT_ALLOWED_MESSAGE = "That status change isn't allowed from the current status."

# Raised by trg_leads_closed_is_final and by team_manager_set_lead_status.
DB_CLOSED_MESSAGE = "closed lead is final"

_OPEN_STATUSES = (LeadStatus.ASSIGNED, LeadStatus.WORKING)
_TARGETS = (LeadStatus.WORKING, LeadStatus.CONVERTED, LeadStatus.CLOSED)
_FINISHED_LOAN = (LoanStatus.CLOSED, LoanStatus.REJECTED, LoanStatus.DISBURSED)
_FINISHED_DEAL = (PropertyDealStatus.CLOSED, PropertyDealStatus.REJECTED)


class LeadLifecycleError(Exception):
    """A lifecycle rule refused the change; ``message`` is shown to people (409)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class LeadClosedError(LeadLifecycleError):
    """The lead is closed, which is final."""

    def __init__(self) -> None:
        super().__init__(CLOSED_MESSAGE)


class LeadStatusChangeRefused(LeadLifecycleError):
    """The requested status change is not allowed now."""


@dataclass(frozen=True)
class LeadFacts:
    """What the rules look at besides the lead's own status."""

    # The newest positive or negative call (attempts that did not reach the
    # person, such as no answer, are skipped).
    latest_disposition: CallDisposition | None = None
    # References (LN-/RE-) of loan applications and property deals still open.
    open_work: tuple[str, ...] = ()

    @property
    def negative_call(self) -> bool:
        return self.latest_disposition in NEGATIVE_CALLS


def negative_call_message(disposition: CallDisposition) -> str:
    label = _NEGATIVE_CALL_LABEL.get(disposition, "negative")
    return (
        f"The last decisive call was {label}. Before converting, log a connected call "
        "or a callback request."
    )


def open_work_message(refs: Sequence[str]) -> str:
    if len(refs) == 1:
        return f"{refs[0]} is still in progress. Finish or close it first."
    listed = ", ".join(refs[:-1]) + f" and {refs[-1]}"
    return f"{listed} are still in progress. Finish or close them first."


def refusal(current: LeadStatus, target: LeadStatus, facts: LeadFacts) -> str | None:
    """Why the lead can't move from ``current`` to ``target`` now, or None.

    Same-status requests on an open lead return None (a no-op); callers that
    treat them as errors check that themselves.
    """
    if current == LeadStatus.CLOSED:
        return CLOSED_MESSAGE
    if current == LeadStatus.CONVERTED:
        if target != LeadStatus.CLOSED:
            return CONVERTED_MESSAGE
        # Converted -> closed is allowed even after a negative call.
        return open_work_message(facts.open_work) if facts.open_work else None
    if current not in _OPEN_STATUSES or target not in _TARGETS:
        return NOT_ALLOWED_MESSAGE
    if target == LeadStatus.CONVERTED and facts.negative_call:
        assert facts.latest_disposition is not None
        return negative_call_message(facts.latest_disposition)
    if target == LeadStatus.CLOSED and facts.open_work:
        return open_work_message(facts.open_work)
    return None


def status_choices(current: LeadStatus, facts: LeadFacts) -> list[LeadStatusChoice]:
    """The moves offered from ``current``, each with whether it is allowed now."""
    if current == LeadStatus.CONVERTED:
        targets: tuple[LeadStatus, ...] = (LeadStatus.CLOSED,)
    elif current in _OPEN_STATUSES:
        targets = tuple(target for target in _TARGETS if target != current)
    else:
        return []
    choices = []
    for target in targets:
        reason = refusal(current, target, facts)
        choices.append(LeadStatusChoice(status=target.value, allowed=reason is None, reason=reason))
    return choices


def lifecycle_read(lead: Lead, facts: LeadFacts) -> LeadLifecycleRead:
    return LeadLifecycleRead(
        read_only=lead.status == LeadStatus.CLOSED,
        status_choices=status_choices(lead.status, facts),
    )


async def lead_facts(lead_ids: Sequence[UUID]) -> dict[UUID, LeadFacts]:
    """Latest decisive call and open work per lead, on the owner session (see
    module docstring). Every requested id gets an entry."""
    ids = list(dict.fromkeys(lead_ids))
    if not ids:
        return {}
    async with db_session.AsyncSessionLocal() as session:
        latest = dict(
            (
                await session.execute(
                    select(LeadActivity.lead_uuid, LeadActivity.disposition)
                    .where(
                        LeadActivity.lead_uuid.in_(ids),
                        LeadActivity.disposition.in_(DECISIVE_CALLS),
                    )
                    .distinct(LeadActivity.lead_uuid)
                    .order_by(
                        LeadActivity.lead_uuid,
                        LeadActivity.created_at.desc(),
                        LeadActivity.id.desc(),
                    )
                )
            ).all()
        )
        open_work: dict[UUID, list[str]] = {lead_id: [] for lead_id in ids}
        loans = await session.execute(
            select(LoanApplication.lead_uuid, LoanApplication.application_number)
            .where(
                LoanApplication.lead_uuid.in_(ids),
                LoanApplication.status.not_in(_FINISHED_LOAN)
                | (
                    LoanApplication.final_amount_pending
                    & (LoanApplication.status != LoanStatus.REJECTED)
                ),
            )
            .order_by(LoanApplication.application_number)
        )
        for lead_id, number in loans.all():
            open_work[lead_id].append(format_application_ref(number))
        deals = await session.execute(
            select(PropertyDeal.lead_uuid, PropertyDeal.deal_number)
            .where(
                PropertyDeal.lead_uuid.in_(ids),
                PropertyDeal.status.not_in(_FINISHED_DEAL),
            )
            .order_by(PropertyDeal.deal_number)
        )
        for lead_id, number in deals.all():
            open_work[lead_id].append(format_deal_ref(number))
    return {
        lead_id: LeadFacts(
            latest_disposition=latest.get(lead_id),
            open_work=tuple(open_work[lead_id]),
        )
        for lead_id in ids
    }


async def lifecycles_for(leads: Sequence[Lead]) -> dict[UUID, LeadLifecycleRead]:
    facts = await lead_facts([lead.id for lead in leads])
    return {lead.id: lifecycle_read(lead, facts[lead.id]) for lead in leads}


def require_open(lead: Lead) -> None:
    """Refuse any change to a closed lead."""
    if lead.status == LeadStatus.CLOSED:
        raise LeadClosedError


async def require_lead_open(db: AsyncSession, lead_id: UUID) -> None:
    """``require_open`` for a lead reached through one of its records (a loan
    application or property deal), read on the caller's own session."""
    if await db.scalar(select(Lead.status).where(Lead.id == lead_id)) == LeadStatus.CLOSED:
        raise LeadClosedError


async def check_status_change(lead: Lead, new_status: LeadStatus) -> None:
    """Raise a LeadLifecycleError unless the lead may move to ``new_status``."""
    require_open(lead)
    facts = (
        (await lead_facts([lead.id]))[lead.id]
        if new_status in (LeadStatus.CONVERTED, LeadStatus.CLOSED)
        else LeadFacts()
    )
    reason = refusal(lead.status, new_status, facts)
    if reason is not None:
        raise LeadStatusChangeRefused(reason)


def is_closed_lead_violation(exc: DBAPIError) -> bool:
    """Whether a database error is the closed-lead backstop refusing a change."""
    return DB_CLOSED_MESSAGE in str(exc.orig)
