"""Per-person GST and earnings statements against PostgreSQL (round 4 slice 10).

GST is recorded on the payout when it is authorized and never recomputed;
statements read only PAID payouts by IST settlement date; nobody reads another
person's statement without the department's finance grant.
"""

import csv
import io
import re
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select

from app.core.config import settings
from app.db import session as database
from app.jobs.dispatch_payment_runs import dispatch_payment_runs
from app.models.audit_log import AuditAction, AuditLog
from app.models.payout import Payout, PayoutDestination, PayoutStatus, PayoutType
from app.models.profile import ClientProfile, ProfileStatus, StaffRole, SubAdminAccessProfile
from app.models.referral import Referral, ReferralStatus
from app.models.tds import PersonGstRate, TdsOverride
from app.models.transaction import Transaction, TransactionStatus, TransactionType
from app.schemas.payment_runs import BeneficiaryInput, RunAction, RunPeriod, RunSelection
from app.services import earnings_statements as statements
from app.services import payment_runs as runs
from app.services import payment_setup, payments, tds
from app.services.pay_documents import personal_documents
from app.services.payment_candidates import candidates
from app.tests.contest_support import headers, seed_agent, seed_staff, seed_user, token_for
from app.tests.test_agent_client_tds import agent
from app.tests.test_payment_runs import actor
from conftest import unique_mobile

OCTOBER = date(2026, 10, 1)
REF = re.compile(r"^LD-\d{8,} · LN-\d{8,}$")


async def _verified_destination(who, checker, line="loans"):
    instruction = BeneficiaryInput.model_validate(
        {"method": "vpa", "destination": {"vpa": "gst@demo"}}
    )
    async with database.AsyncSessionLocal() as db, db.begin():
        await payment_setup.save_destination(db, who, line, instruction)
        dest = (await payment_setup.beneficiaries(db, line, who.id))[0]
        await payment_setup.verify_destination(db, checker, line, who.id, dest.version, instruction)


async def _set_gst(manager, user_id, bps, note="GST registered"):
    async with database.AsyncSessionLocal() as db, db.begin():
        await tds.set_gst(db, manager, "loans", user_id, bps, note)


