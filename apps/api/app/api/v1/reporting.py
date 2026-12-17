"""Admin analytics & reporting endpoints (FR-16.1-16.3, feature-status.md §3 #2).

New router file rather than an addition to api/v1/admin.py (already 949 lines
before this slice; the repo has 26 per-domain routers, so a new one is the
convention here, not an exception). Mounted at /api/v1/admin/reports in
main.py.

Gated by `deps.require_platform_admin` (feature-status.md §2-20), not the
role-only `deps.require_admin`: every RLS admin-bypass predicate in this
codebase is `role='admin' AND platform_scope='true'`. A line-scoped admin
who passed a role-only guard would not get a 403 -- they would get a
*silently partial* result set from these aggregate queries, which is worse,
because the numbers would still look real.

The StreamingResponse trap. A generator that lazily awaits db.execute(...)
while the HTTP body streams can outlive Depends(get_db)'s teardown, and
there is zero precedent for this pattern anywhere in this codebase to copy.
Every export handler below therefore fetches and fully materializes its rows
BEFORE constructing the StreamingResponse; the generator that follows
(_csv_chunks) touches only the in-memory list, never the session.

No audit-log row is written for an export. It is a read, in the same
category as GET /admin/leads and GET /admin/audit-log itself, neither of
which is audited -- adding one would cost a new AuditAction enum value, its
own direct-to-5432 migration, and a rolling restart (ADR-0004) for something
FR-16 does not ask for.
"""

from __future__ import annotations

import io
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

import xlsxwriter
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.brand import LOGO_PNG, branded_filename
from app.core.deps import CurrentUser, get_active_user, require_platform_admin
from app.db.session import get_db
from app.schemas.reporting import (
    AgentsReportResponse,
    AgentsReportRow,
    AgentsSummary,
    DealsReportResponse,
    DealsReportRow,
    LeadsReportResponse,
    LeadsReportRow,
    LoansReportResponse,
    LoansReportRow,
    ReportSummary,
    ReportTelecallerOption,
    TeamPerformanceSummary,
)
from app.schemas.telecaller import PropertySubtypeLiteral
from app.services import reporting
from app.services.admin_powers import limit_line
from app.services.csv_export import csv_cell as _csv_cell
from app.services.csv_export import csv_chunks as _csv_chunks
from app.services.staff_analytics import AMOUNT_LIMIT, MAX_FILTER_VALUES, filter_values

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
_Interest = Literal["hot", "warm", "cold"]
_LeadStatus = Literal["new", "assigned", "working", "converted", "closed", "released"]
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
_PropertyCategory = Literal["houses", "apartments", "villas", "plots", "commercial"]
_PropertySubtype = PropertySubtypeLiteral


# Categorical filters are repeatable (``?loan_status=sanctioned&loan_status=disbursed``):
# values of one filter are alternatives, different filters must all match.
# Every element is validated against its enum or as a UUID, at most
# MAX_FILTER_VALUES per filter.
_MAX = MAX_FILTER_VALUES


def _lead_level(
    telecaller_profile_uuid: list[UUID] | None = Query(default=None, max_length=_MAX),
    lead_source: list[Literal["direct", "agent", "client"]] | None = Query(
        default=None, max_length=_MAX, description="Lead referral sources (repeatable)."
    ),
    call_status: list[_CallStatus] | None = Query(
        default=None, max_length=_MAX, description="Latest call outcomes (repeatable)."
    ),
    interest: list[_Interest] | None = Query(
        default=None, max_length=_MAX, description="Latest call interest levels (repeatable)."
    ),
) -> reporting.ReportFilters:
    return reporting.ReportFilters(
        telecaller_profile_uuids=filter_values(telecaller_profile_uuid),
        lead_source=filter_values(lead_source),
        call_status=filter_values(call_status),
        interest=filter_values(interest),
    )


