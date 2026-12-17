"""GET /api/v1/referrals/{id} (client feedback round 6, S13).

What a referring Client sees of the lead behind their own referral: the exact
response keys, the confirmed final amount only after closure, and that every
other lead, application and referrer stays out. The first two tests drive the
real sign-up, progression and closure hooks; the rest seed the rows.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.models.lead import Lead, LeadOrigin, LeadStatus
from app.models.lead_activity import CallDisposition, LeadActivity
from app.models.loan import Bank, LoanApplication, LoanStatus, LoanType
from app.models.profile import ClientProfile, ProfileStatus
from app.models.property_deal import PropertyDeal, PropertyDealStatus
from app.models.referral import Referral, ReferralStatus
from app.models.transaction import Transaction, TransactionStatus, TransactionType
from app.models.user import User, UserStatus
from app.tests.contest_support import main_admin_token
from app.tests.loan_information_support import DISBURSEMENT, with_information
from app.tests.test_property_deal_progress_api import _seed_property
from app.tests.test_telecaller_api import _seed_telecaller
from conftest import PASSWORD, full_registration, loan_application_payload, unique_mobile

pytestmark = pytest.mark.asyncio

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

DETAIL_KEYS = {
    "id",
    "referred_mobile_masked",
    "business_line",
    "conversion_status",
    "bonus_amount_paise",
    "converted_at",
    "created_at",
    "converted_item",
    "eligibility",
    "eligibility_reason",
    "eligibility_reason_label",
    "referred_name",
    "lead_state",
    "lead",
    "loan",
    "bonus_paid_at",
}
LEAD_KEYS = {"lead_ref", "business_line", "product_label", "lead_progress"}
LOAN_KEYS = {
    "application_ref",
    "product_label",
    "status",
    "applied_at",
    "submitted_at",
    "approved_at",
    "disbursed_at",
    "closed_at",
    "final_loan_amount",
}
# Never in a referrer's response, at any depth.
FORBIDDEN_KEYS = {
    "accrual_reason",
    "amount",
    "amount_requested",
    "amount_sanctioned",
    "bank_id",
    "bank_name",
    "debts",
    "details",
    "disbursements",
    "disposition",
    "documents",
    "employment",
    "final_amount_pending",
    "form_answers",
    "income",
    "information",
    "interest_rate",
    "lead_uuid",
    "mobile",
    "needs_review",
    "notes",
    "processing_fee",
    "referred_auth_user_uuid",
    "referred_mobile",
    "requirement",
    "reward_payout_uuid",
    "status_reason",
    "telecaller",
}


def _session():
    import app.db.session as _session_mod

    return _session_mod.AsyncSessionLocal()


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _keys(value: object) -> Iterator[str]:
    if isinstance(value, dict):
        for key, inner in value.items():
            yield key
            yield from _keys(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _keys(inner)


def _assert_shape(body: dict) -> None:
    assert set(body) == DETAIL_KEYS
    assert body["lead"] is None or set(body["lead"]) == LEAD_KEYS
    assert body["loan"] is None or set(body["loan"]) == LOAN_KEYS
    assert FORBIDDEN_KEYS.isdisjoint(_keys(body))


async def _detail(client: AsyncClient, token: str, referral_id: object) -> dict:
    res = await client.get(f"/api/v1/referrals/{referral_id}", headers=_headers(token))
    assert res.status_code == 200, res.text
    assert res.headers["cache-control"] == "private, no-store"
    _assert_shape(res.json())
    return res.json()


async def _user_id(mobile: str) -> uuid.UUID:
    async with _session() as db:
        return (await db.scalars(select(User.id).where(User.mobile == mobile))).one()


async def _referrer(client: AsyncClient) -> tuple[str, uuid.UUID]:
    token, mobile = await full_registration(client, lines=["loans"])
    return token, await _user_id(mobile)


async def _person(db, line: str = "loans") -> tuple[User, ClientProfile]:
    user = User(
        first_name="Meera",
        last_name="Nair",
        mobile=unique_mobile(),
        email=f"referred_{uuid.uuid4().hex[:12]}@example.com",
        password_hash="x",
    )
    db.add(user)
    await db.flush()
    return user, await _profile(db, user, line)


async def _profile(db, user: User, line: str) -> ClientProfile:
    profile = ClientProfile(
        auth_user_uuid=user.id,
        business_line=line,
        customer_code=f"CL{uuid.uuid4().hex[:10]}",
        status=ProfileStatus.ACTIVE,
    )
    db.add(profile)
    await db.flush()
    return profile


async def _lead(db, profile: ClientProfile, product: LoanType | None = None, **values) -> Lead:
    lead = Lead(
        name="Internal lead name",
        mobile=unique_mobile(),
        business_line=profile.business_line,
        client_profile_uuid=profile.id,
        status=LeadStatus.WORKING,
        origin=LeadOrigin.DIRECT,
        product_id=product.id if product else None,
        requirement={"notes": "private requirement note"},
        **values,
    )
    db.add(lead)
    await db.flush()
    return lead


async def _product(db, label: str) -> LoanType:
    product = LoanType(name=f"p_{uuid.uuid4().hex[:10]}", label=label)
    db.add(product)
    await db.flush()
    return product


async def _loan(
    db,
    lead: Lead,
    product: LoanType,
    status: LoanStatus,
    *,
    final: str | None = None,
    pending: bool = False,
) -> LoanApplication:
    closed = status in (LoanStatus.CLOSED, LoanStatus.REJECTED)
    loan = LoanApplication(
        lead_uuid=lead.id,
        client_profile_uuid=lead.client_profile_uuid,
        business_line="loans",
        loan_type_id=product.id,
        amount_requested=3_131_313,
        amount_sanctioned=2_929_292,
        interest_rate=8.5,
        status=status,
        status_reason="private status note",
        opened_at=T0,
        closed_at=T0 if closed else None,
        # ck_loan_final_amount: an amount, or one awaiting confirmation, needs a disbursal.
        disbursed_at=T0 if final or pending else None,
        final_loan_amount=Decimal(final) if final else None,
        final_amount_pending=pending,
    )
    db.add(loan)
    await db.flush()
    return loan


async def _referral(
    db,
    referrer: uuid.UUID,
    user: User | None,
    *,
    lead: Lead | None = None,
    status: ReferralStatus = ReferralStatus.PENDING,
    loan: LoanApplication | None = None,
    deal: PropertyDeal | None = None,
    line: str | None = None,
    **values,
) -> Referral:
    record = loan or deal
    row = Referral(
        referrer_auth_user_uuid=referrer,
        referred_mobile=user.mobile if user else unique_mobile(),
        referred_auth_user_uuid=user.id if user else None,
        referred_lead_uuid=lead.id if lead else None,
        conversion_status=status,
        business_line=record.business_line if record else line,
        converted_ref_type=("loan_application" if loan else "property_deal") if record else None,
        converted_ref_uuid=record.id if record else None,
        converted_at=T0 if record else None,
        **values,
    )
    db.add(row)
    await db.flush()
    return row


# ---------------------------------------------------------------------------
# Real hooks, end to end
# ---------------------------------------------------------------------------


async def test_referrer_follows_the_loan_and_sees_the_amount_after_closure(
    client: AsyncClient,
) -> None:
    token, _ = await _referrer(client)
    code = (await client.get("/api/v1/referrals/me", headers=_headers(token))).json()["code"]
    friend, mobile = await full_registration(client, lines=["loans"], referral_code=code)
    (row,) = (await client.get("/api/v1/referrals", headers=_headers(token))).json()["referrals"]

    # Signed up: the lead exists, nothing applied for yet.
    body = await _detail(client, token, row["id"])
    assert body["lead_state"] == "available"
    assert body["referred_name"] == "Test User"
    assert body["referred_mobile_masked"] == f"***{mobile[-4:]}"
    assert body["lead"]["lead_ref"].startswith("LD-")
    assert body["lead"]["business_line"] == "loans"
    assert body["loan"] is None

    created = await client.post(
        "/api/v1/loans/applications",
        headers=_headers(friend),
        json=await loan_application_payload(client, friend),
    )
    assert created.status_code == 201, created.text
    application = created.json()
    body = await _detail(client, token, row["id"])
    assert body["loan"]["application_ref"] == application["application_ref"]
    assert body["loan"]["status"] == "new"
    assert body["loan"]["product_label"] == body["lead"]["product_label"] == "Personal Loan"
    assert body["lead"]["lead_progress"] == "open"
    assert body["loan"]["final_loan_amount"] is None

    admin = _headers(await main_admin_token())
    async with _session() as db:
        bank_id = str(await db.scalar(select(Bank.id).where(Bank.active.is_(True)).limit(1)))
    await with_information(application["id"])
    for step in (
        {"status": "docs_collected"},
        {"status": "submitted_to_bank"},
        {"status": "sanctioned", "amount_sanctioned": "515151", "bank_id": bank_id},
        {"status": "disbursed", "disbursements": [DISBURSEMENT]},
    ):
        res = await client.patch(
            f"/api/v1/admin/loan-applications/{application['id']}", json=step, headers=admin
        )
        assert res.status_code == 200, res.text

    # Disbursed and awaiting confirmation: status and dates, no amount.
    body = await _detail(client, token, row["id"])
    assert body["lead"]["lead_progress"] == "under_process"
    loan = body["loan"]
    assert loan["status"] == "disbursed"
    assert loan["submitted_at"] and loan["approved_at"] and loan["disbursed_at"]
    assert loan["closed_at"] is None and loan["final_loan_amount"] is None
    assert body["conversion_status"] == "pending"

    res = await client.patch(
        f"/api/v1/admin/loan-applications/{application['id']}",
        json={"status": "closed", "final_loan_amount": "480000"},
        headers=admin,
    )
    assert res.status_code == 200, res.text
    raw = await client.get(f"/api/v1/referrals/{row['id']}", headers=_headers(token))
    body = raw.json()
    _assert_shape(body)
    assert body["lead"]["lead_progress"] == "converted"
    assert body["loan"]["status"] == "closed" and body["loan"]["closed_at"]
    assert body["loan"]["final_loan_amount"] == "480000.00"
    assert body["conversion_status"] in {"converted", "accrued"}
    for private in (mobile, "500000", "515151", "Synthetic test residence", "60000"):
        assert private not in raw.text

    # The list keeps its shape: no lead, loan or amount in it.
    listed = (await client.get("/api/v1/referrals", headers=_headers(token))).json()["referrals"]
    assert set(listed[0]) == DETAIL_KEYS - {
        "referred_name",
        "lead_state",
        "lead",
        "loan",
        "bonus_paid_at",
    }
    assert "480000" not in str(listed)

    # The person deletes their account: their details go, the referral stays.
    res = await client.request(
        "DELETE",
        "/api/v1/auth/me",
        headers=_headers(friend),
        json={"current_password": PASSWORD},
    )
    assert res.status_code in (200, 204), res.text
    body = await _detail(client, token, row["id"])
    assert body["lead_state"] == "unavailable"
    assert body["referred_name"] is body["lead"] is body["loan"] is None


async def test_only_the_referrer_can_open_it(client: AsyncClient) -> None:
    token, uid = await _referrer(client)
    stranger, _ = await _referrer(client)
    friend, friend_mobile = await full_registration(client, lines=["loans"])
    async with _session() as db:
        user = (await db.scalars(select(User).where(User.mobile == friend_mobile))).one()
        referral = await _referral(db, uid, user)
        await db.commit()
    url = f"/api/v1/referrals/{referral.id}"
    assert (await client.get(url, headers=_headers(token))).status_code == 200
    # Another Client, the referred person and a platform Admin (whose RLS
    # branch can read every referral) all get the same answer as an unknown id.
    unknown = await client.get(f"/api/v1/referrals/{uuid.uuid4()}", headers=_headers(token))
    assert unknown.status_code == 404
    for other in (stranger, friend, await main_admin_token()):
        res = await client.get(url, headers=_headers(other))
        assert (res.status_code, res.json()) == (404, unknown.json())
    assert (await client.get(url)).status_code == 401
    assert (
        await client.get("/api/v1/referrals/not-an-id", headers=_headers(token))
    ).status_code == 422


# ---------------------------------------------------------------------------
# Attribution
# ---------------------------------------------------------------------------


async def test_converted_referral_shows_its_own_application_only(client: AsyncClient) -> None:
    """Other applications by the same person, on the same or another lead, and
    the earlier lead recorded at sign-up never appear."""
    token, uid = await _referrer(client)
    async with _session() as db:
        user, profile = await _person(db)
        home, car = await _product(db, "S13 Home"), await _product(db, "S13 Car")
        signup_lead = await _lead(db, profile, home)
        lead = await _lead(db, profile, car)
        loan = await _loan(db, lead, home, LoanStatus.CLOSED, final="4100000.50")
        same_lead = await _loan(db, lead, car, LoanStatus.CLOSED, final="777777")
        other_lead = await _loan(db, signup_lead, car, LoanStatus.UNDER_REVIEW)
        referral = await _referral(
            db, uid, user, lead=signup_lead, loan=loan, status=ReferralStatus.CONVERTED
        )
        await db.commit()
        refs = [same_lead.application_ref, other_lead.application_ref, signup_lead.lead_ref]
        expected = lead.lead_ref, loan.application_ref

    body = await _detail(client, token, referral.id)
    assert (body["lead"]["lead_ref"], body["loan"]["application_ref"]) == expected
    assert body["lead"]["product_label"] == body["loan"]["product_label"] == "S13 Home"
    assert body["loan"]["final_loan_amount"] == "4100000.50"
    for hidden in (*refs, "777777", "S13 Car", "3131313", "2929292"):
        assert hidden not in str(body)


async def test_pending_referral_with_several_applications_shows_none(client: AsyncClient) -> None:
    token, uid = await _referrer(client)
    async with _session() as db:
        user, profile = await _person(db)
        home, car = await _product(db, "S13 Home"), await _product(db, "S13 Car")
        lead = await _lead(db, profile, home)
        await _loan(db, lead, home, LoanStatus.REJECTED)
        referral = await _referral(db, uid, user, lead=lead)
        await db.commit()
    body = await _detail(client, token, referral.id)
    assert body["loan"]["status"] == "rejected" and body["loan"]["closed_at"]
    assert body["lead"]["lead_progress"] == "not_converted"

    async with _session() as db:
        await _loan(db, lead, car, LoanStatus.CLOSED, final="888888")
        await db.commit()
    body = await _detail(client, token, referral.id)
    assert body["lead_state"] == "available"
    assert body["loan"] is None and body["lead"]["product_label"] is None
    for hidden in ("888888", "LN-", "S13 Home", "S13 Car"):
        assert hidden not in str(body)


async def test_records_of_someone_else_are_never_resolved(client: AsyncClient) -> None:
    """A stored id that is not the referred person's resolves to nothing."""
    token, uid = await _referrer(client)
    async with _session() as db:
        user, profile = await _person(db)
        stranger, stranger_profile = await _person(db)
        product = await _product(db, "S13 Home")
        foreign = await _lead(db, stranger_profile, product)
        foreign_loan = await _loan(db, foreign, product, LoanStatus.CLOSED, final="666666")
        unclaimed = await _lead(db, profile)
        unclaimed.client_profile_uuid = None
        pending = await _referral(db, uid, user, lead=foreign)
        user_two, _ = await _person(db)
        converted = await _referral(
            db, uid, user_two, loan=foreign_loan, status=ReferralStatus.CONVERTED
        )
        user_three, _ = await _person(db)
        not_claimed = await _referral(db, uid, user_three, lead=unclaimed)
        await db.commit()
    for referral in (pending, converted, not_claimed):
        body = await _detail(client, token, referral.id)
        assert body["lead_state"] == "unavailable"
        assert body["lead"] is body["loan"] is None
        assert body["referred_name"] == "Meera Nair"
        assert "666666" not in str(body)


