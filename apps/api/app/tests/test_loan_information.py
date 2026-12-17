"""Private intake, cheque replacement, final amounts and access checks."""

from decimal import Decimal
from uuid import UUID

import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import select

from app.core.deps import _set_rls_context
from app.db import session
from app.models.loan import LoanApplication, LoanApplicationDetails
from app.schemas.loan_information import Disbursement, LoanInformation
from app.services.commission_rates import suggest_commission

from .loan_information_support import DISBURSEMENT, INFORMATION
from .test_loan_progress_api import _admin_token
from .test_telecaller_api import (
    _seed_assigned_lead,
    _seed_loan_application,
    _seed_telecaller,
    _telecaller_token,
)


def test_invalid_details():
    for change in [
        {"debts": [{}]},
        {"no_running_loans": False},
        {"pin": "100"},
        {"amount_requested": "-1"},
        {"mobile": "hidden"},
        {"employment": {**INFORMATION["employment"], "employer_months": 49}},
    ]:
        with pytest.raises(ValidationError):
            LoanInformation.model_validate({**INFORMATION, **change})
    for change in [
        {"bt_amount": "1"},
        {"kind": "bt_fresh"},
        {"direct_cheque": None},
        {"rate": 110},
        {"direct_amount": "0.001"},
    ]:
        with pytest.raises(ValidationError):
            Disbursement.model_validate({**DISBURSEMENT, **change})


def test_commission_prefers_final_and_preserves_fallback():
    args = dict(
        kind="percent",
        percent_bps=100,
        amount_paise=None,
        amount_sanctioned=Decimal("2000"),
        amount_requested=Decimal("3000"),
    )
    assert suggest_commission(**args, final_loan_amount=Decimal("1000.50")) == (
        1001,
        "final",
        100050,
    )
    assert suggest_commission(**args) == (2000, "sanctioned", 200000)