def _amount_range(
    amount_min: Decimal | None = Query(
        default=None,
        ge=0,
        le=AMOUNT_LIMIT,
        description="Rupees: requested loan amount or quoted property price, at least.",
    ),
    amount_max: Decimal | None = Query(
        default=None, ge=0, le=AMOUNT_LIMIT, description="Rupees; see amount_min."
    ),
) -> tuple[Decimal | None, Decimal | None]:
    if amount_min is not None and amount_max is not None and amount_min > amount_max:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="amount_min must not be more than amount_max.",
        )
    return amount_min, amount_max


def leads_report_filters(
    base: reporting.ReportFilters = Depends(_lead_level),
    lead_status: list[_LeadStatus] | None = Query(
        default=None, max_length=_MAX, description="Leads in any of these statuses."
    ),
    loan_status: list[_LoanStatus] | None = Query(
        default=None,
        max_length=_MAX,
        description="Leads with a loan application in any of these statuses.",
    ),
    loan_type_id: list[UUID] | None = Query(
        default=None,
        max_length=_MAX,
        description="Leads with a loan application for any of these products.",
    ),
    bank_id: list[UUID] | None = Query(
        default=None, max_length=_MAX, description="Leads with a loan application at these banks."
    ),
    deal_status: list[_DealStatus] | None = Query(
        default=None,
        max_length=_MAX,
        description="Leads with a property deal in any of these statuses.",
    ),
    property_category: list[_PropertyCategory] | None = Query(
        default=None,
        max_length=_MAX,
        description="Leads with a deal on a property of any of these categories.",
    ),
    property_subtype: list[_PropertySubtype] | None = Query(
        default=None,
        max_length=_MAX,
        description="Leads with a deal on a property of any of these subtypes.",
    ),
    amount: tuple[Decimal | None, Decimal | None] = Depends(_amount_range),
) -> reporting.ReportFilters:
    """Loan filters must all match one application, property filters one deal."""
    return replace(
        base,
        lead_status=filter_values(lead_status),
        loan_status=filter_values(loan_status),
        loan_type_id=filter_values(loan_type_id),
        bank_id=filter_values(bank_id),
        deal_status=filter_values(deal_status),
        property_category=filter_values(property_category),
        property_subtype=filter_values(property_subtype),
        amount_min=amount[0],
        amount_max=amount[1],
    )


def loans_report_filters(
    base: reporting.ReportFilters = Depends(_lead_level),
    loan_status: list[_LoanStatus] | None = Query(default=None, max_length=_MAX),
    loan_type_id: list[UUID] | None = Query(default=None, max_length=_MAX),
    bank_id: list[UUID] | None = Query(default=None, max_length=_MAX),
    amount: tuple[Decimal | None, Decimal | None] = Depends(_amount_range),
) -> reporting.ReportFilters:
    return replace(
        base,
        loan_status=filter_values(loan_status),
        loan_type_id=filter_values(loan_type_id),
        bank_id=filter_values(bank_id),
        amount_min=amount[0],
        amount_max=amount[1],
    )


def deals_report_filters(
    base: reporting.ReportFilters = Depends(_lead_level),
    deal_status: list[_DealStatus] | None = Query(default=None, max_length=_MAX),
    property_city: str | None = Query(default=None, min_length=1, max_length=120),
    property_category: list[_PropertyCategory] | None = Query(default=None, max_length=_MAX),
    property_subtype: list[_PropertySubtype] | None = Query(default=None, max_length=_MAX),
    amount: tuple[Decimal | None, Decimal | None] = Depends(_amount_range),
) -> reporting.ReportFilters:
    return replace(
        base,
        deal_status=filter_values(deal_status),
        property_city=property_city,
        property_category=filter_values(property_category),
        property_subtype=filter_values(property_subtype),
        amount_min=amount[0],
        amount_max=amount[1],
    )


def _validate_range(date_from: date, date_to: date) -> None:
    if date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_from must not be after date_to.",
        )


def _map_sort_error(exc: reporting.InvalidSortField) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=f"Cannot sort by {exc}.",
    )