async def test_property_referral_shows_the_lead_without_any_price(client: AsyncClient) -> None:
    token, uid = await _referrer(client)
    property_id = uuid.UUID(await _seed_property())
    async with _session() as db:
        user, estate = await _person(db, "real_estate")
        loans_profile = await _profile(db, user, "loans")
        product = await _product(db, "S13 Home")
        loans_lead = await _lead(db, loans_profile, product)
        await _loan(db, loans_lead, product, LoanStatus.CLOSED, final="555555")
        lead = await _lead(db, estate)
        lead.status = LeadStatus.CONVERTED
        deal = PropertyDeal(
            lead_uuid=lead.id,
            client_profile_uuid=estate.id,
            property_id=property_id,
            business_line="real_estate",
            price_quoted=9_191_919,
            booking_amount=818_181,
            status=PropertyDealStatus.CLOSED,
            status_reason="private negotiation note",
        )
        db.add(deal)
        await db.flush()
        # Sign-up recorded the loans lead; the property deal is what converted.
        referral = await _referral(
            db, uid, user, lead=loans_lead, deal=deal, status=ReferralStatus.CONVERTED
        )
        await db.commit()
    body = await _detail(client, token, referral.id)
    assert body["converted_item"]["kind"] == "property"
    assert body["converted_item"]["title"] == "Deal Test Apartment"
    assert body["lead"] == {
        "lead_ref": lead.lead_ref,
        "business_line": "real_estate",
        "product_label": None,
        "lead_progress": "converted",
    }
    assert body["loan"] is None
    for hidden in ("9191919", "818181", "555555", "S13 Home", "private"):
        assert hidden not in str(body)