@pytest.mark.asyncio
async def test_gst_is_recorded_at_authorization_and_never_recomputed(monkeypatch):
    monkeypatch.setattr(settings, "PAYOUT_GATEWAY_SIMULATOR", True)
    manager, checker = await actor(StaffRole.SUB_ADMIN), await actor(StaffRole.ADMIN)
    who, source = await agent(manager)  # a 1,000.00 commission
    try:
        async with database.AsyncSessionLocal() as db, db.begin():
            await tds.set_override(db, manager, "loans", who.id, 1_000, "TDS certificate")
        await _set_gst(manager, who.id, 200)
        for target, code in ((manager.id, 403), (checker.id, 404)):
            with pytest.raises(HTTPException) as refused:
                await _set_gst(manager, target, 100, "Not allowed")
            assert refused.value.status_code == code
        async with database.AsyncSessionLocal() as db:
            audit = await db.scalar(
                select(AuditLog).where(
                    AuditLog.action == AuditAction.GST_RATE_UPDATED,
                    AuditLog.entity_uuid == who.id,
                )
            )
            assert audit.detail == {"before_bps": None, "after_bps": 200}
            assert audit.actor_uuid == manager.id
        await _verified_destination(who, checker)

        key = f"commission:{source}"
        async with database.AsyncSessionLocal() as db, db.begin():
            start = await runs.claim(
                db,
                manager,
                RunPeriod(
                    month=date(2200 + uuid4().int % 6000, 1, 1),
                    category="commission",
                    business_line="loans",
                ),
            )
            run = await runs.locked(db, start.run.id, manager, prepare=True)
            (found,) = [c for c in await candidates(db, run) if c.key == key]
            assert (found.gross_paise, found.amount_paise) == (100_000, 88_000)
            assert found.deductions == {"tds": 10_000, "gst": 2_000}
            assert (found.tds_bps, found.gst_bps) == (1_000, 200)
            saved = await runs.save(
                db, run, manager, RunSelection(version=run.version, rows=[{"key": key}])
            )
        run_id = saved.run.id

        # A GST change after the draft was saved refuses submission until refreshed.
        await _set_gst(manager, who.id, 300)
        with pytest.raises(HTTPException) as stale:
            async with database.AsyncSessionLocal() as db, db.begin():
                run = await runs.locked(db, run_id, manager, prepare=True)
                await runs.change(db, run, manager, "submit", RunAction(version=run.version))
        assert stale.value.status_code == 409
        await _set_gst(manager, who.id, 200)

        async with database.AsyncSessionLocal() as db, db.begin():
            run = await runs.locked(db, run_id, manager, prepare=True)
            await runs.change(db, run, manager, "submit", RunAction(version=run.version))
            paid = await runs.change(db, run, checker, "approve", RunAction(version=run.version))
        payout_id = paid.items[0].payout_id
        await dispatch_payment_runs()
        await payments.simulate_gateway_event(
            payout_id=payout_id, event="payout.processed", actor_user_uuid=checker.id
        )

        # Raising the rate after authorization changes nothing already recorded.
        await _set_gst(manager, who.id, 500)
        async with database.AsyncSessionLocal() as db:
            payout = await db.get(Payout, payout_id)
            assert payout.status == PayoutStatus.PAID
            assert (payout.amount_paise, payout.gross_amount_paise) == (88_000, 100_000)
            assert (payout.tds_paise, payout.gst_paise, payout.gst_bps) == (10_000, 2_000, 200)
            ledger = await db.get(Transaction, payout.ledger_transaction_id)
            assert (ledger.amount_paise, ledger.tds_paise, ledger.gst_paise) == (
                88_000,
                10_000,
                2_000,
            )
            (receipt,) = [d for d in await personal_documents(db, who) if d.kind == "receipt"]
            assert [(x.label, x.paid) for x in receipt.deduction_lines] == [
                ("TDS (10%)", 10_000),
                ("GST (2%)", 2_000),
            ]
            subject = await statements.own_subject(db, who, None)
            doc = await statements.statement(
                db, subject, "month", statements.today_ist().replace(day=1)
            )
        (row,) = doc.earnings[0].rows
        assert (row.payout_id, row.gross_paise, row.gst_paise, row.net_paise) == (
            payout_id,
            100_000,
            2_000,
            88_000,
        )
        assert len(row.references) == 1 and REF.match(row.references[0])
        assert [(d.label, d.paise) for d in doc.deductions] == [
            ("TDS (10%)", 10_000),
            ("GST (2%)", 2_000),
        ]

        # The single-payout path uses the person's current GST rate; its
        # idempotency key still refuses a duplicate.
        idempotency = f"gst-{uuid4().hex[:20]}"
        single = await payments.create_payout(
            recipient_user_uuid=who.id,
            payout_type=PayoutType.COMMISSION,
            business_line="loans",
            amount_paise=20_000,
            destination_type=PayoutDestination.VPA,
            destination={"vpa": "gst@demo"},
            idempotency_key=idempotency,
            maker_user_uuid=checker.id,
            actor_role="admin",
        )
        async with database.AsyncSessionLocal() as db:
            row = await db.get(Payout, single)
        assert (row.amount_paise, row.tds_paise, row.gst_paise, row.gst_bps) == (
            17_000,
            2_000,
            1_000,
            500,
        )
        with pytest.raises(payments.PayoutError):
            await payments.create_payout(
                recipient_user_uuid=who.id,
                payout_type=PayoutType.COMMISSION,
                business_line="loans",
                amount_paise=20_000,
                destination_type=PayoutDestination.VPA,
                destination={"vpa": "gst@demo"},
                idempotency_key=idempotency,
                maker_user_uuid=checker.id,
                actor_role="admin",
            )
    finally:
        async with database.AsyncSessionLocal() as db, db.begin():
            await db.execute(delete(TdsOverride).where(TdsOverride.user_id == who.id))
            await db.execute(delete(PersonGstRate).where(PersonGstRate.user_id == who.id))


