"""Telecaller lead follow-up — list/detail/status-update/call-log/home summary.

Every function here runs on the request-scoped `db` session (Depends(get_db)),
not a bypass AsyncSessionLocal session: post-migration e6c7b8f9a0d1, leads_rls
already narrows a telecaller's queries to their own assigned leads, and
lead_activities_rls narrows to their own logged rows. The explicit
`assigned_telecaller_profile_uuid` filters below are defense-in-depth, not the
only wall.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.enquiry import Enquiry
from app.models.lead import Lead, LeadStatus
from app.models.lead_activity import CallDisposition, InterestLevel, LeadActivity
from app.models.loan import FinancialServiceEnquiry, LoanApplication, LoanTxnHistory
from app.models.property_deal import PropertyDeal
from app.models.site_visit import SiteVisit
from app.models.task import Task, TaskStatus, TaskType
from app.schemas.telecaller import (
    LeadActivityCreate,
    LeadActivityRead,
    LeadRequestSummary,
    LoanTxnCreate,
    RequestRef,
    TaskCreate,
    TelecallerLeadUpdate,
)
from app.services.field_work import after_request, plan_request, record_request
from app.services.lead_lifecycle import (
    LeadClosedError,
    check_status_change,
    is_closed_lead_violation,
    require_open,
)
from app.services.leads import lead_number_predicates

_TERMINAL_STATUSES = {LeadStatus.CONVERTED, LeadStatus.CLOSED, LeadStatus.RELEASED}
logger = logging.getLogger(__name__)


class LoanApplicationNotFound(Exception):
    """Raised when the target loan_application isn't visible to this telecaller."""


class LoanApplicationNotLoansLine(Exception):
    """Raised when txn history is entered against a non-loans application."""


class PropertyDealNotFound(Exception):
    """Raised when the target property_deal isn't visible to this telecaller."""


class PropertyDealNotRealEstateLine(Exception):
    """Raised when a property deal is actioned against a non-real-estate lead."""


class RequestNotOnLead(Exception):
    """Raised when a call is linked to a request that is not on the same lead."""


# Request kind -> (model, lead_activities link column). Every model carries a
# lead_uuid, so "belongs to this lead" is one predicate for all five.
_REQUEST_MODELS = {
    "loan_application": (LoanApplication, "loan_application_uuid"),
    "financial_enquiry": (FinancialServiceEnquiry, "financial_service_enquiry_uuid"),
    "property_enquiry": (Enquiry, "enquiry_uuid"),
    "site_visit": (SiteVisit, "site_visit_uuid"),
    "property_deal": (PropertyDeal, "property_deal_uuid"),
}


def activity_request_ref(activity: LeadActivity) -> RequestRef | None:
    for kind, (_model, column) in _REQUEST_MODELS.items():
        value = getattr(activity, column)
        if value is not None:
            return RequestRef(kind=kind, id=value)
    return None


def to_activity_read(activity: LeadActivity) -> LeadActivityRead:
    return LeadActivityRead(
        id=activity.id,
        lead_uuid=activity.lead_uuid,
        disposition=activity.disposition,
        interest_level=activity.interest_level,
        notes=activity.notes,
        follow_up_at=activity.follow_up_at,
        created_at=activity.created_at,
        request=activity_request_ref(activity),
    )


async def ensure_request_on_lead(db: AsyncSession, lead: Lead, ref: RequestRef) -> None:
    """The linked request must exist, be visible to the caller and hang off
    this same lead; otherwise the call could be filed against another
    client's application."""
    model, _column = _REQUEST_MODELS[ref.kind]
    found = await db.scalar(select(model.id).where(model.id == ref.id, model.lead_uuid == lead.id))
    if found is None:
        raise RequestNotOnLead


async def list_financial_enquiries_for_lead(
    db: AsyncSession, lead_id: UUID
) -> list[FinancialServiceEnquiry]:
    stmt = (
        select(FinancialServiceEnquiry)
        .where(FinancialServiceEnquiry.lead_uuid == lead_id)
        .options(selectinload(FinancialServiceEnquiry.product))
        .order_by(FinancialServiceEnquiry.submitted_at.desc())
    )
    return list((await db.scalars(stmt)).all())


