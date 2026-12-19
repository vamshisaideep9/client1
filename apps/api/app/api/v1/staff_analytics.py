"""GET /api/v1/me/analytics — the caller's own analytics (see the service).

The role and the profile used for every filter come from the verified token
(CurrentUser), never from the request. Admin keeps its platform reports in
api/v1/reporting.py; Clients have no analytics.

Period: either ``date_from`` + ``date_to`` (inclusive IST calendar dates, at
most 366 days, not in the future) or the legacy ``days`` (snapped to 7/30/90
and ending today). Business line: always the request's effective line (the
dashboard line switcher's X-Business-Line header, validated against the
token), so analytics never disagree with the line-scoped RLS of the same
request. Every other filter only narrows the caller's own rows, and a filter
that does not apply to the caller's role, to the business line, or to a field
the Admin hides from the role is rejected rather than ignored. Lead, product
and status filters are repeatable (``?loan_status=a&loan_status=b``, at most
50 values each): values of one filter are alternatives, different filters
must all match.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentUser, get_active_user
from app.db.session import get_db
from app.schemas.staff_analytics import StaffAnalyticsResponse
from app.schemas.telecaller import PropertyCategoryLiteral, PropertySubtypeLiteral
from app.services.staff_analytics import (
    AMOUNT_LIMIT,
    MAX_FILTER_VALUES,
    ROLE_FILTERS,
    AnalyticsWindow,
    InvalidAnalyticsFilter,
    InvalidAnalyticsWindow,
    StaffAnalyticsFilters,
    agent_analytics,
    employee_analytics,
    filter_values,
    hidden_filters,
    resolve_analytics_window,
    sub_admin_analytics,
    telecaller_analytics,
    validate_filters,
)

router = APIRouter()

_CallStatus = Literal[
    "connected",
    "no_answer",
    "busy",
    "switched_off",
    "wrong_number",
    "callback_requested",
    "not_interested",
    "not_connected",
    "number_not_exist",
]
_LoanStatus = Literal[
    "new",
    "assigned",
    "contacted",
    "docs_collected",
    "submitted_to_bank",
    "under_review",
    "sanctioned",
    "agreement_collected",
    "agreement_submitted_to_bank",
    "disbursed",
    "closed",
    "rejected",
    "on_hold",
]
_DealStatus = Literal[
    "new",
    "contacted",
    "site_visit_done",
    "negotiation",
    "booked",
    "agreement_signed",
    "closed",
    "rejected",
    "on_hold",
]
_CommissionStatus = Literal["pending", "paid", "cancelled"]
_LeadStatus = Literal["new", "assigned", "working", "converted", "closed", "released"]
_TaskType = Literal["document_collection", "property_visit", "background_check"]
_ContentStatus = Literal["draft", "pending_approval", "approved", "live", "rejected", "archived"]
_Placement = Literal["homepage", "financial_services", "properties", "dashboard", "homepage_ad"]
_MAX = MAX_FILTER_VALUES


def _unprocessable(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


def _window(
    date_from: date | None, date_to: date | None, days: int, now: datetime
) -> AnalyticsWindow:
    try:
        return resolve_analytics_window(date_from, date_to, days, now)
    except InvalidAnalyticsWindow as exc:
        raise _unprocessable(str(exc)) from exc


@router.get("/analytics", response_model=StaffAnalyticsResponse)
async def my_analytics(
    response: Response,
    days: int = Query(30, ge=1, le=365, description="Legacy period in days (7, 30 or 90)."),
    date_from: date | None = Query(None, description="First IST day of the period, inclusive."),
    date_to: date | None = Query(None, description="Last IST day of the period, inclusive."),
    call_status: list[_CallStatus] | None = Query(
        None, max_length=_MAX, description="Telecaller: calls with any of these outcomes."
    ),
    interest: list[Literal["hot", "warm", "cold"]] | None = Query(
        None, max_length=_MAX, description="Telecaller: calls with any of these interest levels."
    ),
    loan_status: list[_LoanStatus] | None = Query(
        None,
        max_length=_MAX,
        description=(
            "Telecaller, Employee, Agent (loans line): leads with a loan application in "
            "any of these statuses."
        ),
    ),
    lead_source: list[Literal["direct", "agent", "client"]] | None = Query(
        None, max_length=_MAX, description="Telecaller: leads from any of these referral sources."
    ),
    lead_status: list[_LeadStatus] | None = Query(
        None, max_length=_MAX, description="Agent: leads in any of these statuses."
    ),
    task_type: list[_TaskType] | None = Query(
        None, max_length=_MAX, description="Employee: tasks of any of these types."
    ),
    loan_type_id: list[UUID] | None = Query(
        None,
        max_length=_MAX,
        description=(
            "Telecaller, Employee, Agent (loans line): leads with a loan application for "
            "any of these financial products. With bank_id, loan_status and (Telecaller) "
            "the amount, one application must match them all."
        ),
    ),
    bank_id: list[UUID] | None = Query(
        None,
        max_length=_MAX,
        description="Telecaller, Employee, Agent (loans line): applications with these banks.",
    ),
    deal_status: list[_DealStatus] | None = Query(
        None,
        max_length=_MAX,
        description="Telecaller, Employee, Agent (real estate line): deals in these statuses.",
    ),
    property_category: list[PropertyCategoryLiteral] | None = Query(
        None,
        max_length=_MAX,
        description=(
            "Telecaller, Employee, Agent (real estate line): deals on a property of any of "
            "these categories."
        ),
    ),
    property_subtype: list[PropertySubtypeLiteral] | None = Query(
        None,
        max_length=_MAX,
        description=(
            "Telecaller, Employee, Agent (real estate line): deals on a property of any of "
            "these subtypes."
        ),
    ),
    commission_status: list[_CommissionStatus] | None = Query(
        None,
        max_length=_MAX,
        description="Agent: commissions in these statuses (and the leads behind them).",
    ),
    amount_min: Decimal | None = Query(
        None,
        ge=0,
        le=AMOUNT_LIMIT,
        description=(
            "Rupees. Telecaller: requested loan amount or quoted property price, while "
            "the Admin shows it to Telecallers. Agent: agreed commission."
        ),
    ),
    amount_max: Decimal | None = Query(
        None, ge=0, le=AMOUNT_LIMIT, description="Rupees; see amount_min."
    ),
    content_type: Literal["banners", "offers"] | None = Query(
        None, description="Sub Admin: only banners or only offers."
    ),
    content_status: _ContentStatus | None = Query(
        None,
        description=(
            "Sub Admin: content in this review status. For offers, approved includes "
            "scheduled, live means active and archived includes expired."
        ),
    ),
    placement: _Placement | None = Query(
        None, description="Sub Admin: banners in this placement (leaves offers out)."
    ),
    banner_type: Literal["default", "personalized", "action"] | None = Query(
        None, description="Sub Admin: banners of this type (leaves offers out)."
    ),
    discount_type: Literal["percentage", "flat", "cashback-tie"] | None = Query(
        None, description="Sub Admin: offers with this discount type (leaves banners out)."
    ),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> StaffAnalyticsResponse:
    response.headers["Cache-Control"] = "private, no-store"
    now = datetime.now(UTC)
    role = current_user.role
    window = _window(date_from, date_to, days, now)

    line = current_user.business_line
    business_line = line if line in ("loans", "real_estate") else None
    filters = StaffAnalyticsFilters(
        business_line=business_line,
        call_status=filter_values(call_status),
        interest=filter_values(interest),
        loan_status=filter_values(loan_status),
        lead_source=filter_values(lead_source),
        lead_status=filter_values(lead_status),
        task_type=filter_values(task_type),
        loan_type_id=filter_values(loan_type_id),
        bank_id=filter_values(bank_id),
        deal_status=filter_values(deal_status),
        property_category=filter_values(property_category),
        property_subtype=filter_values(property_subtype),
        commission_status=filter_values(commission_status),
        amount_min=amount_min,
        amount_max=amount_max,
        content_type=content_type,
        content_status=content_status,
        placement=placement,
        banner_type=banner_type,
        discount_type=discount_type,
    )
    if role in ROLE_FILTERS:
        try:
            await validate_filters(db, role, business_line, filters)
        except InvalidAnalyticsFilter as exc:
            raise _unprocessable(str(exc)) from exc

    if role in ("telecaller", "employee"):
        if current_user.staff_profile_uuid is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No staff profile on this account.")
        builder = telecaller_analytics if role == "telecaller" else employee_analytics
        result = await builder(db, current_user.staff_profile_uuid, window, now, filters)
        return result.model_copy(
            update={"hidden_filters": await hidden_filters(db, role, business_line)}
        )
    if role == "agent":
        if current_user.agent_profile_uuid is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No agent profile on this account.")
        return await agent_analytics(
            db, current_user.agent_profile_uuid, current_user.id, window, now, filters
        )
    if role == "sub_admin":
        return await sub_admin_analytics(db, current_user.id, window, now, filters)
    raise HTTPException(
        status.HTTP_403_FORBIDDEN, "Personal analytics are for staff and agent accounts."
    )