# ---------------------------------------------------------------------------
# Amount, states and reward
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "pending"),
    [
        # Closed before final amounts existed: nothing stands in for it.
        (LoanStatus.CLOSED, False),
        # Disbursed, with the amount still to be confirmed.
        (LoanStatus.DISBURSED, True),
        (LoanStatus.SANCTIONED, False),
        (LoanStatus.REJECTED, False),
    ],
)
async def test_amount_needs_a_confirmed_closure(
    client: AsyncClient, status: LoanStatus, pending: bool
) -> None:
    token, uid = await _referrer(client)
    async with _session() as db:
        user, profile = await _person(db)
        product = await _product(db, "S13 Home")
        lead = await _lead(db, profile, product)
        loan = await _loan(db, lead, product, status, pending=pending)
        referral = await _referral(db, uid, user, loan=loan, status=ReferralStatus.CONVERTED)
        await db.commit()
    body = await _detail(client, token, referral.id)
    assert body["loan"]["status"] == status.value
    assert body["loan"]["final_loan_amount"] is None
    for hidden in ("2929292", "3131313", "private status note"):
        assert hidden not in str(body)


async def test_call_outcomes_and_notes_stay_private(client: AsyncClient) -> None:
    token, uid = await _referrer(client)
    _, staff = await _seed_telecaller("loans")
    async with _session() as db:
        user, profile = await _person(db)
        product = await _product(db, "S13 Home")
        lead = await _lead(db, profile, product)
        db.add(
            LeadActivity(
                lead_uuid=lead.id,
                telecaller_staff_profile_uuid=uuid.UUID(str(staff)),
                business_line="loans",
                disposition=CallDisposition.NOT_INTERESTED,
                notes="private call note",
            )
        )
        referral = await _referral(db, uid, user, lead=lead)
        await db.commit()
    body = await _detail(client, token, referral.id)
    # Only the derived label, never the outcome behind it.
    assert body["lead"]["lead_progress"] == "not_converted"
    assert body["lead"]["product_label"] == "S13 Home"
    for hidden in ("not_interested", "private", "Internal lead name", lead.mobile, user.mobile):
        assert hidden not in str(body)