async def list_property_enquiries_for_lead(db: AsyncSession, lead_id: UUID) -> list[Enquiry]:
    stmt = select(Enquiry).where(Enquiry.lead_uuid == lead_id).order_by(Enquiry.created_at.desc())
    return list((await db.scalars(stmt)).all())


async def list_site_visits_for_lead(db: AsyncSession, lead_id: UUID) -> list[SiteVisit]:
    stmt = (
        select(SiteVisit)
        .where(SiteVisit.lead_uuid == lead_id)
        .order_by(SiteVisit.created_at.desc())
    )
    return list((await db.scalars(stmt)).all())


async def request_summaries_for_leads(
    db: AsyncSession, lead_ids: list[UUID]
) -> dict[UUID, list[LeadRequestSummary]]:
    """Every request on each lead, newest first: what was asked for and when."""
    by_lead: dict[UUID, list[LeadRequestSummary]] = {lead_id: [] for lead_id in lead_ids}
    if not lead_ids:
        return by_lead

    for application in await db.scalars(
        select(LoanApplication)
        .where(LoanApplication.lead_uuid.in_(lead_ids))
        .options(selectinload(LoanApplication.loan_type))
    ):
        by_lead[application.lead_uuid].append(
            LeadRequestSummary(
                kind="loan_application",
                id=application.id,
                title=application.loan_type.label,
                status=application.status.value,
                applied_at=application.opened_at,
            )
        )
    for enquiry in await db.scalars(
        select(FinancialServiceEnquiry)
        .where(FinancialServiceEnquiry.lead_uuid.in_(lead_ids))
        .options(selectinload(FinancialServiceEnquiry.product))
    ):
        by_lead[enquiry.lead_uuid].append(
            LeadRequestSummary(
                kind="financial_enquiry",
                id=enquiry.id,
                title=enquiry.product.label,
                status=enquiry.status,
                applied_at=enquiry.submitted_at,
            )
        )
    for enquiry in await db.scalars(select(Enquiry).where(Enquiry.lead_uuid.in_(lead_ids))):
        by_lead[enquiry.lead_uuid].append(
            LeadRequestSummary(
                kind="property_enquiry",
                id=enquiry.id,
                title=enquiry.title,
                status=enquiry.status.value,
                applied_at=enquiry.created_at,
            )
        )
    for visit in await db.scalars(select(SiteVisit).where(SiteVisit.lead_uuid.in_(lead_ids))):
        by_lead[visit.lead_uuid].append(
            LeadRequestSummary(
                kind="site_visit",
                id=visit.id,
                title=visit.title,
                status=visit.status.value,
                applied_at=visit.created_at,
            )
        )
    for deal in await db.scalars(
        select(PropertyDeal)
        .where(PropertyDeal.lead_uuid.in_(lead_ids))
        .options(selectinload(PropertyDeal.property))
    ):
        by_lead[deal.lead_uuid].append(
            LeadRequestSummary(
                kind="property_deal",
                id=deal.id,
                title=deal.property.title,
                status=deal.status.value,
                applied_at=deal.opened_at,
            )
        )

    for summaries in by_lead.values():
        summaries.sort(key=lambda summary: _aware(summary.applied_at), reverse=True)
    return by_lead


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


async def list_client_journeys(
    db: AsyncSession, lead: Lead, staff_profile_uuid: UUID
) -> list[Lead]:
    """Every lead for the same client and line that is assigned to this
    Telecaller (current journey included), newest first."""
    stmt = (
        select(Lead)
        .where(
            Lead.mobile == lead.mobile,
            Lead.business_line == lead.business_line,
            Lead.assigned_telecaller_profile_uuid == staff_profile_uuid,
        )
        .order_by(Lead.created_at.desc())
    )
    return list((await db.scalars(stmt)).all())