@pytest.mark.asyncio
async def test_private_information_and_closure(client: AsyncClient):
    auth, staff = await _seed_telecaller("loans")
    other, stranger = await _seed_telecaller("loans")
    lead = await _seed_assigned_lead("loans", staff)
    app = await _seed_loan_application(lead)
    url = f"/api/v1/telecaller/loan-applications/{app}"
    headers = {"Authorization": f"Bearer {_telecaller_token(auth, staff)}"}
    admin = {"Authorization": f"Bearer {await _admin_token(client)}"}
    denied = await client.patch(
        url,
        json={"information": INFORMATION},
        headers={"Authorization": f"Bearer {_telecaller_token(other, stranger)}"},
    )
    assert denied.status_code == 404
    assert (
        await client.patch(
            url.replace("telecaller", "admin"), json={"information": INFORMATION}, headers=admin
        )
    ).status_code == 422

    async def patch(**values):
        return await client.patch(url, headers=headers, json=values)

    assert (await patch(status="docs_collected")).status_code == 422
    assert (await patch(information={**INFORMATION, "dob": "2099-01-01"})).status_code == 422
    card = {"kind": "cc", "bank": "Test", "outstanding": "1000", "emi": "100"}
    info = {**INFORMATION, "no_running_loans": False, "debts": [card, card]}
    res = await patch(information=info)
    assert res.status_code == 200, res.text
    details = res.json()["details"]
    assert (
        Decimal(details["monthly_emi_total"]) == 200
        and Decimal(details["outstanding_total"]) == 2000
    )
    assert details["age"] >= 18
    broad = (await client.get("/api/v1/admin/loans", headers=admin)).json()["applications"]
    mine = next(item for item in broad if item["id"] == app)
    assert not mine["details"].get("information")
    narrow = await client.get(
        "/api/v1/admin/loans", params={"application_ref": mine["application_ref"]}, headers=admin
    )
    assert narrow.json()["applications"][0]["details"]["information"]["qualification"] == "Graduate"
    access = await client.get(f"/api/v1/telecaller/leads/{lead}", headers=headers)
    assert access.json()["loan_applications"][0]["details"]["age"] == details["age"]
    async with session.AsyncSessionLocal() as db:
        for role, who, line, visible in [
            ("telecaller", staff, "loans", True),
            ("telecaller", stranger, "loans", False),
            ("telecaller", staff, "real_estate", False),
            ("employee", staff, "loans", False),
            ("agent", "", "loans", False),
        ]:
            await _set_rls_context(
                db,
                user_uuid=auth,
                role=role,
                staff_profile_uuid=who,
                business_line=line,
                client_profile_uuid="",
                agent_profile_uuid="",
                platform_scope="false",
            )
            assert (
                bool(
                    await db.scalar(
                        select(LoanApplicationDetails.application_id).where(
                            LoanApplicationDetails.application_id == UUID(app)
                        )
                    )
                )
                == visible
            )
            await db.rollback()
    assert (await patch(status="sanctioned", amount_sanctioned="500000")).status_code == 200
    assert (await patch(information=info)).status_code == 422
    assert (await patch(status="disbursed")).status_code == 422
    mixed = {
        **DISBURSEMENT,
        "kind": "bt_fresh",
        "bt_amount": "10000",
        "direct_amount": "5000",
        "bt_cheque": "returned",
    }
    entries = [DISBURSEMENT, mixed]
    paid = await patch(status="disbursed", disbursements=entries)
    assert paid.status_code == 200, paid.text
    assert paid.json()["details"]["pending_confirmation"]
    assert (await patch(status="closed", final_loan_amount="495000")).status_code == 422
    assert (
        await client.patch(
            f"/api/v1/telecaller/leads/{lead}", json={"status": "closed"}, headers=headers
        )
    ).status_code == 409
    from app.services.commissions import DealNotEligible, create_commission

    async with session.AsyncSessionLocal() as db:
        with pytest.raises(DealNotEligible, match="Confirm the final"):
            await create_commission(
                db,
                deal_type="loan_application",
                deal_uuid=UUID(app),
                agreed_amount_paise=10000,
                notes=None,
                entered_by_uuid=UUID(auth),
                entered_by_role="admin",
            )
    assert (await patch(disbursements=[DISBURSEMENT])).status_code == 422
    assert (
        await patch(disbursements=[DISBURSEMENT, {**mixed, "bt_amount": "9000"}])
    ).status_code == 422
    replacement = [DISBURSEMENT, {**mixed, "bt_cheque": "deposited"}]
    assert (await patch(disbursements=replacement)).status_code == 200
    assert (await patch(status="closed")).status_code == 422
    assert (await patch(status="closed", final_loan_amount="500000")).status_code == 422
    res = await patch(status="closed", final_loan_amount="495000")
    assert res.status_code == 200, res.text
    assert Decimal(res.json()["details"]["final_loan_amount"]) == 495000
    assert (await patch(status="closed", final_loan_amount="495000")).status_code == 409
    async with session.AsyncSessionLocal() as db:
        stored = await db.get(LoanApplication, UUID(app))
        assert stored.final_loan_amount == Decimal("495000") and not stored.final_amount_pending


@pytest.mark.asyncio
async def test_deleting_client_clears_intake(client: AsyncClient):
    from conftest import full_registration, loan_application_payload

    from .auth.test_delete_account import _delete_me
    from .loan_information_support import with_information

    token, _ = await full_registration(client, lines=["loans"])
    headers = {"Authorization": f"Bearer {token}"}
    created = await client.post(
        "/api/v1/loans/applications",
        json=await loan_application_payload(client, token),
        headers=headers,
    )
    app = await with_information(created.json()["id"])
    read = await client.get(f"/api/v1/loans/applications/{app}", headers=headers)
    assert read.status_code == 200 and "details" not in read.json()
    assert (await _delete_me(client, token)).status_code in (200, 204)
    async with session.AsyncSessionLocal() as db:
        assert (await db.get(LoanApplicationDetails, UUID(app))).information is None
