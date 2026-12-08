"""/api/v1/transactions — HTTP-layer behavior for the client role.

RLS isolation is covered in test_transactions_rls.py; this file covers the
endpoint contract: auth required, empty-list shape (the table ships empty in
production, no producers exist yet), and another client's rows stay
invisible. There is no create endpoint, so rows are seeded directly via the
superuser session (mirroring the future money-layer producer).

Requires: running Postgres + Redis (docker compose up -d).
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from conftest import full_registration


async def _seed_transaction(user_uuid: str) -> str:
    import uuid

    import app.db.session as _session_mod
    from app.models.transaction import Transaction, TransactionStatus, TransactionType

    async with _session_mod.AsyncSessionLocal() as db:
        txn = Transaction(
            user_uuid=uuid.UUID(user_uuid),
            business_line="loans",
            type=TransactionType.REFERRAL_BONUS,
            status=TransactionStatus.PAID,
            amount_paise=150_000,
            currency="INR",
            description="Referral payout for Rohit S.",
        )
        db.add(txn)
        await db.commit()
        return str(txn.id)


async def _auth_user_uuid(mobile: str) -> str:
    from sqlalchemy import text

    import app.db.session as _session_mod

    async with _session_mod.AsyncSessionLocal() as db:
        row = (
            await db.execute(text("SELECT id FROM auth_users WHERE mobile = :m"), {"m": mobile})
        ).fetchone()
        assert row is not None, f"no auth_user for {mobile}"
        return str(row[0])


@pytest.mark.asyncio
async def test_list_requires_auth(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/transactions")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_list_empty_for_new_client(client: AsyncClient) -> None:
    token, _ = await full_registration(client, lines=["loans"])
    resp = await client.get("/api/v1/transactions", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json() == {"transactions": []}


@pytest.mark.asyncio
async def test_seeded_transaction_appears_for_owner(client: AsyncClient) -> None:
    token, mobile = await full_registration(client, lines=["loans"])
    uid = await _auth_user_uuid(mobile)
    txn_id = await _seed_transaction(uid)

    resp = await client.get("/api/v1/transactions", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    transactions = resp.json()["transactions"]
    assert [t["id"] for t in transactions] == [txn_id]
    assert transactions[0]["amount_paise"] == 150_000
    assert transactions[0]["status"] == "paid"
    assert transactions[0]["type"] == "referral_bonus"


@pytest.mark.asyncio
async def test_other_client_cannot_see_transaction(client: AsyncClient) -> None:
    _, owner_mobile = await full_registration(client, lines=["loans"])
    owner_uid = await _auth_user_uuid(owner_mobile)
    await _seed_transaction(owner_uid)

    other_token, _ = await full_registration(client, lines=["loans"])
    resp = await client.get(
        "/api/v1/transactions", headers={"Authorization": f"Bearer {other_token}"}
    )
    assert resp.status_code == 200
    assert resp.json() == {"transactions": []}


@pytest.mark.asyncio
async def test_search_metrics_and_detail_stay_owner_scoped(client: AsyncClient) -> None:
    token, mobile = await full_registration(client, lines=["loans"])
    owner = await _auth_user_uuid(mobile)
    ids = {await _seed_transaction(owner), await _seed_transaction(owner)}
    other_token, other_mobile = await full_registration(client, lines=["loans"])
    other_id = await _seed_transaction(await _auth_user_uuid(other_mobile))
    headers = {"Authorization": f"Bearer {token}"}
    query = {
        "type": "referral_bonus",
        "q": "Referral payout",
        "min_amount_paise": 150_000,
        "limit": 1,
    }
    first = await client.get("/api/v1/transactions/search", headers=headers, params=query)
    second = await client.get(
        "/api/v1/transactions/search", headers=headers, params={**query, "offset": 1}
    )
    assert first.status_code == second.status_code == 200
    assert {first.json()["transactions"][0]["id"], second.json()["transactions"][0]["id"]} == ids
    assert first.json()["total"] == second.json()["total"] == 2
    assert first.json()["paid_amount_paise"] == 300_000
    assert first.json()["referral_count"] == 2
    # A replay that writes the same status and a rolled-back transition produce no new notice.
    from sqlalchemy import text

    from app.db import session as database

    async with database.AsyncSessionLocal() as db:
        params = {"txn": next(iter(ids))}
        await db.execute(text("UPDATE transactions SET status=status WHERE id=:txn"), params)
        await db.commit()
        await db.execute(text("UPDATE transactions SET status='failed' WHERE id=:txn"), params)
        await db.rollback()
    feed = (await client.get("/api/v1/notifications", headers=headers)).json()["notifications"]
    receipts = [row for row in feed if row["type"] == "transaction_updated"]
    assert {row["href"] for row in receipts} == {
        f"/dashboard/transactions?transaction={txn_id}" for txn_id in ids
    }
    assert len(receipts) == len(ids)
    assert all(f"TXN-{row['href'].split('=')[-1]}" in row["body"] for row in receipts)
    own_id = next(iter(ids))
    own = await client.get(f"/api/v1/transactions/{own_id}", headers=headers)
    assert own.status_code == 200
    assert own.headers["cache-control"] == "private, no-store"
    assert own.json()["display_id"] == f"TXN-{own_id}"
    assert own.json()["payment"] is None
    exact = await client.get(
        "/api/v1/transactions/search", headers=headers, params={"q": own.json()["display_id"]}
    )
    assert [row["id"] for row in exact.json()["transactions"]] == [own_id]
    for viewer, target in ((token, other_id), (other_token, own_id)):
        denied = await client.get(
            f"/api/v1/transactions/{target}", headers={"Authorization": f"Bearer {viewer}"}
        )
        assert denied.status_code == 404
    invalid = await client.get(
        "/api/v1/transactions/search",
        headers=headers,
        params={"date_from": "2026-11-20", "date_to": "2026-11-19"},
    )
    assert invalid.status_code == 422
