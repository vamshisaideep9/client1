"""One active loan application per Client per loan type (client feedback
round 5, item 15).

A Client may apply for another loan while an earlier application is still
being processed, as long as it is a different loan type. A disbursed loan
counts as finished, so it frees its loan type; closed and rejected do too.
Every active application hangs off the Client's single live loans lead.

Requires: running Postgres + Redis (docker compose up -d).
"""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models.loan import LOAN_APPLICATION_ACTIVE_PER_TYPE_INDEX
from app.services import financial_products
from conftest import full_registration, loan_application_payload

from .loan_information_support import DISBURSEMENT, with_information
from .test_financial_service_catalogue import _answers
from .test_loan_progress_api import _active_bank_id, _admin_token

_DUPLICATE_PERSONAL = "You already have an active Personal Loan application in progress."


async def _overdraft_payload(client: AsyncClient, token: str) -> dict[str, object]:
    """A valid application for the seeded OD and DOD product, a second loan type."""
    response = await client.get(
        "/api/v1/loans/loan-types", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200, response.text
    product = next(item for item in response.json()["loan_types"] if item["name"] == "od-and-dod")
    return {
        "loan_type_id": product["id"],
        "form_version": product["form_version"],
        "answers": {**_answers(product["form_schema"]), "requested_amount": "300000"},
    }


async def _lead_snapshot(mobile: str) -> list[tuple]:
    """Every loans lead for the mobile with its workflow columns and audit trail size."""
    import app.db.session as _session_mod

    async with _session_mod.AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                text(
                    "SELECT l.id, l.status, l.assigned_telecaller_profile_uuid, l.product_id, "
                    "l.updated_at, (SELECT count(*) FROM audit_log a WHERE a.entity_uuid = l.id) "
                    "FROM leads l WHERE l.mobile = :m AND l.business_line = 'loans' "
                    "ORDER BY l.id"
                ),
                {"m": mobile},
            )
        ).fetchall()
    return [tuple(row) for row in rows]


async def _application_leads(application_ids: list[str]) -> set[uuid.UUID]:
    import app.db.session as _session_mod

    async with _session_mod.AsyncSessionLocal() as db:
        return set(
            (
                await db.execute(
                    text("SELECT lead_uuid FROM loan_applications WHERE id = ANY(:ids)"),
                    {"ids": [uuid.UUID(value) for value in application_ids]},
                )
            ).scalars()
        )


async def _create(client: AsyncClient, token: str, payload: dict[str, object]):
    return await client.post(
        "/api/v1/loans/applications",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )


@pytest.mark.asyncio
async def test_two_loan_types_can_be_active_together_on_one_lead(client: AsyncClient) -> None:
    token, mobile = await full_registration(client, lines=["loans"])
    personal = await loan_application_payload(client, token)
    overdraft = await _overdraft_payload(client, token)

    first = await _create(client, token, personal)
    assert first.status_code == 201, first.text
    second = await _create(client, token, overdraft)
    assert second.status_code == 201, second.text
    assert first.json()["status"] == second.json()["status"] == "new"

    listed = await client.get(
        "/api/v1/loans/applications", headers={"Authorization": f"Bearer {token}"}
    )
    assert {item["id"] for item in listed.json()["applications"]} == {
        first.json()["id"],
        second.json()["id"],
    }

    # Both applications hang off the Client's single live loans lead, which
    # keeps the first product it learned.
    leads = await _lead_snapshot(mobile)
    assert len(leads) == 1
    lead_id, _, _, product_id, _, _ = leads[0]
    assert await _application_leads([first.json()["id"], second.json()["id"]]) == {lead_id}
    assert str(product_id) == personal["loan_type_id"]


@pytest.mark.asyncio
async def test_same_type_while_active_is_409_without_lead_side_effects(
    client: AsyncClient, monkeypatch
) -> None:
    token, mobile = await full_registration(client, lines=["loans"])
    personal = await loan_application_payload(client, token)
    first = await _create(client, token, personal)
    assert first.status_code == 201, first.text
    before = await _lead_snapshot(mobile)

    resolved: list[object] = []
    original = financial_products.resolve_loans_lead

    async def _spy(*args, **kwargs):
        resolved.append((args, kwargs))
        return await original(*args, **kwargs)

    monkeypatch.setattr(financial_products, "resolve_loans_lead", _spy)
    duplicate = await _create(
        client,
        token,
        {**personal, "answers": {**personal["answers"], "requested_amount": "250000"}},
    )
    assert duplicate.status_code == 409, duplicate.text
    assert duplicate.json()["detail"] == _DUPLICATE_PERSONAL

    # Refused before the lead was resolved: no lead created, touched,
    # reassigned or audited.
    assert resolved == []
    assert await _lead_snapshot(mobile) == before

    # A different product still goes through the lead as usual.
    other = await _create(client, token, await _overdraft_payload(client, token))
    assert other.status_code == 201, other.text
    assert len(resolved) == 1