async def test_unregistered_void_and_deleted_referrals_show_no_lead(client: AsyncClient) -> None:
    token, uid = await _referrer(client)
    async with _session() as db:
        unregistered = await _referral(db, uid, None)
        product = await _product(db, "S13 Home")
        rows = []
        for status in (ReferralStatus.VOID, ReferralStatus.CONVERTED):
            user, profile = await _person(db)
            lead = await _lead(db, profile, product)
            loan = await _loan(db, lead, product, LoanStatus.CLOSED, final="434343")
            rows.append(await _referral(db, uid, user, lead=lead, loan=loan, status=status))
        await db.execute(
            update(User).where(User.id == user.id).values(status=UserStatus.SOFT_DELETED)
        )
        await db.commit()
    for referral, state in (
        (unregistered, "not_registered"),
        (rows[0], "unavailable"),
        (rows[1], "unavailable"),
    ):
        body = await _detail(client, token, referral.id)
        assert body["lead_state"] == state
        assert body["referred_name"] is body["lead"] is body["loan"] is None
        assert "434343" not in str(body)


async def test_paid_bonus_carries_its_date_from_the_referrers_own_ledger(
    client: AsyncClient,
) -> None:
    token, uid = await _referrer(client)
    _, other = await _referrer(client)
    async with _session() as db:
        product = await _product(db, "S13 Home")
        rows = []
        for owner, status in (
            (uid, ReferralStatus.PAID),
            (other, ReferralStatus.PAID),
            (uid, ReferralStatus.ACCRUED),
        ):
            txn = Transaction(
                user_uuid=owner,
                business_line="loans",
                type=TransactionType.REFERRAL_BONUS,
                status=TransactionStatus.PAID,
                amount_paise=50_000,
                description="Referral bonus payout",
                created_at=T0,
            )
            db.add(txn)
            await db.flush()
            user, profile = await _person(db)
            rows.append(
                await _referral(
                    db,
                    uid,
                    user,
                    lead=await _lead(db, profile, product),
                    status=status,
                    line="loans",
                    reward_txn_uuid=txn.id,
                    bonus_amount_paise=50_000,
                )
            )
        await db.commit()
    details = [await _detail(client, token, row.id) for row in rows]
    dates = [body["bonus_paid_at"] for body in details]
    assert dates[0] is not None and datetime.fromisoformat(dates[0]) == T0
    assert dates[1:] == [None, None]
    # Converted, but the converting record is not on file: no guess from sign-up.
    assert {body["lead_state"] for body in details} == {"unavailable"}
    assert all(body["lead"] is None for body in details)
