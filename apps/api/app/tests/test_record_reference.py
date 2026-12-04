"""Loan, deal and enquiry reference numbers (LN-, RE-, CC-/IN-): formatting,
assignment, immutability, exposure, search and scope.

The pure tests run anywhere. The database-backed tests need running Postgres
and Redis; run them in the API container, never trust a host-side skip.
Audit-writing paths use real seeded accounts (``audit_log.actor_uuid``
references ``auth_users``).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

import app.db.session as db_session
from app.core.record_reference import (
    EnquiryRefSearch,
    application_number_filter,
    deal_number_filter,
    enquiry_ref_filter,
    format_application_ref,
    format_deal_ref,
    format_deal_type_ref,
    format_enquiry_ref,
    format_optional_enquiry_ref,
    parse_application_ref,
    parse_deal_ref,
    parse_enquiry_ref,
)
from app.models.loan import FinancialServiceEnquiry, LoanApplication
from app.models.property_deal import PropertyDeal
from app.schemas.agent import AgentHistoryApplication
from app.schemas.loans import FinancialServiceEnquiryRead, LoanApplicationRead
from app.schemas.property_deals import PropertyDealRead

_REVISION = "d9f1b3c5e7a2"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Formatting and tolerant parsing (pure)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("formatted", "expected"),
    [
        (format_application_ref(1), "LN-00000001"),
        (format_application_ref(123), "LN-00000123"),
        (format_application_ref(123_456_789), "LN-123456789"),
        (format_deal_ref(42), "RE-00000042"),
        (format_enquiry_ref("credit_card", 7), "CC-00000007"),
        (format_enquiry_ref("insurance", 7), "IN-00000007"),
        (format_deal_type_ref("loan_application", 5), "LN-00000005"),
        (format_deal_type_ref("property_deal", 5), "RE-00000005"),
    ],
)
def test_formats_pad_to_eight_digits_with_the_record_prefix(formatted: str, expected: str) -> None:
    assert formatted == expected


def test_optional_formatters_return_none_without_a_number_or_known_category() -> None:
    assert format_deal_type_ref("loan_application", None) is None
    assert format_optional_enquiry_ref("credit_card", None) is None
    assert format_optional_enquiry_ref("home_loan", 3) is None
    assert format_optional_enquiry_ref(None, 3) is None


@pytest.mark.parametrize(
    "value", ["LN-00000123", "ln-123", "Ln-0123", "LN 123", "LN123", "123", " 00000123 "]
)
def test_application_ref_accepts_tolerant_forms(value: str) -> None:
    assert parse_application_ref(value) == 123


@pytest.mark.parametrize(
    "value",
    ["", "  ", "LN-", "LN-0", "0", "-5", "LN--12", "LD-123", "RE-123", "LN-12a", "1" * 19],
)
def test_application_ref_rejects_non_references(value: str) -> None:
    assert parse_application_ref(value) is None


def test_deal_ref_accepts_its_prefix_only() -> None:
    assert parse_deal_ref("re-00000009") == 9
    assert parse_deal_ref("RE 9") == 9
    assert parse_deal_ref("9") == 9
    assert parse_deal_ref("LN-9") is None
    assert parse_deal_ref("LD-9") is None


def test_enquiry_ref_names_the_category_when_prefixed() -> None:
    assert parse_enquiry_ref("CC-00000012") == EnquiryRefSearch(12, "credit_card")
    assert parse_enquiry_ref("in 12") == EnquiryRefSearch(12, "insurance")
    assert parse_enquiry_ref("12") == EnquiryRefSearch(12, None)
    assert parse_enquiry_ref("LN-12") is None
    assert parse_enquiry_ref("CC-0") is None


def test_query_filters_parse_blank_and_reject_other_prefixes() -> None:
    assert application_number_filter("ln-7") == 7
    assert application_number_filter(None) is None
    assert application_number_filter("  ") is None
    assert deal_number_filter("RE-00000007") == 7
    assert enquiry_ref_filter("IN-7") == EnquiryRefSearch(7, "insurance")
    for dependency, value in (
        (application_number_filter, "LD-7"),
        (deal_number_filter, "LN-7"),
        (enquiry_ref_filter, "RE-7"),
    ):
        with pytest.raises(HTTPException) as raised:
            dependency(value)
        assert raised.value.status_code == 422


def test_models_format_their_references() -> None:
    assert LoanApplication(application_number=3).application_ref == "LN-00000003"
    assert PropertyDeal(deal_number=4).deal_ref == "RE-00000004"
    enquiry = FinancialServiceEnquiry(enquiry_number=5, product_category="insurance")
    assert enquiry.enquiry_ref == "IN-00000005"


def test_client_schemas_require_the_reference() -> None:
    # The client's own records always carry their reference.
    assert LoanApplicationRead.model_fields["application_ref"].is_required()
    assert FinancialServiceEnquiryRead.model_fields["enquiry_ref"].is_required()
    assert PropertyDealRead.model_fields["deal_ref"].is_required()
    assert not AgentHistoryApplication.model_fields["application_ref"].is_required()


# ---------------------------------------------------------------------------
# Migration backfill: creation order, id tiebreak, continuation
# ---------------------------------------------------------------------------


def _migration():  # noqa: ANN202 — the revision module
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parents[2] / "alembic"))
    return ScriptDirectory.from_config(config).get_revision(_REVISION).module


async def test_backfill_numbers_rows_in_creation_order_and_continues() -> None:
    migration = _migration()
    loans = next(r for r in migration._REFERENCES if r.table == "loan_applications")
    base = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        ("00000000-0000-0000-0000-000000000005", base + timedelta(days=4)),
        ("00000000-0000-0000-0000-000000000001", base),
        ("00000000-0000-0000-0000-000000000004", base + timedelta(days=2)),
        ("00000000-0000-0000-0000-000000000003", base + timedelta(days=2)),
        ("00000000-0000-0000-0000-000000000002", base + timedelta(days=1)),
    ]

    async with db_session.AsyncSessionLocal() as db:
        connection = await db.connection()

        def run(sync_connection) -> list[tuple[str, int]]:  # noqa: ANN001
            # The unqualified table name in the migration resolves to this
            # temporary shadow table, never the real one.
            sync_connection.execute(
                text(
                    "CREATE TEMP TABLE loan_applications (id uuid PRIMARY KEY, "
                    "opened_at timestamptz NOT NULL, application_number bigint) ON COMMIT DROP"
                )
            )
            for row_id, opened in rows:
                sync_connection.execute(
                    text("INSERT INTO loan_applications (id, opened_at) VALUES (:id, :at)"),
                    {"id": row_id, "at": opened},
                )
            migration._number_existing_rows(sync_connection, loans)
            # A later arrival is numbered after the existing rows on a re-run.
            sync_connection.execute(
                text("INSERT INTO loan_applications (id, opened_at) VALUES (:id, :at)"),
                {"id": "00000000-0000-0000-0000-000000000000", "at": base},
            )
            migration._number_existing_rows(sync_connection, loans)
            numbered = sync_connection.execute(
                text(
                    "SELECT id::text, application_number FROM loan_applications "
                    "ORDER BY application_number"
                )
            ).all()
            return [(row[0], row[1]) for row in numbered]

        numbered = await connection.run_sync(run)
        await db.rollback()

    assert numbered == [
        ("00000000-0000-0000-0000-000000000001", 1),
        ("00000000-0000-0000-0000-000000000002", 2),
        ("00000000-0000-0000-0000-000000000003", 3),
        ("00000000-0000-0000-0000-000000000004", 4),
        ("00000000-0000-0000-0000-000000000005", 5),
        ("00000000-0000-0000-0000-000000000000", 6),
    ]


async def test_api_user_may_use_but_not_reset_the_sequences() -> None:
    async with db_session.AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                text(
                    "SELECT s, has_sequence_privilege('api_user', s, 'USAGE'), "
                    "has_sequence_privilege('api_user', s, 'UPDATE') FROM unnest(ARRAY["
                    "'loan_applications_application_number_seq', "
                    "'property_deals_deal_number_seq', "
                    "'financial_service_enquiries_enquiry_number_seq']) AS s"
                )
            )
        ).all()
        column_update = await db.scalar(
            text(
                "SELECT bool_or(has_column_privilege('api_user', t, c, 'UPDATE')) FROM (VALUES "
                "('loan_applications', 'application_number'), "
                "('property_deals', 'deal_number'), "
                "('financial_service_enquiries', 'enquiry_number')) AS v(t, c)"
            )
        )
    assert [(row[1], row[2]) for row in rows] == [(True, False)] * 3
    assert column_update is False


# ---------------------------------------------------------------------------
# Assignment and immutability
# ---------------------------------------------------------------------------


async def _application_number(application_id: str) -> int:
    async with db_session.AsyncSessionLocal() as db:
        number = await db.scalar(
            select(LoanApplication.application_number).where(
                LoanApplication.id == uuid.UUID(application_id)
            )
        )
    assert number is not None
    return number


async def _deal_number(deal_id: str) -> int:
    async with db_session.AsyncSessionLocal() as db:
        number = await db.scalar(
            select(PropertyDeal.deal_number).where(PropertyDeal.id == uuid.UUID(deal_id))
        )
    assert number is not None
    return number


async def _seed_loan(business_line: str = "loans", agent_profile: str | None = None) -> str:
    from app.tests.test_commission_api import _seed_lead, _seed_loan_application

    lead_id = await _seed_lead(business_line=business_line, origin_agent_profile_uuid=agent_profile)
    return await _seed_loan_application(lead_id=lead_id, business_line=business_line)


async def _seed_deal() -> str:
    from app.tests.test_commission_api import _seed_lead, _seed_property_deal

    lead_id = await _seed_lead(business_line="real_estate", origin_agent_profile_uuid=None)
    return await _seed_property_deal(lead_id=lead_id)


async def test_new_records_get_increasing_numbers() -> None:
    first_loan, second_loan = await _seed_loan(), await _seed_loan()
    assert 0 < await _application_number(first_loan) < await _application_number(second_loan)
    first_deal, second_deal = await _seed_deal(), await _seed_deal()
    assert 0 < await _deal_number(first_deal) < await _deal_number(second_deal)


async def test_numbers_are_immutable_even_for_the_owner_role() -> None:
    loan_id = await _seed_loan()
    deal_id = await _seed_deal()
    async with db_session.AsyncSessionLocal() as db:
        with pytest.raises(DBAPIError, match="application_number is immutable"):
            await db.execute(
                update(LoanApplication)
                .where(LoanApplication.id == uuid.UUID(loan_id))
                .values(application_number=1)
            )
        await db.rollback()
        with pytest.raises(DBAPIError, match="deal_number is immutable"):
            await db.execute(
                update(PropertyDeal)
                .where(PropertyDeal.id == uuid.UUID(deal_id))
                .values(deal_number=1)
            )
        await db.rollback()
        # Other columns still update normally.
        await db.execute(
            update(LoanApplication)
            .where(LoanApplication.id == uuid.UUID(loan_id))
            .values(status_reason="still editable")
        )
        await db.rollback()


# ---------------------------------------------------------------------------
# Client: own references, exact search, and no other client's record
# ---------------------------------------------------------------------------


async def _credit_card_product(client: AsyncClient, token: str) -> dict:
    response = await client.get("/api/v1/loans/loan-types", headers=_headers(token))
    assert response.status_code == 200, response.text
    return next(item for item in response.json()["loan_types"] if item["name"] == "credit-cards")


async def _create_client_records(client: AsyncClient) -> tuple[str, dict, dict]:
    from app.tests.test_financial_product_forms_api import _credit_card_answers
    from conftest import full_registration, loan_application_payload

    token, _ = await full_registration(client, lines=["loans"])
    created = await client.post(
        "/api/v1/loans/applications",
        headers=_headers(token),
        json=await loan_application_payload(client, token),
    )
    assert created.status_code == 201, created.text
    card = await _credit_card_product(client, token)
    enquiry = await client.post(
        "/api/v1/loans/enquiries",
        headers=_headers(token),
        json={
            "product_id": card["id"],
            "form_version": card["form_version"],
            "answers": _credit_card_answers(),
        },
    )
    assert enquiry.status_code == 201, enquiry.text
    return token, created.json(), enquiry.json()


async def test_client_sees_and_searches_their_own_references(client: AsyncClient) -> None:
    token, application, enquiry = await _create_client_records(client)
    number = await _application_number(application["id"])
    assert application["application_ref"] == format_application_ref(number)
    assert enquiry["enquiry_ref"].startswith("CC-")

    listed = await client.get("/api/v1/loans/applications", headers=_headers(token))
    assert [row["application_ref"] for row in listed.json()["applications"]] == [
        application["application_ref"]
    ]
    detail = await client.get(
        f"/api/v1/loans/applications/{application['id']}", headers=_headers(token)
    )
    assert detail.json()["application_ref"] == application["application_ref"]

    for term in (application["application_ref"], f"ln-{number}", str(number)):
        found = await client.get(
            "/api/v1/loans/applications", params={"application_ref": term}, headers=_headers(token)
        )
        assert found.status_code == 200, found.text
        assert [row["id"] for row in found.json()["applications"]] == [application["id"]], term

    rejected = await client.get(
        "/api/v1/loans/applications", params={"application_ref": "LD-1"}, headers=_headers(token)
    )
    assert rejected.status_code == 422
    assert rejected.json()["detail"] == "Enter a loan application reference such as LN-00000123."

    enquiry_digits = enquiry["enquiry_ref"].removeprefix("CC-")
    found = await client.get(
        "/api/v1/loans/enquiries",
        params={"enquiry_ref": f"cc-{enquiry_digits}"},
        headers=_headers(token),
    )
    assert [row["id"] for row in found.json()["enquiries"]] == [enquiry["id"]]
    # Same number, other category: not this record.
    wrong_prefix = await client.get(
        "/api/v1/loans/enquiries",
        params={"enquiry_ref": f"IN-{enquiry_digits}"},
        headers=_headers(token),
    )
    assert wrong_prefix.json()["enquiries"] == []


async def test_client_reference_search_never_finds_another_clients_record(
    client: AsyncClient,
) -> None:
    from conftest import full_registration

    _, application, enquiry = await _create_client_records(client)
    other_token, _ = await full_registration(client, lines=["loans"])

    loans = await client.get(
        "/api/v1/loans/applications",
        params={"application_ref": application["application_ref"]},
        headers=_headers(other_token),
    )
    assert loans.status_code == 200 and loans.json() == {"applications": []}
    enquiries = await client.get(
        "/api/v1/loans/enquiries",
        params={"enquiry_ref": enquiry["enquiry_ref"]},
        headers=_headers(other_token),
    )
    assert enquiries.status_code == 200 and enquiries.json() == {"enquiries": []}
    detail = await client.get(
        f"/api/v1/loans/applications/{application['id']}", headers=_headers(other_token)
    )
    assert detail.status_code == 404
    assert application["application_ref"] not in detail.text

    # Authentication is decided before the reference is parsed.
    anonymous = await client.get("/api/v1/loans/applications", params={"application_ref": "LD-12x"})
    assert anonymous.status_code == 401


# ---------------------------------------------------------------------------
# Admin lists and search
# ---------------------------------------------------------------------------


async def test_admin_loan_deal_and_enquiry_lists_carry_and_search_references(
    client: AsyncClient,
) -> None:
    from app.tests.test_commission_api import _make_admin

    admin_token, _ = await _make_admin(client)
    loan_id = await _seed_loan()
    deal_id = await _seed_deal()
    loan_ref = format_application_ref(await _application_number(loan_id))
    deal_ref = format_deal_ref(await _deal_number(deal_id))

    loans = await client.get(
        "/api/v1/admin/loans", params={"application_ref": loan_ref}, headers=_headers(admin_token)
    )
    assert loans.status_code == 200, loans.text
    assert [(r["id"], r["application_ref"]) for r in loans.json()["applications"]] == [
        (loan_id, loan_ref)
    ]
    deals = await client.get(
        "/api/v1/admin/property-deals",
        params={"deal_ref": deal_ref.lower()},
        headers=_headers(admin_token),
    )
    assert deals.status_code == 200, deals.text
    assert [(r["id"], r["deal_ref"]) for r in deals.json()["deals"]] == [(deal_id, deal_ref)]

    for path, param in (
        ("/api/v1/admin/loans", "application_ref"),
        ("/api/v1/admin/property-deals", "deal_ref"),
        ("/api/v1/admin/operations/financial-service-enquiries", "enquiry_ref"),
    ):
        bad = await client.get(path, params={param: "LD-5"}, headers=_headers(admin_token))
        assert bad.status_code == 422, path

    _, _, enquiry = await _create_client_records(client)
    enquiries = await client.get(
        "/api/v1/admin/operations/financial-service-enquiries",
        params={"enquiry_ref": enquiry["enquiry_ref"]},
        headers=_headers(admin_token),
    )
    assert enquiries.status_code == 200, enquiries.text
    assert [(r["id"], r["enquiry_ref"]) for r in enquiries.json()["enquiries"]] == [
        (enquiry["id"], enquiry["enquiry_ref"])
    ]
    assert enquiries.json()["total"] == 1


async def test_client_cannot_use_the_admin_reference_search(client: AsyncClient) -> None:
    token, application, _ = await _create_client_records(client)
    res = await client.get(
        "/api/v1/admin/loans",
        params={"application_ref": application["application_ref"]},
        headers=_headers(token),
    )
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# Telecaller, client deal and Agent views
# ---------------------------------------------------------------------------


async def test_telecaller_lead_detail_carries_the_application_ref(client: AsyncClient) -> None:
    from app.tests.test_telecaller_api import (
        _seed_assigned_lead,
        _seed_loan_application,
        _seed_telecaller,
        _telecaller_token,
    )

    auth_uuid, staff_uuid = await _seed_telecaller("loans")
    lead_id = await _seed_assigned_lead("loans", staff_uuid)
    application_id = await _seed_loan_application(lead_id)
    ref = format_application_ref(await _application_number(application_id))

    detail = await client.get(
        f"/api/v1/telecaller/leads/{lead_id}",
        headers=_headers(_telecaller_token(auth_uuid, staff_uuid)),
    )
    assert detail.status_code == 200, detail.text
    assert [(a["id"], a["application_ref"]) for a in detail.json()["loan_applications"]] == [
        (application_id, ref)
    ]


async def test_telecaller_created_deal_ref_reaches_its_client(client: AsyncClient) -> None:
    from app.tests.test_property_deal_progress_api import (
        _create_deal,
        _seed_property,
        _seed_registered_lead,
        _seed_telecaller,
        _telecaller_token,
    )
    from conftest import do_login

    tc_uid, tc_staff = await _seed_telecaller()
    tc_headers = _headers(_telecaller_token(tc_uid, tc_staff))
    mobile, lead_id = await _seed_registered_lead(client, tc_staff)
    deal = await _create_deal(client, lead_id, await _seed_property(), tc_headers)
    ref = format_deal_ref(await _deal_number(deal["id"]))
    assert deal["deal_ref"] == ref

    client_headers = _headers(await do_login(client, mobile))
    listed = await client.get("/api/v1/property-deals", headers=client_headers)
    assert {d["id"]: d["deal_ref"] for d in listed.json()["deals"]}[deal["id"]] == ref
    found = await client.get(
        "/api/v1/property-deals", params={"deal_ref": ref}, headers=client_headers
    )
    assert [d["id"] for d in found.json()["deals"]] == [deal["id"]]

    # Another client searching the same reference finds nothing.
    from conftest import full_registration

    other_token, _ = await full_registration(client, lines=["loans", "real_estate"])
    hidden = await client.get(
        "/api/v1/property-deals", params={"deal_ref": ref}, headers=_headers(other_token)
    )
    assert hidden.status_code == 200 and hidden.json()["deals"] == []


async def test_agent_lead_history_carries_record_refs(client: AsyncClient) -> None:
    from app.tests.test_agent_api import _agent_token, _seed_agent

    auth_uuid, profile_uuid = await _seed_agent("loans")
    loan_id = await _seed_loan(agent_profile=profile_uuid)
    async with db_session.AsyncSessionLocal() as db:
        lead_id = await db.scalar(
            select(LoanApplication.lead_uuid).where(LoanApplication.id == uuid.UUID(loan_id))
        )
    ref = format_application_ref(await _application_number(loan_id))

    history = await client.get(
        f"/api/v1/agent/leads/{lead_id}/history",
        headers=_headers(_agent_token(auth_uuid, profile_uuid)),
    )
    assert history.status_code == 200, history.text
    assert [(a["id"], a["application_ref"]) for a in history.json()["applications"]] == [
        (loan_id, ref)
    ]


# ---------------------------------------------------------------------------
# Money surfaces: commissions, payouts, Agent earnings, fee cashbacks
# ---------------------------------------------------------------------------


async def test_commission_and_payout_surfaces_carry_the_record_ref(client: AsyncClient) -> None:
    from app.tests.test_agent_api import _agent_token, _seed_agent
    from app.tests.test_commission_api import _make_admin
    from app.tests.test_commission_payout_api import _payout_body, _seed_commission

    maker_token, maker_uid = await _make_admin(client)

    # Eligible queue (a disbursed loan of an Agent's lead) and the created row.
    _, queue_agent = await _seed_agent("loans")
    queue_loan = await _seed_loan(agent_profile=queue_agent)
    queue_ref = format_application_ref(await _application_number(queue_loan))
    eligible = await client.get(
        "/api/v1/admin/commissions/eligible", params={"limit": 200}, headers=_headers(maker_token)
    )
    assert eligible.status_code == 200, eligible.text
    row = next(d for d in eligible.json()["deals"] if d["deal_uuid"] == queue_loan)
    assert row["record_ref"] == queue_ref
    created = await client.post(
        "/api/v1/admin/commissions",
        headers=_headers(maker_token),
        json={"deal_type": "loan_application", "deal_uuid": queue_loan, "agreed_amount_paise": 1},
    )
    assert created.status_code == 201, created.text
    assert created.json()["record_ref"] == queue_ref

    # A paid commission: payout list, covered items, Agent earnings and sheet.
    agent_uid, agent_profile = await _seed_agent("loans")
    commission_id = await _seed_commission(
        agent_auth_user_uuid=agent_uid,
        agent_profile_uuid=agent_profile,
        business_line="loans",
        entered_by_uuid=maker_uid,
    )
    async with db_session.AsyncSessionLocal() as db:
        number = await db.scalar(
            text(
                "SELECT a.application_number FROM commissions c "
                "JOIN loan_applications a ON a.id = c.loan_application_uuid WHERE c.id = :id"
            ),
            {"id": commission_id},
        )
    ref = format_application_ref(number)

    listed = await client.get(
        "/api/v1/admin/commissions",
        params={"agent_profile_uuid": agent_profile},
        headers=_headers(maker_token),
    )
    assert (
        next(c for c in listed.json()["commissions"] if c["id"] == commission_id)["record_ref"]
        == ref
    )

    paid = await client.post(
        f"/api/v1/admin/commissions/{commission_id}/payout",
        headers=_headers(maker_token),
        json=_payout_body(),
    )
    assert paid.status_code == 201, paid.text
    payout_id = paid.json()["payout_id"]
    payouts = await client.get(
        "/api/v1/payouts", params={"limit": 500}, headers=_headers(maker_token)
    )
    payout = next(p for p in payouts.json()["payouts"] if p["id"] == payout_id)
    assert payout["record_refs"] == [ref]
    items = await client.get(
        f"/api/v1/admin/commissions/payouts/{payout_id}/items", headers=_headers(maker_token)
    )
    assert [item["record_ref"] for item in items.json()] == [ref]

    agent_token = _agent_token(agent_uid, agent_profile)
    earnings = await client.get("/api/v1/agent/earnings", headers=_headers(agent_token))
    assert earnings.status_code == 200, earnings.text
    earning = next(r for r in earnings.json()["rows"] if r["id"] == commission_id)
    assert earning["record_ref"] == ref
    searched = await client.get(
        "/api/v1/agent/earnings", params={"q": ref.lower()}, headers=_headers(agent_token)
    )
    assert [r["id"] for r in searched.json()["rows"]] == [commission_id]


async def test_fee_cashback_surfaces_carry_the_application_ref(client: AsyncClient) -> None:
    from app.tests.test_commission_api import _make_admin
    from app.tests.test_fee_cashback_api import _seed_loan_application as _seed_cashback_loan

    admin_token, _ = await _make_admin(client)
    loan_id, _ = await _seed_cashback_loan(processing_fee=3000.00)
    ref = format_application_ref(await _application_number(loan_id))

    eligible = await client.get(
        "/api/v1/admin/fee-cashbacks/eligible", params={"limit": 200}, headers=_headers(admin_token)
    )
    row = next(a for a in eligible.json()["applications"] if a["loan_application_uuid"] == loan_id)
    assert row["application_ref"] == ref

    created = await client.post(
        "/api/v1/admin/fee-cashbacks",
        headers=_headers(admin_token),
        json={"loan_application_uuid": loan_id, "amount_paise": 100_000},
    )
    assert created.status_code == 201, created.text
    assert created.json()["application_ref"] == ref