async def list_activities_for_leads(
    db: AsyncSession, lead_ids: list[UUID], staff_profile_uuid: UUID
) -> dict[UUID, list[LeadActivity]]:
    """The caller's own calls on these leads (explicit filter on top of
    lead_activities_rls, which already narrows to own rows)."""
    by_lead: dict[UUID, list[LeadActivity]] = {lead_id: [] for lead_id in lead_ids}
    if not lead_ids:
        return by_lead
    stmt = (
        select(LeadActivity)
        .where(
            LeadActivity.lead_uuid.in_(lead_ids),
            LeadActivity.telecaller_staff_profile_uuid == staff_profile_uuid,
        )
        .order_by(LeadActivity.created_at.desc())
    )
    for activity in await db.scalars(stmt):
        by_lead[activity.lead_uuid].append(activity)
    return by_lead


async def list_assigned_leads(
    db: AsyncSession,
    staff_profile_uuid: UUID,
    status_filter: str | None = None,
    *,
    lead_number: int | None = None,
) -> list[Lead]:
    stmt = select(Lead).where(
        Lead.assigned_telecaller_profile_uuid == staff_profile_uuid,
        *lead_number_predicates(lead_number),
    )
    if status_filter is not None:
        stmt = stmt.where(Lead.status == LeadStatus(status_filter))
    stmt = stmt.order_by(Lead.updated_at.desc())
    return list((await db.scalars(stmt)).all())


async def get_last_activities(db: AsyncSession, lead_ids: list[UUID]) -> dict[UUID, LeadActivity]:
    """Most recent lead_activities row per lead id (empty dict if lead_ids is empty)."""
    if not lead_ids:
        return {}
    stmt = (
        select(LeadActivity)
        .where(LeadActivity.lead_uuid.in_(lead_ids))
        .order_by(LeadActivity.lead_uuid, LeadActivity.created_at.desc())
    )
    rows = (await db.scalars(stmt)).all()
    last_by_lead: dict[UUID, LeadActivity] = {}
    for row in rows:
        last_by_lead.setdefault(row.lead_uuid, row)
    return last_by_lead


async def get_lead_for_telecaller(
    db: AsyncSession, lead_id: UUID, staff_profile_uuid: UUID, *, for_update: bool = False
) -> Lead | None:
    """The caller's assigned lead. ``for_update`` row-locks and re-reads it, so
    a status change, call or task is checked against the lead as it is now
    and two changes to one lead run one after the other."""
    stmt = select(Lead).where(
        Lead.id == lead_id, Lead.assigned_telecaller_profile_uuid == staff_profile_uuid
    )
    if for_update:
        stmt = stmt.with_for_update(of=Lead).execution_options(populate_existing=True)
    return await db.scalar(stmt)


async def list_activities_for_lead(db: AsyncSession, lead_id: UUID) -> list[LeadActivity]:
    stmt = (
        select(LeadActivity)
        .where(LeadActivity.lead_uuid == lead_id)
        .order_by(LeadActivity.created_at.desc())
    )
    return list((await db.scalars(stmt)).all())


async def update_lead(db: AsyncSession, lead: Lead, payload: TelecallerLeadUpdate) -> Lead:
    """Move the lead to another status under the lifecycle rules
    (services/lead_lifecycle.py). Pass a lead read ``for_update``."""
    if payload.status is not None:
        new_status = LeadStatus(payload.status)
        await check_status_change(lead, new_status)
        lead.status = new_status
    try:
        await db.commit()
    except DBAPIError as exc:
        await db.rollback()
        if is_closed_lead_violation(exc):
            raise LeadClosedError from exc
        raise
    await db.refresh(lead)
    return lead


