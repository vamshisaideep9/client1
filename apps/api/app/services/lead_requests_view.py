"""What a client asked for on one lead, as the lead's Telecaller sees it.

Loan applications (with their transaction history), card and insurance
requests, property enquiries, site visits, property deals and field tasks of
one lead. Every row is read on the caller's own request session, so RLS decides
which rows exist; values then pass through the Admin's field rules (``modes``)
before they leave the server.

The Telecaller's lead detail and the Team Manager's lead detail (round 5,
item 13) share these mappers, so a manager sees exactly the fields the
member's own screen shows and nothing more.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.field_visibility import FieldVisibilityMode
from app.models.lead import Lead
from app.schemas.telecaller import (
    LoanTxnRead,
    TaskRead,
    TelecallerFinancialEnquiryRead,
    TelecallerLoanApplicationRead,
    TelecallerPropertyDealRead,
    TelecallerPropertyEnquiryRead,
    TelecallerSiteVisitRead,
)
from app.services.field_visibility import project_values
from app.services.field_work import timelines_for
from app.services.loan_information import read_details
from app.services.profile_metadata import task_staff_for_ids
from app.services.telecaller import (
    list_financial_enquiries_for_lead,
    list_loan_applications_for_lead,
    list_property_deals_for_lead,
    list_property_enquiries_for_lead,
    list_site_visits_for_lead,
    list_tasks_for_lead,
    list_txns_for_applications,
)

FieldModes = dict[tuple[str, str], FieldVisibilityMode]


@dataclass(frozen=True)
class LeadRequestsView:
    loan_applications: list[TelecallerLoanApplicationRead]
    financial_enquiries: list[TelecallerFinancialEnquiryRead]
    property_enquiries: list[TelecallerPropertyEnquiryRead]
    site_visits: list[TelecallerSiteVisitRead]
    property_deals: list[TelecallerPropertyDealRead]
    tasks: list[TaskRead]


def to_property_deal_read(deal: Any, modes: FieldModes) -> TelecallerPropertyDealRead:
    return TelecallerPropertyDealRead(
        id=deal.id,
        deal_ref=deal.deal_ref,
        property_title=deal.property.title,
        property_location=deal.property.location,
        status=deal.status,
        site_visit_uuid=deal.site_visit_uuid,
        opened_at=deal.opened_at,
        closed_at=deal.closed_at,
        **project_values(
            modes,
            "property_deal",
            {
                "price_quoted": deal.price_quoted,
                "booking_amount": deal.booking_amount,
                "status_reason": deal.status_reason,
            },
        ),
    )


def to_loan_application_read(
    application: Any, txns: list[LoanTxnRead], modes: FieldModes
) -> TelecallerLoanApplicationRead:
    return TelecallerLoanApplicationRead(
        details=read_details(application, modes),
        id=application.id,
        application_ref=application.application_ref,
        loan_type_id=application.loan_type_id,
        loan_type_name=application.loan_type.label,
        bank_id=application.bank_id,
        bank_name=application.bank.name if application.bank else None,
        fee_outcome=application.fee_outcome,
        status=application.status,
        opened_at=application.opened_at,
        closed_at=application.closed_at,
        form_version=application.form_version,
        form_schema_snapshot=application.form_schema_snapshot,
        form_answers=application.form_answers,
        txns=txns,
        **project_values(
            modes,
            "loan_application",
            {
                "amount_requested": application.amount_requested,
                "amount_sanctioned": application.amount_sanctioned,
                "interest_rate": application.interest_rate,
                "processing_fee": application.processing_fee,
                "status_reason": application.status_reason,
            },
        ),
    )


def to_loan_txn_read(txn: Any, modes: FieldModes) -> LoanTxnRead:
    return LoanTxnRead(
        id=txn.id,
        loan_application_uuid=txn.loan_application_uuid,
        created_at=txn.created_at,
        **project_values(
            modes,
            "loan_transaction",
            {
                "bank_name": txn.bank_name,
                "amount": txn.amount,
                "interest_rate": txn.interest_rate,
                "txn_date": txn.txn_date,
            },
        ),
    )


async def load_lead_requests(db: AsyncSession, lead: Lead, modes: FieldModes) -> LeadRequestsView:
    """Every request and field task on ``lead`` the session can read.

    Loans leads carry loan applications and card/insurance requests; real
    estate leads carry property deals, enquiries and site visits. Rows are
    newest first, with no limit beyond the one lead (the Telecaller's rule)."""
    loan_applications: list[TelecallerLoanApplicationRead] = []
    financial_enquiries: list[TelecallerFinancialEnquiryRead] = []
    if lead.business_line == "loans":
        applications = await list_loan_applications_for_lead(db, lead.id)
        txns_by_application = await list_txns_for_applications(
            db, [application.id for application in applications]
        )
        loan_applications = [
            to_loan_application_read(
                application,
                [
                    to_loan_txn_read(txn, modes)
                    for txn in txns_by_application.get(application.id, [])
                ],
                modes,
            )
            for application in applications
        ]
        financial_enquiries = [
            TelecallerFinancialEnquiryRead(
                id=enquiry.id,
                enquiry_ref=enquiry.enquiry_ref,
                product_name=enquiry.product.label,
                product_category=enquiry.product_category,
                status=enquiry.status,
                submitted_at=enquiry.submitted_at,
            )
            for enquiry in await list_financial_enquiries_for_lead(db, lead.id)
        ]

    property_deals: list[TelecallerPropertyDealRead] = []
    property_enquiries: list[TelecallerPropertyEnquiryRead] = []
    site_visits: list[TelecallerSiteVisitRead] = []
    if lead.business_line == "real_estate":
        property_deals = [
            to_property_deal_read(deal, modes)
            for deal in await list_property_deals_for_lead(db, lead.id)
        ]
        property_enquiries = [
            TelecallerPropertyEnquiryRead.model_validate(enquiry, from_attributes=True)
            for enquiry in await list_property_enquiries_for_lead(db, lead.id)
        ]
        site_visits = [
            TelecallerSiteVisitRead.model_validate(visit, from_attributes=True)
            for visit in await list_site_visits_for_lead(db, lead.id)
        ]

    tasks = await list_tasks_for_lead(db, lead.id)
    # Raiser and Officer names come from a confined function that answers only
    # for the task's own Telecaller or Officer; other callers get no names.
    task_staff = await task_staff_for_ids(db, (task.id for task in tasks))
    # Round 6 S8: the field-work chain timeline, from a confined function that
    # answers only for people in each task's chain.
    timelines = await timelines_for(db, tasks)
    return LeadRequestsView(
        loan_applications=loan_applications,
        financial_enquiries=financial_enquiries,
        property_enquiries=property_enquiries,
        site_visits=site_visits,
        property_deals=property_deals,
        tasks=[
            TaskRead.model_validate(task, from_attributes=True).model_copy(
                update={
                    **(task_staff[task.id].model_dump() if task.id in task_staff else {}),
                    "field_work": timelines.get(task.id),
                }
            )
            for task in tasks
        ],
    )
