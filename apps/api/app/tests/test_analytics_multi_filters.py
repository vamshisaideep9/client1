"""Repeatable analytics filters (client feedback round 4, slice 2).

"Personal loan, Disbursed": every categorical analytics filter takes several
values as repeated query parameters (``?loan_status=a&loan_status=b``). Values
of one filter are alternatives, different filters must all match, each value
is validated as before, and at most 50 are accepted per filter.

These tests need no database: they exercise the request parsing through the
real dependency functions on a bare app, the published OpenAPI contract, and
the pure matching and SQL-building helpers. The database-backed counts live in
test_reporting_service.py, test_reporting_api.py, test_staff_analytics_api.py
and test_lead_signal_facets.py.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.dialects import postgresql

from app.api.v1 import manager as manager_routes
from app.api.v1 import reporting as reporting_routes
from app.services import reporting
from app.services.lead_signals import EMPTY_SIGNALS, DealItem, LoanItem
from app.services.staff_analytics import (
    MAX_FILTER_VALUES,
    StaffAnalyticsFilters,
    _deal_matches,
    _loan_matches,
    _signal_matches,
    filter_values,
    requested_filters,
)
from app.services.team_manager import TeamAnalyticsQuery

_probe = FastAPI()


@_probe.get("/leads")
async def _leads(
    filters: reporting.ReportFilters = Depends(reporting_routes.leads_report_filters),
) -> dict:
    return {k: [str(v) for v in val] for k, val in vars(filters).items() if isinstance(val, tuple)}


@_probe.get("/loans")
async def _loans(
    filters: reporting.ReportFilters = Depends(reporting_routes.loans_report_filters),
) -> dict:
    return {k: [str(v) for v in val] for k, val in vars(filters).items() if isinstance(val, tuple)}


@_probe.get("/deals")
async def _deals(
    filters: reporting.ReportFilters = Depends(reporting_routes.deals_report_filters),
) -> dict:
    return {k: [str(v) for v in val] for k, val in vars(filters).items() if isinstance(val, tuple)}


@_probe.get("/team")
async def _team(query: TeamAnalyticsQuery = Depends(manager_routes._analytics_query)) -> dict:
    return {k: [str(v) for v in val] for k, val in vars(query).items() if isinstance(val, tuple)}


async def _get(url: str):
    async with AsyncClient(transport=ASGITransport(app=_probe), base_url="http://probe") as ac:
        return await ac.get(url)


# --- Request parsing ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_report_filters_take_repeated_values_in_order_without_duplicates() -> None:
    a, b = uuid.uuid4(), uuid.uuid4()
    res = await _get(
        "/leads?loan_status=sanctioned&loan_status=disbursed&loan_status=sanctioned"
        f"&loan_type_id={a}&loan_type_id={b}&lead_source=agent&lead_source=client"
        "&call_status=busy&interest=hot&interest=warm&property_category=villas"
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["loan_status"] == ["sanctioned", "disbursed"]
    assert body["loan_type_id"] == [str(a), str(b)]
    assert body["lead_source"] == ["agent", "client"]
    assert body["call_status"] == ["busy"]
    assert body["interest"] == ["hot", "warm"]
    assert body["property_category"] == ["villas"]
    assert body["bank_id"] == [] and body["deal_status"] == []


@pytest.mark.asyncio
async def test_a_single_value_still_works_for_old_links() -> None:
    res = await _get("/deals?deal_status=booked&property_subtype=villa&property_city=Pune")
    assert res.status_code == 200, res.text
    assert res.json()["deal_status"] == ["booked"]
    assert res.json()["property_subtype"] == ["villa"]


@pytest.mark.parametrize(
    "url",
    [
        "/leads?lead_status=new&lead_status=nope",
        "/leads?lead_source=agent&lead_source=partner",
        "/loans?loan_status=sanctioned&loan_status=maybe",
        f"/loans?bank_id={uuid.uuid4()}&bank_id=not-a-uuid",
        "/deals?property_category=villas&property_category=castles",
        "/team?task_type=property_visit&task_type=gardening",
        f"/team?loan_type_id={uuid.uuid4()}&loan_type_id=1",
    ],
)
@pytest.mark.asyncio
async def test_every_repeated_value_is_validated(url: str) -> None:
    res = await _get(url)
    assert res.status_code == 422, res.text


@pytest.mark.parametrize(
    "path,name,value",
    [
        ("/leads", "lead_status", "new"),
        ("/loans", "loan_status", "new"),
        ("/loans", "loan_type_id", None),
        ("/deals", "deal_status", "new"),
        ("/team", "call_status", "busy"),
        ("/team", "bank_id", None),
    ],
)
@pytest.mark.asyncio
async def test_at_most_fifty_values_per_filter(path: str, name: str, value: str | None) -> None:
    def query(count: int) -> str:
        return "&".join(f"{name}={value or uuid.uuid4()}" for _ in range(count))

    assert (await _get(f"{path}?{query(MAX_FILTER_VALUES)}")).status_code == 200
    assert (await _get(f"{path}?{query(MAX_FILTER_VALUES + 1)}")).status_code == 422


def test_filter_values_keeps_request_order_and_drops_repeats() -> None:
    assert filter_values(["b", "a", "b"]) == ("b", "a")
    assert filter_values(None) == ()
    assert filter_values([]) == ()


# --- Published contract ------------------------------------------------------------


_REPEATABLE = {
    "/api/v1/admin/reports/leads": {
        "lead_status",
        "loan_status",
        "loan_type_id",
        "bank_id",
        "deal_status",
        "property_category",
        "property_subtype",
        "lead_source",
        "call_status",
        "interest",
        "telecaller_profile_uuid",
    },
    "/api/v1/admin/reports/loans/export": {"loan_status", "loan_type_id", "bank_id"},
    "/api/v1/admin/reports/deals/export.xlsx": {
        "deal_status",
        "property_category",
        "property_subtype",
    },
    "/api/v1/me/analytics": {
        "call_status",
        "interest",
        "loan_status",
        "lead_source",
        "lead_status",
        "task_type",
        "loan_type_id",
        "bank_id",
        "deal_status",
        "property_category",
        "property_subtype",
        "commission_status",
    },
    "/api/v1/manager/teams/{team_id}/overview": {
        "call_status",
        "interest",
        "loan_status",
        "lead_source",
        "task_type",
        "loan_type_id",
        "bank_id",
        "deal_status",
        "property_category",
        "property_subtype",
    },
}


def _array_schema(schema: dict) -> dict | None:
    for option in [schema, *schema.get("anyOf", [])]:
        if option.get("type") == "array":
            return option
    return None


def test_openapi_publishes_the_filters_as_bounded_arrays() -> None:
    from app.main import app

    paths = app.openapi()["paths"]
    for path, names in _REPEATABLE.items():
        params = {p["name"]: p for p in paths[path]["get"]["parameters"]}
        for name in names:
            array = _array_schema(params[name]["schema"])
            assert array is not None, f"{path} {name} is not an array"
            assert array.get("maxItems") == MAX_FILTER_VALUES, f"{path} {name}"
    # Single-value filters stay single: the department, a city, the Sub Admin
    # content filters.
    me = {p["name"]: p for p in paths["/api/v1/me/analytics"]["get"]["parameters"]}
    for name in ("content_type", "content_status", "placement", "banner_type", "discount_type"):
        assert _array_schema(me[name]["schema"]) is None, name
    leads = {p["name"]: p for p in paths["/api/v1/admin/reports/leads"]["get"]["parameters"]}
    assert _array_schema(leads["business_line"]["schema"]) is None


# --- Matching rules ----------------------------------------------------------------


def _loan(status: str, loan_type: uuid.UUID, bank: uuid.UUID | None = None) -> LoanItem:
    return LoanItem(
        id=uuid.uuid4(),
        loan_type_id=loan_type,
        loan_type_label=None,
        bank_id=bank,
        bank_name=None,
        status=status,
        amount=Decimal(100_000),
    )


def test_staff_loan_filters_union_per_field_and_intersect_across() -> None:
    personal, home, gold = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    filters = StaffAnalyticsFilters(
        loan_type_id=(personal, home), loan_status=("sanctioned", "disbursed")
    )
    assert _loan_matches(_loan("disbursed", personal), filters, amount=False)
    assert _loan_matches(_loan("sanctioned", home), filters, amount=False)
    assert not _loan_matches(_loan("new", personal), filters, amount=False)
    assert not _loan_matches(_loan("disbursed", gold), filters, amount=False)
    # No values: no filter.
    assert _loan_matches(_loan("new", gold), StaffAnalyticsFilters(), amount=False)


def test_staff_deal_and_source_filters_accept_several_values() -> None:
    deal = DealItem(
        id=uuid.uuid4(), status="booked", category="villas", subtype="villa", amount=None
    )
    assert _deal_matches(deal, StaffAnalyticsFilters(deal_status=("new", "booked")), amount=False)
    assert not _deal_matches(
        deal,
        StaffAnalyticsFilters(deal_status=("new", "booked"), property_category=("plots",)),
        amount=False,
    )
    # A lead with no referrer is a direct lead.
    direct = StaffAnalyticsFilters(lead_source=("direct", "client"))
    assert _signal_matches(EMPTY_SIGNALS, direct, lead_amount=False)
    agent_only = StaffAnalyticsFilters(lead_source=("agent",))
    assert not _signal_matches(EMPTY_SIGNALS, agent_only, lead_amount=False)


def test_empty_tuples_are_not_requested_filters() -> None:
    assert requested_filters(StaffAnalyticsFilters()) == set()
    assert requested_filters(
        StaffAnalyticsFilters(loan_status=("new",), amount_min=Decimal(0))
    ) == {"loan_status", "amount_min"}


def _sql(predicates: list) -> str:
    from sqlalchemy import and_

    return str(and_(*predicates).compile(dialect=postgresql.dialect()))


def test_report_predicates_use_in_and_or() -> None:
    loan = reporting._loan_level(
        reporting.ReportFilters(
            loan_status=("sanctioned", "disbursed"), loan_type_id=(uuid.uuid4(), uuid.uuid4())
        )
    )
    assert len(loan) == 2
    assert _sql(loan).count(" IN ") == 2

    sources = reporting._lead_level_filters(
        reporting.ReportFilters(lead_source=("agent", "client"))
    )
    assert len(sources) == 1
    assert " OR " in _sql(sources)

    deal, needs_property = reporting._deal_level(
        reporting.ReportFilters(property_category=("villas", "plots"))
    )
    assert needs_property and " IN " in _sql(deal)
    assert reporting._lead_level_filters(reporting.ReportFilters()) == []