def _export_filename(
    kind: str, business_line: str | None, date_from: date, date_to: date, extension: str = "csv"
) -> str:
    line = business_line or "all"
    return branded_filename(
        f"{kind}-{line}-{date_from.isoformat()}_{date_to.isoformat()}.{extension}"
    )


def _export_response(rows: list[dict], header: list[str], truncated: bool, filename: str):
    resp = StreamingResponse(_csv_chunks(rows, header), media_type="text/csv")
    resp.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    if truncated:
        resp.headers["X-Report-Truncated"] = "true"
    return resp


def _xlsx_response(rows: list[dict], header: list[str], truncated: bool, filename: str) -> Response:
    """Build a bounded XLSX file only after the request-scoped DB work ends.

    `write_string` is intentional: a string beginning with '=' or another
    spreadsheet formula prefix stays a literal string even if a future export
    column becomes user-controlled. `_csv_cell` also gives CSV/XLSX the same
    visible value for such inputs.
    """
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True, "strings_to_formulas": False})
    worksheet = workbook.add_worksheet("Report")
    workbook.set_properties({"company": "Dhanadhara", "author": "Dhanadhara"})
    worksheet.insert_image(
        "A1",
        "logo.png",
        {
            "image_data": io.BytesIO(LOGO_PNG),
            "x_scale": 0.25,
            "y_scale": 0.25,
            "description": "Dhanadhara",
        },
    )
    worksheet.write_string(
        "A4", "Dhanadhara report", workbook.add_format({"bold": True, "font_size": 14})
    )
    if truncated:
        worksheet.write_string(
            "A5", "Export limited to 50,000 rows. Narrow the filters for remaining data."
        )
    header_format = workbook.add_format(
        {"bold": True, "font_color": "#FFFFFF", "bg_color": "#172878"}
    )
    header_row = 6
    for col, value in enumerate(header):
        worksheet.write_string(header_row, col, value, header_format)
        worksheet.set_column(col, col, max(18, min(32, len(value) + 2)))
    for row_index, row in enumerate(rows, start=header_row + 1):
        for col, key in enumerate(header):
            value = row.get(key, "")
            if isinstance(value, bool):
                worksheet.write_boolean(row_index, col, value)
            elif isinstance(value, (int, float)):
                worksheet.write_number(row_index, col, value)
            else:
                worksheet.write_string(row_index, col, _csv_cell(value))
    worksheet.freeze_panes(header_row + 1, 0)
    worksheet.autofilter(header_row, 0, header_row + len(rows), len(header) - 1)
    worksheet.repeat_rows(0, header_row)
    worksheet.set_landscape()
    worksheet.fit_to_pages(1, 0)
    workbook.close()

    response = Response(
        content=output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    if truncated:
        response.headers["X-Report-Truncated"] = "true"
    return response


# ---------------------------------------------------------------------------
# Leads
# ---------------------------------------------------------------------------


@router.get("/leads", response_model=LeadsReportResponse)
async def get_leads_report(
    date_from: date,
    date_to: date,
    bucket: Literal["week", "month"] = "week",
    business_line: Literal["loans", "real_estate"] | None = None,
    agent_profile_uuid: list[UUID] | None = Query(default=None),
    report_filters: reporting.ReportFilters = Depends(leads_report_filters),
    sort_by: str | None = None,
    sort_dir: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> LeadsReportResponse:
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.view", business_line)
    _validate_range(date_from, date_to)
    try:
        rows, total, summary = await reporting.get_leads_report(
            db,
            date_from=date_from,
            date_to=date_to,
            bucket=bucket,
            business_line=business_line,
            agent_profile_uuids=agent_profile_uuid,
            report_filters=report_filters,
            sort_by=sort_by,
            sort_dir=sort_dir,
            limit=limit,
            offset=offset,
        )
    except reporting.InvalidSortField as exc:
        raise _map_sort_error(exc) from None
    return LeadsReportResponse(
        rows=[LeadsReportRow(**r) for r in rows], total=total, summary=ReportSummary(**summary)
    )


@router.get("/leads/export")
async def export_leads_report(
    date_from: date,
    date_to: date,
    bucket: Literal["week", "month"] = "week",
    business_line: Literal["loans", "real_estate"] | None = None,
    agent_profile_uuid: list[UUID] | None = Query(default=None),
    report_filters: reporting.ReportFilters = Depends(leads_report_filters),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.export", business_line)
    _validate_range(date_from, date_to)
    rows, header, truncated = await reporting.export_report_rows(
        db,
        "leads",
        reporting.ExportParams(
            date_from=date_from,
            date_to=date_to,
            bucket=bucket,
            business_line=business_line,
            agent_profile_uuids=agent_profile_uuid,
            report_filters=report_filters,
        ),
    )
    return _export_response(
        rows, header, truncated, _export_filename("leads", business_line, date_from, date_to)
    )


@router.get("/leads/export.xlsx")
async def export_leads_report_xlsx(
    date_from: date,
    date_to: date,
    bucket: Literal["week", "month"] = "week",
    business_line: Literal["loans", "real_estate"] | None = None,
    agent_profile_uuid: list[UUID] | None = Query(default=None),
    report_filters: reporting.ReportFilters = Depends(leads_report_filters),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.export", business_line)
    _validate_range(date_from, date_to)
    rows, header, truncated = await reporting.export_report_rows(
        db,
        "leads",
        reporting.ExportParams(
            date_from=date_from,
            date_to=date_to,
            bucket=bucket,
            business_line=business_line,
            agent_profile_uuids=agent_profile_uuid,
            report_filters=report_filters,
        ),
    )
    return _xlsx_response(
        rows,
        header,
        truncated,
        _export_filename("leads", business_line, date_from, date_to, "xlsx"),
    )


# ---------------------------------------------------------------------------
# Loans
# ---------------------------------------------------------------------------


@router.get("/loans", response_model=LoansReportResponse)
async def get_loans_report(
    date_from: date,
    date_to: date,
    bucket: Literal["week", "month"] = "week",
    business_line: Literal["loans", "real_estate"] | None = None,
    agent_profile_uuid: list[UUID] | None = Query(default=None),
    report_filters: reporting.ReportFilters = Depends(loans_report_filters),
    sort_by: str | None = None,
    sort_dir: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> LoansReportResponse:
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.view", business_line)
    _validate_range(date_from, date_to)
    try:
        rows, total, summary = await reporting.get_loans_report(
            db,
            date_from=date_from,
            date_to=date_to,
            bucket=bucket,
            business_line=business_line,
            agent_profile_uuids=agent_profile_uuid,
            report_filters=report_filters,
            sort_by=sort_by,
            sort_dir=sort_dir,
            limit=limit,
            offset=offset,
        )
    except reporting.InvalidSortField as exc:
        raise _map_sort_error(exc) from None
    return LoansReportResponse(
        rows=[LoansReportRow(**r) for r in rows], total=total, summary=ReportSummary(**summary)
    )


@router.get("/loans/export")
async def export_loans_report(
    date_from: date,
    date_to: date,
    bucket: Literal["week", "month"] = "week",
    business_line: Literal["loans", "real_estate"] | None = None,
    agent_profile_uuid: list[UUID] | None = Query(default=None),
    report_filters: reporting.ReportFilters = Depends(loans_report_filters),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.export", business_line)
    _validate_range(date_from, date_to)
    rows, header, truncated = await reporting.export_report_rows(
        db,
        "loans",
        reporting.ExportParams(
            date_from=date_from,
            date_to=date_to,
            bucket=bucket,
            business_line=business_line,
            agent_profile_uuids=agent_profile_uuid,
            report_filters=report_filters,
        ),
    )
    return _export_response(
        rows, header, truncated, _export_filename("loans", business_line, date_from, date_to)
    )


@router.get("/loans/export.xlsx")
async def export_loans_report_xlsx(
    date_from: date,
    date_to: date,
    bucket: Literal["week", "month"] = "week",
    business_line: Literal["loans", "real_estate"] | None = None,
    agent_profile_uuid: list[UUID] | None = Query(default=None),
    report_filters: reporting.ReportFilters = Depends(loans_report_filters),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.export", business_line)
    _validate_range(date_from, date_to)
    rows, header, truncated = await reporting.export_report_rows(
        db,
        "loans",
        reporting.ExportParams(
            date_from=date_from,
            date_to=date_to,
            bucket=bucket,
            business_line=business_line,
            agent_profile_uuids=agent_profile_uuid,
            report_filters=report_filters,
        ),
    )
    return _xlsx_response(
        rows,
        header,
        truncated,
        _export_filename("loans", business_line, date_from, date_to, "xlsx"),
    )


# ---------------------------------------------------------------------------
# Deals
# ---------------------------------------------------------------------------


@router.get("/deals", response_model=DealsReportResponse)
async def get_deals_report(
    date_from: date,
    date_to: date,
    bucket: Literal["week", "month"] = "week",
    business_line: Literal["loans", "real_estate"] | None = None,
    agent_profile_uuid: list[UUID] | None = Query(default=None),
    report_filters: reporting.ReportFilters = Depends(deals_report_filters),
    sort_by: str | None = None,
    sort_dir: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> DealsReportResponse:
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.view", business_line)
    _validate_range(date_from, date_to)
    try:
        rows, total, summary = await reporting.get_deals_report(
            db,
            date_from=date_from,
            date_to=date_to,
            bucket=bucket,
            business_line=business_line,
            agent_profile_uuids=agent_profile_uuid,
            report_filters=report_filters,
            sort_by=sort_by,
            sort_dir=sort_dir,
            limit=limit,
            offset=offset,
        )
    except reporting.InvalidSortField as exc:
        raise _map_sort_error(exc) from None
    return DealsReportResponse(
        rows=[DealsReportRow(**r) for r in rows], total=total, summary=ReportSummary(**summary)
    )


@router.get("/deals/export")
async def export_deals_report(
    date_from: date,
    date_to: date,
    bucket: Literal["week", "month"] = "week",
    business_line: Literal["loans", "real_estate"] | None = None,
    agent_profile_uuid: list[UUID] | None = Query(default=None),
    report_filters: reporting.ReportFilters = Depends(deals_report_filters),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.export", business_line)
    _validate_range(date_from, date_to)
    rows, header, truncated = await reporting.export_report_rows(
        db,
        "deals",
        reporting.ExportParams(
            date_from=date_from,
            date_to=date_to,
            bucket=bucket,
            business_line=business_line,
            agent_profile_uuids=agent_profile_uuid,
            report_filters=report_filters,
        ),
    )
    return _export_response(
        rows, header, truncated, _export_filename("deals", business_line, date_from, date_to)
    )


@router.get("/deals/export.xlsx")
async def export_deals_report_xlsx(
    date_from: date,
    date_to: date,
    bucket: Literal["week", "month"] = "week",
    business_line: Literal["loans", "real_estate"] | None = None,
    agent_profile_uuid: list[UUID] | None = Query(default=None),
    report_filters: reporting.ReportFilters = Depends(deals_report_filters),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.export", business_line)
    _validate_range(date_from, date_to)
    rows, header, truncated = await reporting.export_report_rows(
        db,
        "deals",
        reporting.ExportParams(
            date_from=date_from,
            date_to=date_to,
            bucket=bucket,
            business_line=business_line,
            agent_profile_uuids=agent_profile_uuid,
            report_filters=report_filters,
        ),
    )
    return _xlsx_response(
        rows,
        header,
        truncated,
        _export_filename("deals", business_line, date_from, date_to, "xlsx"),
    )


# ---------------------------------------------------------------------------
# Filter options
# ---------------------------------------------------------------------------


@router.get("/telecallers", response_model=list[ReportTelecallerOption])
async def list_report_telecallers(
    business_line: Literal["loans", "real_estate"] | None = None,
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[ReportTelecallerOption]:
    """Telecallers for the Analytics "Telecaller" filter (platform Admin only)."""
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.view", business_line)
    rows = await reporting.list_telecaller_options(db, business_line)
    return [ReportTelecallerOption(**row) for row in rows]


# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------


@router.get("/agents", response_model=AgentsReportResponse)
async def get_agents_report(
    date_from: date,
    date_to: date,
    business_line: Literal["loans", "real_estate"] | None = None,
    agent_profile_uuid: list[UUID] | None = Query(default=None),
    sort_by: str | None = None,
    sort_dir: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> AgentsReportResponse:
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.view", business_line)
    _validate_range(date_from, date_to)
    try:
        rows, total, summary, team_summaries = await reporting.get_agents_report(
            db,
            date_from=date_from,
            date_to=date_to,
            business_line=business_line,
            agent_profile_uuids=agent_profile_uuid,
            sort_by=sort_by,
            sort_dir=sort_dir,
            limit=limit,
            offset=offset,
        )
    except reporting.InvalidSortField as exc:
        raise _map_sort_error(exc) from None
    return AgentsReportResponse(
        rows=[AgentsReportRow(**r) for r in rows],
        total=total,
        summary=AgentsSummary(**summary),
        team_summaries=[TeamPerformanceSummary(**r) for r in team_summaries],
    )


@router.get("/agents/export")
async def export_agents_report(
    date_from: date,
    date_to: date,
    business_line: Literal["loans", "real_estate"] | None = None,
    agent_profile_uuid: list[UUID] | None = Query(default=None),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.export", business_line)
    _validate_range(date_from, date_to)
    rows, header, truncated = await reporting.export_report_rows(
        db,
        "agents",
        reporting.ExportParams(
            date_from=date_from,
            date_to=date_to,
            bucket="week",  # unused by the agents export; kept for a uniform ExportParams shape
            business_line=business_line,
            agent_profile_uuids=agent_profile_uuid,
        ),
    )
    return _export_response(
        rows, header, truncated, _export_filename("agents", business_line, date_from, date_to)
    )


@router.get("/agents/export.xlsx")
async def export_agents_report_xlsx(
    date_from: date,
    date_to: date,
    business_line: Literal["loans", "real_estate"] | None = None,
    agent_profile_uuid: list[UUID] | None = Query(default=None),
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await require_platform_admin(current_user)
    business_line = limit_line(current_user, "reports.export", business_line)
    _validate_range(date_from, date_to)
    rows, header, truncated = await reporting.export_report_rows(
        db,
        "agents",
        reporting.ExportParams(
            date_from=date_from,
            date_to=date_to,
            bucket="week",  # unused by the agents export; retained for uniform params
            business_line=business_line,
            agent_profile_uuids=agent_profile_uuid,
        ),
    )
    return _xlsx_response(
        rows,
        header,
        truncated,
        _export_filename("agents", business_line, date_from, date_to, "xlsx"),
    )


# ---------------------------------------------------------------------------
# Clients (bulk client-roster PII export)
# ---------------------------------------------------------------------------


@router.get("/clients/export")
async def export_clients(
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Admin-only CSV of every client account across BOTH business lines.

    Unlike the aggregate exports above (counts per bucket, unaudited reads),
    this streams row-level client contact data, so it is gated by
    `require_platform_admin` (never role-only `require_admin`: a line-scoped
    admin must get a real 403, not a silently line-filtered dump) and records
    an audit entry. See `services/reporting.py::export_client_rows` for the
    column contract -- id / name / phone / created_at / updated_at, with
    password_hash deliberately never selected or emitted.

    No date filter: the roster is a point-in-time snapshot of all clients, not
    a windowed report. All DB work (fetch, audit flush, commit) completes
    before the StreamingResponse is built, keeping the fetch-then-format
    invariant this module's docstring describes.
    """
    await require_platform_admin(current_user)
    rows, header, truncated = await reporting.export_client_rows(
        db, actor_uuid=current_user.id, actor_role=current_user.role
    )
    await db.commit()  # persist the audit row recorded by export_client_rows
    return _export_response(
        rows, header, truncated, branded_filename(f"clients-{date.today().isoformat()}.csv")
    )
