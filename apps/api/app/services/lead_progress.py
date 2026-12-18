"""Derived lead progress (client feedback round 6, S10b).

What people see as a lead's progress is derived from facts the server already
holds; no status is stored. ``derive_progress`` is the one rule; ``progress_for``
gathers the facts for a page of leads in a fixed number of queries.

Rule
----
With loan applications, the most advanced one governs (closed, then
disbursed, then any other in-process stage, then new/assigned/contacted, then
rejected):

- new, assigned, contacted -> ``open``
- docs collected, submitted to bank, under review, sanctioned ("Approved"),
  agreement collected, agreement submitted to bank, disbursed, on hold ->
  ``under_process``
- closed -> ``converted``
- rejected -> ``not_converted``

Calls: connected and callback requested are positive; Not interested, Wrong
number and Number does not exist are negative; no answer, busy, switched off
and not connected are attempts that never change progress. When the lead's
latest decisive (positive or negative) call is negative, the lead is
``not_converted``, unless something happened after that call: a loan
application reached a recorded stage (opened, submitted, sanctioned,
disbursed or closed), or the lead was reassigned, resubmitted or released.
A later positive call ends it the same way, because it becomes the latest
decisive call.

A negative call on a lead whose governing application is disbursed or closed
(or, without an application, a converted lead) leaves the progress alone and
sets ``needs_review`` instead, for the Team Manager, the Admin and the
introducing Agent.

Without a loan application the lead's own status is used: converted ->
``converted``; closed -> ``not_converted``; new or released -> ``new``, or
``resubmitted`` when the introducing Agent resubmitted it after the latest
call; assigned or working -> ``resubmitted`` or ``reassigned`` when that
hand-over came after the latest call, ``assigned`` before any call, else
``open``. Property deals and credit-card or insurance enquiries do not count.

Visibility
----------
The facts are read on the owner session, like ``lead_lifecycle.lead_facts``:
the rule is about every call on the lead, while a Telecaller's own session
sees only the calls they logged and Agents and Clients see none. Callers pass
only leads they have already authorized for the requester. Nothing but the
derived label and flag leaves this module. Clients get the label only. Since
the user decision of 2026-12-18 the introducing Agent also gets the flag: the
Agent already sees the lead's call outcomes in its history.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select

from app.db import session as db_session
from app.models.lead import Lead, LeadStatus
from app.models.lead_activity import DECISIVE_CALLS, NEGATIVE_CALLS, CallDisposition, LeadActivity
from app.models.loan import LoanApplication, LoanStatus
from app.schemas.lead_progress import LeadProgressLiteral

OPEN_LOAN_STATUSES = frozenset({LoanStatus.NEW, LoanStatus.ASSIGNED, LoanStatus.CONTACTED})
UNDER_PROCESS_LOAN_STATUSES = frozenset(
    {
        LoanStatus.DOCS_COLLECTED,
        LoanStatus.SUBMITTED_TO_BANK,
        LoanStatus.UNDER_REVIEW,
        LoanStatus.SANCTIONED,
        LoanStatus.AGREEMENT_COLLECTED,
        LoanStatus.AGREEMENT_SUBMITTED_TO_BANK,
        LoanStatus.DISBURSED,
        LoanStatus.ON_HOLD,
    }
)
# A negative call on these flags the lead for review instead of changing it.
REVIEW_LOAN_STATUSES = frozenset({LoanStatus.DISBURSED, LoanStatus.CLOSED})


def _loan_rank(status: LoanStatus) -> int:
    if status == LoanStatus.CLOSED:
        return 5
    if status == LoanStatus.DISBURSED:
        return 4
    if status in UNDER_PROCESS_LOAN_STATUSES:
        return 3
    if status in OPEN_LOAN_STATUSES:
        return 2
    return 1  # rejected


def _loan_progress(status: LoanStatus) -> LeadProgressLiteral:
    if status == LoanStatus.CLOSED:
        return "converted"
    if status == LoanStatus.REJECTED:
        return "not_converted"
    if status in OPEN_LOAN_STATUSES:
        return "open"
    return "under_process"


@dataclass(frozen=True)
class LoanFact:
    status: LoanStatus
    # When the application last reached a recorded stage: the latest of
    # opened, submitted, sanctioned, disbursed and closed. Other stage moves
    # carry no time of their own.
    stage_at: datetime


@dataclass(frozen=True)
class CallFact:
    disposition: CallDisposition
    at: datetime


@dataclass(frozen=True)
class ProgressFacts:
    loans: tuple[LoanFact, ...] = ()
    # The newest positive or negative call, by anyone.
    decisive_call: CallFact | None = None
    # When the newest call of any outcome was logged.
    last_call_at: datetime | None = None


@dataclass(frozen=True)
class LeadProgressResult:
    progress: LeadProgressLiteral
    needs_review: bool = False


def _latest(*values: datetime | None) -> datetime | None:
    present = [value for value in values if value is not None]
    return max(present) if present else None


def derive_progress(lead: Lead, facts: ProgressFacts) -> LeadProgressResult:
    """The lead's progress label and review flag (see the module docstring)."""
    call = facts.decisive_call
    hand_over = _latest(lead.last_reassigned_at, lead.last_resubmitted_at, lead.released_at)

    if facts.loans:
        governing = max(facts.loans, key=lambda loan: _loan_rank(loan.status))
        progress = _loan_progress(governing.status)
        moved_at = _latest(
            hand_over,
            *(loan.stage_at for loan in facts.loans if loan.status != LoanStatus.REJECTED),
        )
        negative = (
            call is not None
            and call.disposition in NEGATIVE_CALLS
            and (moved_at is None or call.at > moved_at)
        )
        if not negative:
            return LeadProgressResult(progress)
        if governing.status in REVIEW_LOAN_STATUSES:
            return LeadProgressResult(progress, needs_review=True)
        return LeadProgressResult("not_converted")

    negative = (
        call is not None
        and call.disposition in NEGATIVE_CALLS
        and (hand_over is None or call.at > hand_over)
    )
    if lead.status == LeadStatus.CONVERTED:
        return LeadProgressResult("converted", needs_review=negative)
    if lead.status == LeadStatus.CLOSED or negative:
        return LeadProgressResult("not_converted")

    last_call_at = facts.last_call_at

    def since_last_call(moment: datetime | None) -> bool:
        return moment is not None and (last_call_at is None or moment > last_call_at)

    if lead.status in (LeadStatus.NEW, LeadStatus.RELEASED):
        return LeadProgressResult(
            "resubmitted" if since_last_call(lead.last_resubmitted_at) else "new"
        )
    if since_last_call(lead.last_resubmitted_at):
        return LeadProgressResult("resubmitted")
    if since_last_call(lead.last_reassigned_at):
        return LeadProgressResult("reassigned")
    if lead.status == LeadStatus.ASSIGNED and (
        last_call_at is None or since_last_call(lead.released_at)
    ):
        return LeadProgressResult("assigned")
    return LeadProgressResult("open")