async def log_call_activity(
    db: AsyncSession, lead: Lead, staff_profile_uuid: UUID, payload: LeadActivityCreate
) -> LeadActivity:
    """Insert a call-attempt row. First contact on an ASSIGNED lead bumps it to
    WORKING (design doc §6 flow 2). A linked request must be on this lead. A
    closed lead takes no new calls; pass a lead read ``for_update``."""
    require_open(lead)
    links: dict[str, UUID] = {}
    if payload.request is not None:
        await ensure_request_on_lead(db, lead, payload.request)
        links[_REQUEST_MODELS[payload.request.kind][1]] = payload.request.id
    activity = LeadActivity(
        **links,
        lead_uuid=lead.id,
        telecaller_staff_profile_uuid=staff_profile_uuid,
        business_line=lead.business_line,
        disposition=CallDisposition(payload.disposition),
        interest_level=InterestLevel(payload.interest_level) if payload.interest_level else None,
        notes=payload.notes,
        follow_up_at=payload.follow_up_at,
    )
    db.add(activity)
    if lead.status == LeadStatus.ASSIGNED:
        lead.status = LeadStatus.WORKING
    await db.commit()
    await db.refresh(activity)
    return activity


async def get_home_summary(
    db: AsyncSession, staff_profile_uuid: UUID
) -> tuple[list[tuple[Lead, datetime]], dict[str, int]]:
    """Returns (follow_ups_due, counts_by_status).

    follow_ups_due pairs a lead with its most recent activity's follow_up_at, for
    every non-terminal assigned lead whose latest logged attempt has a
    follow_up_at at or before now. Sorted soonest-first.
    """
    leads = await list_assigned_leads(db, staff_profile_uuid)
    counts: dict[str, int] = {}
    for lead in leads:
        counts[lead.status.value] = counts.get(lead.status.value, 0) + 1

    if not leads:
        return [], counts

    last_by_lead = await get_last_activities(db, [lead.id for lead in leads])
    now = datetime.now(UTC)
    due: list[tuple[Lead, datetime]] = []
    for lead in leads:
        if lead.status in _TERMINAL_STATUSES:
            continue
        activity = last_by_lead.get(lead.id)
        if activity is None or activity.follow_up_at is None:
            continue
        follow_up_at = activity.follow_up_at
        if follow_up_at.tzinfo is None:
            follow_up_at = follow_up_at.replace(tzinfo=UTC)
        if follow_up_at <= now:
            due.append((lead, activity.follow_up_at))
    due.sort(key=lambda pair: pair[1])
    return due, counts


async def list_loan_applications_for_lead(db: AsyncSession, lead_id: UUID) -> list[LoanApplication]:
    """Loan applications hanging off a lead, loan_type/bank preloaded. Call only
    for a loans-line lead — real-estate leads have no loan_applications."""
    stmt = (
        select(LoanApplication)
        .where(LoanApplication.lead_uuid == lead_id)
        .options(
            selectinload(LoanApplication.loan_type),
            selectinload(LoanApplication.bank),
            selectinload(LoanApplication.details),
        )
        .order_by(LoanApplication.opened_at.desc())
    )
    return list((await db.scalars(stmt)).all())


async def list_txns_for_applications(
    db: AsyncSession, application_ids: list[UUID]
) -> dict[UUID, list[LoanTxnHistory]]:
    if not application_ids:
        return {}
    stmt = (
        select(LoanTxnHistory)
        .where(LoanTxnHistory.loan_application_uuid.in_(application_ids))
        .order_by(LoanTxnHistory.created_at.desc())
    )
    rows = (await db.scalars(stmt)).all()
    by_application: dict[UUID, list[LoanTxnHistory]] = {aid: [] for aid in application_ids}
    for row in rows:
        by_application.setdefault(row.loan_application_uuid, []).append(row)
    return by_application