async def _paid(
    user_id,
    maker_id,
    kind: PayoutType,
    gross: int,
    at: datetime,
    *,
    tds=(0, 0),
    gst=(0, 0),
    line="loans",
    status=PayoutStatus.PAID,
) -> UUID:
    """A settled payout and its ledger row, settled at ``at`` (UTC)."""
    (tds_bps, tds_paise), (gst_bps, gst_paise) = tds, gst
    net = gross - tds_paise - gst_paise
    split = {
        "gross_amount_paise": gross,
        "tds_bps": tds_bps,
        "tds_paise": tds_paise,
        "gst_bps": gst_bps,
        "gst_paise": gst_paise,
    }
    async with database.AsyncSessionLocal() as db, db.begin():
        ledger = Transaction(
            user_uuid=user_id,
            business_line=line,
            type=TransactionType(kind.value),
            status=TransactionStatus.PAID,
            amount_paise=net,
            currency="INR",
            description="Statement fixture",
            created_at=at,
            **split,
        )
        db.add(ledger)
        await db.flush()
        payout = Payout(
            recipient_user_uuid=user_id,
            business_line=line,
            type=kind,
            amount_paise=net,
            currency="INR",
            status=status,
            destination_type=PayoutDestination.VPA,
            destination_hint="***@upi",
            idempotency_key=uuid4().hex,
            maker_user_uuid=maker_id,
            ledger_transaction_id=ledger.id,
            **split,
        )
        db.add(payout)
        await db.flush()
        return payout.id


async def _client(first_name="Client"):
    user = await seed_user(first_name, "Referrer")
    async with database.AsyncSessionLocal() as db, db.begin():
        for line in ("loans", "real_estate"):
            db.add(
                ClientProfile(
                    auth_user_uuid=user.id,
                    business_line=line,
                    customer_code=f"CL{uuid4().hex[:10]}",
                    status=ProfileStatus.ACTIVE,
                )
            )
    return user


async def _account_manager(line: str):
    user, staff = await seed_staff(StaffRole.SUB_ADMIN, first_name="Statements")
    async with database.AsyncSessionLocal() as db, db.begin():
        db.add(
            SubAdminAccessProfile(
                staff_profile_uuid=staff.id,
                status="active",
                version=1,
                grants=[
                    {"assignment": "account_manager", "business_line": line, "actions": ["view"]}
                ],
            )
        )
    return token_for(user, "sub_admin", platform_scope="true", staff_profile=staff), user