@pytest.mark.asyncio
async def test_same_type_allowed_after_the_first_is_disbursed(client: AsyncClient) -> None:
    token, _ = await full_registration(client, lines=["loans"])
    personal = await loan_application_payload(client, token)
    first = await _create(client, token, personal)
    assert first.status_code == 201, first.text
    admin_headers = {"Authorization": f"Bearer {await _admin_token(client)}"}

    await with_information(first.json()["id"])
    disbursed = await client.patch(
        f"/api/v1/admin/loan-applications/{first.json()['id']}",
        json={
            "status": "disbursed",
            "disbursements": [DISBURSEMENT],
            "amount_sanctioned": "500000",
            "bank_id": await _active_bank_id(),
        },
        headers=admin_headers,
    )
    assert disbursed.status_code == 200, disbursed.text

    second = await _create(client, token, personal)
    assert second.status_code == 201, second.text

    # A disbursed loan no longer holds the loan type, so it cannot come back
    # into progress while the newer application of that type is active.
    reopened = await client.patch(
        f"/api/v1/admin/loan-applications/{first.json()['id']}",
        json={"status": "on_hold", "status_reason": "Bank asked for a clarification"},
        headers=admin_headers,
    )
    assert reopened.status_code == 409, reopened.text
    assert "another active application for this loan type" in reopened.json()["detail"]
    detail = await client.get(
        f"/api/v1/loans/applications/{first.json()['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert detail.json()["status"] == "disbursed"

    # Once the newer one is finished, the disbursed one may go on hold again.
    rejected = await client.patch(
        f"/api/v1/admin/loan-applications/{second.json()['id']}",
        json={"status": "rejected", "status_reason": "Duplicate request"},
        headers=admin_headers,
    )
    assert rejected.status_code == 200, rejected.text
    reopened = await client.patch(
        f"/api/v1/admin/loan-applications/{first.json()['id']}",
        json={"status": "on_hold", "status_reason": "Bank asked for a clarification"},
        headers=admin_headers,
    )
    assert reopened.status_code == 200, reopened.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("finish", "reason"), [("closed", None), ("rejected", "Ineligible for this product")]
)
async def test_same_type_allowed_after_the_first_is_closed_or_rejected(
    client: AsyncClient, finish: str, reason: str | None
) -> None:
    token, _ = await full_registration(client, lines=["loans"])
    personal = await loan_application_payload(client, token)
    first = await _create(client, token, personal)
    assert first.status_code == 201, first.text
    blocked = await _create(client, token, personal)
    assert blocked.status_code == 409, blocked.text

    finished = await client.patch(
        f"/api/v1/admin/loan-applications/{first.json()['id']}",
        json={"status": finish, "status_reason": reason},
        headers={"Authorization": f"Bearer {await _admin_token(client)}"},
    )
    assert finished.status_code == 200, finished.text

    again = await _create(client, token, personal)
    assert again.status_code == 201, again.text


@pytest.mark.asyncio
async def test_other_integrity_errors_are_not_reported_as_an_active_application(
    client: AsyncClient, monkeypatch
) -> None:
    """Only the per-type index maps to the 409. A different integrity failure
    (here a lead id that does not exist, which the parent-line trigger and the
    leads foreign key reject) must surface as an error, never as "already
    active"."""
    token, _ = await full_registration(client, lines=["loans"])
    personal = await loan_application_payload(client, token)

    async def _missing_lead(*_args, **_kwargs) -> uuid.UUID:
        return uuid.uuid4()

    monkeypatch.setattr(financial_products, "resolve_loans_lead", _missing_lead)
    with pytest.raises(IntegrityError) as raised:
        await _create(client, token, personal)
    assert LOAN_APPLICATION_ACTIVE_PER_TYPE_INDEX not in str(raised.value)