def _stage_at(row: object) -> datetime:
    moments = [
        getattr(row, name)
        for name in ("opened_at", "submitted_at", "sanctioned_at", "disbursed_at", "closed_at")
    ]
    return max(moment for moment in moments if moment is not None)


async def progress_facts(lead_ids: Iterable[UUID]) -> dict[UUID, ProgressFacts]:
    """Facts for each lead, in three owner-session queries whatever the page
    size. Every requested id gets an entry. Callers pass authorized ids only."""
    ids = list(dict.fromkeys(lead_ids))
    if not ids:
        return {}
    loans: dict[UUID, list[LoanFact]] = {lead_id: [] for lead_id in ids}
    async with db_session.AsyncSessionLocal() as session:
        loan_rows = await session.execute(
            select(
                LoanApplication.lead_uuid,
                LoanApplication.status,
                LoanApplication.opened_at,
                LoanApplication.submitted_at,
                LoanApplication.sanctioned_at,
                LoanApplication.disbursed_at,
                LoanApplication.closed_at,
            ).where(LoanApplication.lead_uuid.in_(ids))
        )
        for row in loan_rows.all():
            loans[row.lead_uuid].append(LoanFact(status=row.status, stage_at=_stage_at(row)))
        decisive = {
            lead_id: CallFact(disposition=disposition, at=at)
            for lead_id, disposition, at in (
                await session.execute(
                    select(
                        LeadActivity.lead_uuid,
                        LeadActivity.disposition,
                        LeadActivity.created_at,
                    )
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
        }
        last_call = dict(
            (
                await session.execute(
                    select(LeadActivity.lead_uuid, func.max(LeadActivity.created_at))
                    .where(LeadActivity.lead_uuid.in_(ids))
                    .group_by(LeadActivity.lead_uuid)
                )
            ).all()
        )
    return {
        lead_id: ProgressFacts(
            loans=tuple(loans[lead_id]),
            decisive_call=decisive.get(lead_id),
            last_call_at=last_call.get(lead_id),
        )
        for lead_id in ids
    }


async def progress_for(leads: Sequence[Lead]) -> dict[UUID, LeadProgressResult]:
    """Progress for leads the caller is already authorized to read."""
    facts = await progress_facts(lead.id for lead in leads)
    return {lead.id: derive_progress(lead, facts[lead.id]) for lead in leads}


async def progress_for_lead_ids(lead_ids: Iterable[UUID]) -> dict[UUID, LeadProgressLiteral]:
    """The label only, for leads reached through a record (a Client's own loan
    applications). Loads the leads on the owner session; ids must already be
    authorized for the requester."""
    ids = list(dict.fromkeys(lead_ids))
    if not ids:
        return {}
    async with db_session.AsyncSessionLocal() as session:
        leads = list((await session.scalars(select(Lead).where(Lead.id.in_(ids)))).all())
    results = await progress_for(leads)
    return {lead_id: result.progress for lead_id, result in results.items()}