@pytest.mark.asyncio
async def test_statements_read_only_paid_payouts_by_ist_date_and_line(client):
    maker, _ = await seed_staff(StaffRole.ADMIN, first_name="Maker")
    person, profile = await seed_agent("loans", first_name="=Evil")
    agent_token = token_for(person, "agent", business_line="loans", agent_profile=profile)
    included = await _paid(
        person.id,
        maker.id,
        PayoutType.COMMISSION,
        100_000,
        datetime(2026, 9, 30, 18, 30, tzinfo=UTC),  # 00:00 IST on 1 October
        tds=(1_000, 10_000),
        gst=(200, 2_000),
    )
    await _paid(
        person.id,
        maker.id,
        PayoutType.CONTEST_REWARD,
        50_000,
        datetime(2026, 10, 15, 6, 0, tzinfo=UTC),
        tds=(1_000, 5_000),
    )
    for at, status in (
        (datetime(2026, 9, 30, 18, 29, 59, tzinfo=UTC), PayoutStatus.PAID),  # 30 Sep IST
        (datetime(2026, 10, 31, 18, 30, tzinfo=UTC), PayoutStatus.PAID),  # 1 Nov IST
        (datetime(2026, 10, 10, 6, 0, tzinfo=UTC), PayoutStatus.REVERSED),
    ):
        await _paid(person.id, maker.id, PayoutType.COMMISSION, 30_000, at, status=status)

    response = await client.get(
        "/api/v1/finance/me/statement",
        params={"period": "month", "start": OCTOBER.isoformat()},
        headers=headers(agent_token),
    )
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    doc = response.json()
    assert (doc["role"], doc["business_line"], doc["label"]) == ("agent", "loans", "October 2026")
    assert [(g["category"], g["subtotal_paise"]) for g in doc["earnings"]] == [
        ("commission", 100_000),
        ("contest_reward", 50_000),
    ]
    (row,) = doc["earnings"][0]["rows"]
    assert (row["payout_id"], row["paid_on"]) == (str(included), "2026-10-01")
    assert [(d["label"], d["paise"]) for d in doc["deductions"]] == [
        ("TDS (10%)", 15_000),
        ("GST (2%)", 2_000),
    ]
    assert (doc["total_earnings_paise"], doc["total_deductions_paise"]) == (150_000, 17_000)
    assert doc["net_paid_paise"] == 133_000

    exported = await client.get(
        "/api/v1/finance/me/statement/export",
        params={"period": "month", "start": OCTOBER.isoformat(), "line": "loans"},
        headers=headers(agent_token),
    )
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/csv")
    assert exported.headers["cache-control"] == "private, no-store"
    assert 'filename="dhanadhara-earnings-statement-' in exported.headers["content-disposition"]
    table = list(csv.reader(io.StringIO(exported.text.lstrip("\ufeff"))))
    assert table[1] == ["Name", "'=Evil Agent"]
    assert ["Total earnings", "1500.00"] in table
    assert ["Total deductions", "170.00"] in table
    assert table[-1] == ["Net paid", "1330.00"]

    # Misaligned and future periods are refused.
    for params in (
        {"period": "month", "start": "2026-10-02"},
        {"period": "week", "start": "2026-10-01"},  # a Thursday
        {"period": "year", "start": "2026-01-01"},
        {"period": "month", "start": "2999-01-01"},
    ):
        refused = await client.get(
            "/api/v1/finance/me/statement", params=params, headers=headers(agent_token)
        )
        assert refused.status_code == 422, params


@pytest.mark.asyncio
async def test_client_referral_statement_filters_by_line(client):
    maker, _ = await seed_staff(StaffRole.ADMIN, first_name="Maker")
    person = await _client()
    client_token = token_for(person, "client", business_line="loans")
    loans = await _paid(
        person.id,
        maker.id,
        PayoutType.REFERRAL_BONUS,
        25_000,
        datetime(2026, 10, 5, 6, 0, tzinfo=UTC),
        tds=(1_000, 2_500),
    )
    mobile = unique_mobile()
    async with database.AsyncSessionLocal() as db, db.begin():
        db.add(
            Referral(
                referrer_auth_user_uuid=person.id,
                referred_mobile=mobile,
                business_line="loans",
                conversion_status=ReferralStatus.PAID,
                bonus_amount_paise=25_000,
                reward_payout_uuid=loans,
            )
        )
    await _paid(
        person.id,
        maker.id,
        PayoutType.REFERRAL_BONUS,
        10_000,
        datetime(2026, 10, 6, 6, 0, tzinfo=UTC),
        line="real_estate",
    )

    response = await client.get(
        "/api/v1/finance/me/statement",
        params={"period": "month", "start": OCTOBER.isoformat()},
        headers=headers(client_token),
    )
    assert response.status_code == 200, response.text
    doc = response.json()
    assert (doc["role"], doc["business_line"], doc["lines"]) == (
        "client",
        "loans",
        ["loans", "real_estate"],
    )
    assert [(g["category"], g["subtotal_paise"]) for g in doc["earnings"]] == [
        ("referral_bonus", 25_000),
        ("contest_reward", 0),
    ]
    (row,) = doc["earnings"][0]["rows"]
    assert row["references"] == [f"Referral ***{mobile[-4:]}"]
    assert [(d["label"], d["paise"]) for d in doc["deductions"]] == [
        ("TDS (10%)", 2_500),
        ("GST", 0),
    ]
    assert doc["net_paid_paise"] == 22_500

    other_line = await client.get(
        "/api/v1/finance/me/statement",
        params={"period": "year", "start": "2026-04-01", "line": "real_estate"},
        headers=headers(client_token),
    )
    assert other_line.status_code == 200
    assert other_line.json()["label"] == "FY 2026-27"
    assert other_line.json()["total_earnings_paise"] == 10_000