async def get_application_for_telecaller(
    db: AsyncSession, application_id: UUID, staff_profile_uuid: UUID
) -> LoanApplication:
    """Defense-in-depth atop loan_txn_history_rls: confirms the application's
    lead is assigned to this telecaller and the line is loans (FR-6.5 scope).

    loan_type/bank are eager-loaded: the progress-update route (loan lifecycle
    progression slice) reads both to shape its response, and async SQLAlchemy
    has no implicit lazy load."""
    application = await db.scalar(
        select(LoanApplication)
        .join(Lead, Lead.id == LoanApplication.lead_uuid)
        .options(
            selectinload(LoanApplication.loan_type),
            selectinload(LoanApplication.bank),
            selectinload(LoanApplication.details),
        )
        .where(
            LoanApplication.id == application_id,
            Lead.assigned_telecaller_profile_uuid == staff_profile_uuid,
        )
    )
    if application is None:
        raise LoanApplicationNotFound
    if application.business_line != "loans":
        raise LoanApplicationNotLoansLine
    return application


async def add_txn_history(
    db: AsyncSession,
    application: LoanApplication,
    staff_profile_uuid: UUID,
    payload: LoanTxnCreate,
) -> LoanTxnHistory:
    txn = LoanTxnHistory(
        loan_application_uuid=application.id,
        business_line=application.business_line,
        entered_by_staff_profile_uuid=staff_profile_uuid,
        bank_name=payload.bank_name,
        amount=payload.amount,
        interest_rate=payload.interest_rate,
        txn_date=payload.txn_date,
    )
    db.add(txn)
    await db.commit()
    await db.refresh(txn)
    return txn


async def list_property_deals_for_lead(db: AsyncSession, lead_id: UUID) -> list[PropertyDeal]:
    """Property deals hanging off a lead, property preloaded. Call only for a
    real-estate-line lead — loans leads have no property_deals."""
    stmt = (
        select(PropertyDeal)
        .where(PropertyDeal.lead_uuid == lead_id)
        .options(selectinload(PropertyDeal.property))
        .order_by(PropertyDeal.opened_at.desc())
    )
    return list((await db.scalars(stmt)).all())


async def get_deal_for_telecaller(
    db: AsyncSession, deal_id: UUID, staff_profile_uuid: UUID
) -> PropertyDeal:
    """Defense-in-depth atop property_deals_rls: confirms the deal's lead is
    assigned to this telecaller and the line is real_estate."""
    deal = await db.scalar(
        select(PropertyDeal)
        .join(Lead, Lead.id == PropertyDeal.lead_uuid)
        .options(selectinload(PropertyDeal.property))
        .where(
            PropertyDeal.id == deal_id,
            Lead.assigned_telecaller_profile_uuid == staff_profile_uuid,
        )
    )
    if deal is None:
        raise PropertyDealNotFound
    if deal.business_line != "real_estate":
        raise PropertyDealNotRealEstateLine
    return deal


async def raise_task(
    db: AsyncSession,
    lead: Lead,
    staff_profile_uuid: UUID,
    payload: TaskCreate,
    *,
    actor_uuid: UUID,
) -> Task:
    """Raise a field-work request on the lead (round 6 S8 chain).

    It waits for the Telecaller's Team Manager to approve; with no Team
    Manager it goes straight to an Officers' Team Manager, and with neither it
    joins the round-robin pool and is assigned at once when an officer is
    free. A closed lead takes no new tasks; pass a lead read ``for_update``.
    """
    require_open(lead)
    plan = await plan_request(
        raiser=staff_profile_uuid, business_line=lead.business_line, lead_id=lead.id
    )
    task = Task(
        raised_by_staff_profile_uuid=staff_profile_uuid,
        business_line=lead.business_line,
        task_type=TaskType.DOCUMENT_COLLECTION,
        lead_uuid=lead.id,
        notes=payload.notes,
        due_at=payload.due_at,
        **plan.task_fields(datetime.now(UTC)),
    )
    db.add(task)
    await db.flush()
    await record_request(db, task, plan, actor_uuid=actor_uuid)
    await db.commit()
    await db.refresh(task)
    await after_request(task, plan)
    if plan.status == TaskStatus.UNASSIGNED:
        await db.refresh(task)
    return task


async def list_tasks_for_lead(db: AsyncSession, lead_id: UUID) -> list[Task]:
    stmt = select(Task).where(Task.lead_uuid == lead_id).order_by(Task.created_at.desc())
    return list((await db.scalars(stmt)).all())