@pytest.mark.asyncio
async def test_statement_access_is_own_or_the_departments_finance_grant(client):
    maker, _ = await seed_staff(StaffRole.ADMIN, first_name="Maker")
    person, profile = await seed_agent("loans", first_name="Owner")
    await _paid(
        person.id,
        maker.id,
        PayoutType.COMMISSION,
        40_000,
        datetime(2026, 10, 7, 6, 0, tzinfo=UTC),
    )
    other, other_profile = await seed_agent("loans", first_name="Other")
    other_token = token_for(other, "agent", business_line="loans", agent_profile=other_profile)
    referrer = await _client()
    client_token = token_for(referrer, "client", business_line="loans")
    telecaller, telecaller_staff = await seed_staff(StaffRole.TELECALLER, business_line="loans")
    telecaller_token = token_for(
        telecaller, "telecaller", business_line="loans", staff_profile=telecaller_staff
    )
    loans_manager, _ = await _account_manager("loans")
    estate_manager, _ = await _account_manager("real_estate")
    admin_user, admin_staff = await seed_staff(StaffRole.ADMIN, first_name="Checker")
    admin = token_for(admin_user, "admin", platform_scope="true", staff_profile=admin_staff)
    path = f"/api/v1/finance/statements/{person.id}"
    params = {"period": "month", "start": OCTOBER.isoformat(), "line": "loans"}

    for token, code in (
        (other_token, 404),
        (client_token, 404),
        (telecaller_token, 403),
        (estate_manager, 403),
    ):
        denied = await client.get(path, params=params, headers=headers(token))
        assert denied.status_code == code, denied.text
        exported = await client.get(f"{path}/export", params=params, headers=headers(token))
        assert exported.status_code == code
    # Another Agent only ever sees their own (empty) statement.
    own = await client.get(
        "/api/v1/finance/me/statement", params=params, headers=headers(other_token)
    )
    assert own.status_code == 200 and own.json()["recipient_id"] == str(other.id)
    assert own.json()["total_earnings_paise"] == 0
    # Staff hold no Agent or Client profile, so they have no own statement.
    mine = await client.get(
        "/api/v1/finance/me/statement", params=params, headers=headers(telecaller_token)
    )
    assert mine.status_code == 404

    for token in (loans_manager, admin):
        allowed = await client.get(path, params=params, headers=headers(token))
        assert allowed.status_code == 200, allowed.text
        assert allowed.json()["recipient_id"] == str(person.id)
        assert allowed.json()["total_earnings_paise"] == 40_000
        assert allowed.headers["cache-control"] == "private, no-store"
    exported = await client.get(f"{path}/export", params=params, headers=headers(loans_manager))
    assert exported.status_code == 200 and "Net paid,400.00" in exported.text
    # A staff account is not a statement subject, and the wrong line is not either.
    missing = await client.get(
        f"/api/v1/finance/statements/{telecaller.id}", params=params, headers=headers(admin)
    )
    assert missing.status_code == 404
    wrong_line = await client.get(
        path, params={**params, "line": "real_estate"}, headers=headers(admin)
    )
    assert wrong_line.status_code == 404

    people = await client.get(
        "/api/v1/finance/statements/people",
        params={"line": "loans"},
        headers=headers(loans_manager),
    )
    assert people.status_code == 200
    assert {
        "id": str(person.id),
        "name": "Owner Agent",
        "role": "agent",
        "code": profile.agent_code,
    } in people.json()
    assert str(other.id) not in {p["id"] for p in people.json()}  # nothing paid yet
    refused = await client.get(
        "/api/v1/finance/statements/people",
        params={"line": "loans"},
        headers=headers(estate_manager),
    )
    assert refused.status_code == 403
