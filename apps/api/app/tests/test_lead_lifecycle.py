"""Lead lifecycle rules (client feedback round 5, items 11 and 12).

- Closed is final for everyone: no status change, call, task, property deal,
  loan or deal progress, manager note or Admin detail edit on a closed lead.
- A lead whose latest decisive call (by anyone) was negative (Not interested,
  Wrong number, Number does not exist) can't be converted; it can be closed
  as not converted. Round 6 S10b replaced the round-5 rule, which refused
  closing too: the tests that asserted it now assert the relaxed rule.
  Attempts that never reached the person (no answer, busy, switched off, not
  connected) don't count. Working stays allowed; converted -> closed is
  always allowed.
- Closing is refused while a loan application or property deal on the lead
  is still open, naming it.
- The Team Manager database function applies the same rules, and
  trg_leads_closed_is_final refuses any status change out of closed while
  status-free system updates (a client claiming a lead) still work.

Requires: running Postgres + Redis (docker compose up -d).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app.tests.test_admin_hierarchy_api import _headers
from app.tests.test_property_deal_progress_api import _seed_property
from app.tests.test_staff_teams_api import audit_actions
from app.tests.test_team_manager_api import _as_manager, _seed_lead, _telecaller_team
from app.tests.test_telecaller_api import (
    _seed_assigned_lead,
    _seed_loan_application,
    _seed_telecaller,
    _telecaller_token,
)
from conftest import full_registration, legacy_staff_token, unique_mobile

CLOSED = "This lead is closed. It can't be changed or reopened."


def _negative(label: str) -> str:
    return (
        f"The last decisive call was {label}. Before converting, log a connected call "
        "or a callback request."
    )


NOT_INTERESTED = _negative("Not interested")


def _tc_headers(auth_uuid: str, staff_uuid: str, line: str = "loans") -> dict[str, str]:
    return {"Authorization": f"Bearer {_telecaller_token(auth_uuid, staff_uuid, line)}"}


async def _call(
    lead_id: str | uuid.UUID,
    telecaller: str | uuid.UUID,
    disposition: str,
    *,
    minutes_ago: int,
    line: str = "loans",
) -> None:
    import app.db.session as session_mod
    from app.models.lead_activity import CallDisposition, InterestLevel, LeadActivity

    async with session_mod.AsyncSessionLocal() as db:
        db.add(
            LeadActivity(
                lead_uuid=uuid.UUID(str(lead_id)),
                telecaller_staff_profile_uuid=uuid.UUID(str(telecaller)),
                business_line=line,
                disposition=CallDisposition(disposition),
                interest_level=InterestLevel.WARM if disposition == "connected" else None,
                created_at=datetime.now(UTC) - timedelta(minutes=minutes_ago),
            )
        )
        await db.commit()


async def _lead_status(lead_id: str | uuid.UUID) -> str:
    import app.db.session as session_mod
    from app.models.lead import Lead

    async with session_mod.AsyncSessionLocal() as db:
        return (await db.get(Lead, uuid.UUID(str(lead_id)))).status.value


async def _set_application_status(application_id: str, status: str) -> str:
    """Set the status on the owner session; returns the LN- reference."""
    import app.db.session as session_mod
    from app.models.loan import LoanApplication, LoanStatus

    async with session_mod.AsyncSessionLocal() as db:
        application = await db.get(LoanApplication, uuid.UUID(application_id))
        application.status = LoanStatus(status)
        if status in {"rejected", "on_hold"}:
            application.status_reason = "Bank declined the file."
        await db.commit()
        return application.application_ref


async def _seed_deal(lead_id: str, status: str = "negotiation") -> tuple[str, str]:
    """A property deal on a real-estate lead. Returns (deal_id, RE- reference)."""
    import app.db.session as session_mod
    from app.models.profile import ClientProfile, ProfileStatus
    from app.models.property_deal import PropertyDeal, PropertyDealStatus
    from app.models.user import User

    property_id = await _seed_property()
    async with session_mod.AsyncSessionLocal() as db:
        user = User(
            first_name="Deal",
            last_name="Client",
            mobile=unique_mobile(),
            email=f"dc_{uuid.uuid4().hex[:12]}@example.com",
            password_hash="x",
        )
        db.add(user)
        await db.flush()
        profile = ClientProfile(
            auth_user_uuid=user.id,
            business_line="real_estate",
            customer_code=f"CL{uuid.uuid4().hex[:8]}",
            status=ProfileStatus.ACTIVE,
        )
        db.add(profile)
        await db.flush()
        deal = PropertyDeal(
            lead_uuid=uuid.UUID(lead_id),
            client_profile_uuid=profile.id,
            property_id=uuid.UUID(property_id),
            business_line="real_estate",
            status=PropertyDealStatus(status),
            status_reason="Buyer withdrew." if status in {"rejected", "on_hold"} else None,
        )
        db.add(deal)
        await db.commit()
        return str(deal.id), deal.deal_ref


async def _set_deal_status(deal_id: str, status: str) -> None:
    import app.db.session as session_mod
    from app.models.property_deal import PropertyDeal, PropertyDealStatus

    async with session_mod.AsyncSessionLocal() as db:
        deal = await db.get(PropertyDeal, uuid.UUID(deal_id))
        deal.status = PropertyDealStatus(status)
        deal.status_reason = "Buyer withdrew." if status in {"rejected", "on_hold"} else None
        await db.commit()


# --- Telecaller --------------------------------------------------------------


@pytest.mark.asyncio
async def test_closed_lead_cannot_be_reopened_or_worked_by_its_telecaller(
    client: AsyncClient,
) -> None:
    auth_uuid, staff_uuid = await _seed_telecaller("loans")
    headers = _tc_headers(auth_uuid, staff_uuid)
    lead_id = await _seed_assigned_lead("loans", staff_uuid, status="closed")
    base = f"/api/v1/telecaller/leads/{lead_id}"

    for target in ("working", "converted", "closed"):
        res = await client.patch(base, json={"status": target}, headers=headers)
        assert res.status_code == 409, (target, res.text)
        assert res.json()["detail"] == CLOSED
    call = await client.post(
        f"{base}/activities", json={"disposition": "callback_requested"}, headers=headers
    )
    assert call.status_code == 409, call.text
    assert call.json()["detail"] == CLOSED
    task = await client.post(f"{base}/tasks", json={"notes": "Collect payslips"}, headers=headers)
    assert task.status_code == 409, task.text
    assert task.json()["detail"] == CLOSED
    assert await _lead_status(lead_id) == "closed"

    detail = await client.get(base, headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["lifecycle"] == {"read_only": True, "status_choices": []}
    assert detail.json()["activities"] == []
    assert detail.json()["tasks"] == []


@pytest.mark.asyncio
async def test_closed_lead_refuses_loan_and_deal_progress_from_the_lead(
    client: AsyncClient,
) -> None:
    # A lead closed before these rules, with work still open on it.
    auth_uuid, staff_uuid = await _seed_telecaller("loans")
    headers = _tc_headers(auth_uuid, staff_uuid)
    lead_id = await _seed_assigned_lead("loans", staff_uuid, status="closed")
    application_id = await _seed_loan_application(lead_id)

    progress = await client.patch(
        f"/api/v1/telecaller/loan-applications/{application_id}",
        json={"status": "contacted"},
        headers=headers,
    )
    assert progress.status_code == 409, progress.text
    assert progress.json()["detail"] == CLOSED
    txn = await client.post(
        f"/api/v1/telecaller/loan-applications/{application_id}/txn-history",
        json={
            "bank_name": "HDFC",
            "amount": "500000",
            "interest_rate": "8.5",
            "txn_date": "2026-07-01",
        },
        headers=headers,
    )
    assert txn.status_code == 409, txn.text

    re_auth, re_staff = await _seed_telecaller("real_estate")
    re_headers = _tc_headers(re_auth, re_staff, "real_estate")
    re_lead = await _seed_assigned_lead("real_estate", re_staff, status="closed")
    deal_id, _ = await _seed_deal(re_lead)
    deal_progress = await client.patch(
        f"/api/v1/telecaller/property-deals/{deal_id}",
        json={"status": "booked"},
        headers=re_headers,
    )
    assert deal_progress.status_code == 409, deal_progress.text
    assert deal_progress.json()["detail"] == CLOSED
    new_deal = await client.post(
        f"/api/v1/telecaller/leads/{re_lead}/property-deals",
        json={"property_id": await _seed_property()},
        headers=re_headers,
    )
    assert new_deal.status_code == 409, new_deal.text
    assert new_deal.json()["detail"] == CLOSED


@pytest.mark.asyncio
async def test_not_interested_latest_call_blocks_convert_but_not_close(
    client: AsyncClient,
) -> None:
    auth_uuid, staff_uuid = await _seed_telecaller("loans")
    headers = _tc_headers(auth_uuid, staff_uuid)
    lead_id = await _seed_assigned_lead("loans", staff_uuid, status="assigned")
    base = f"/api/v1/telecaller/leads/{lead_id}"

    logged = await client.post(
        f"{base}/activities", json={"disposition": "not_interested"}, headers=headers
    )
    assert logged.status_code == 201, logged.text
    assert await _lead_status(lead_id) == "working"

    res = await client.patch(base, json={"status": "converted"}, headers=headers)
    assert res.status_code == 409, res.text
    assert res.json()["detail"] == NOT_INTERESTED
    assert await _lead_status(lead_id) == "working"

    detail = (await client.get(base, headers=headers)).json()
    assert detail["lifecycle"] == {
        "read_only": False,
        "status_choices": [
            {"status": "converted", "allowed": False, "reason": NOT_INTERESTED},
            {"status": "closed", "allowed": True, "reason": None},
        ],
    }
    assert detail["lead_progress"] == "not_converted"

    # Working stays allowed for follow-up (a no-op here), and a later call
    # that is not "Not interested" lifts the block.
    assert (
        await client.patch(base, json={"status": "working"}, headers=headers)
    ).status_code == 200
    await _call(lead_id, staff_uuid, "connected", minutes_ago=-1)
    converted = await client.patch(base, json={"status": "converted"}, headers=headers)
    assert converted.status_code == 200, converted.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("disposition", "label"),
    [
        ("not_interested", "Not interested"),
        ("wrong_number", "Wrong number"),
        ("number_not_exist", "Number does not exist"),
    ],
)
async def test_a_negative_call_lead_can_be_closed_as_not_converted(
    client: AsyncClient, disposition: str, label: str
) -> None:
    auth_uuid, staff_uuid = await _seed_telecaller("loans")
    headers = _tc_headers(auth_uuid, staff_uuid)
    lead_id = await _seed_assigned_lead("loans", staff_uuid, status="working")
    base = f"/api/v1/telecaller/leads/{lead_id}"
    logged = await client.post(
        f"{base}/activities", json={"disposition": disposition}, headers=headers
    )
    assert logged.status_code == 201, logged.text
    # An attempt that never reached the person does not lift the block.
    await _call(lead_id, staff_uuid, "not_connected", minutes_ago=-1)

    refused = await client.patch(base, json={"status": "converted"}, headers=headers)
    assert refused.status_code == 409
    assert refused.json()["detail"] == _negative(label)
    closed = await client.patch(base, json={"status": "closed"}, headers=headers)
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "closed"
    assert closed.json()["lead_progress"] == "not_converted"
    assert await _lead_status(lead_id) == "closed"


@pytest.mark.asyncio
async def test_only_the_newest_call_counts_whoever_logged_it(client: AsyncClient) -> None:
    auth_uuid, staff_uuid = await _seed_telecaller("loans")
    _, previous_staff = await _seed_telecaller("loans")
    headers = _tc_headers(auth_uuid, staff_uuid)

    # An older Not interested followed by a newer interested call: allowed.
    recovered = await _seed_assigned_lead("loans", staff_uuid, status="working")
    await _call(recovered, staff_uuid, "not_interested", minutes_ago=60)
    await _call(recovered, staff_uuid, "connected", minutes_ago=5)
    converted = await client.patch(
        f"/api/v1/telecaller/leads/{recovered}", json={"status": "converted"}, headers=headers
    )
    assert converted.status_code == 200, converted.text

    # The newest call was logged by the lead's previous Telecaller, whose
    # calls the current one cannot read: it still counts.
    handed_over = await _seed_assigned_lead("loans", staff_uuid, status="working")
    await _call(handed_over, staff_uuid, "connected", minutes_ago=60)
    await _call(handed_over, previous_staff, "not_interested", minutes_ago=5)
    refused = await client.patch(
        f"/api/v1/telecaller/leads/{handed_over}", json={"status": "converted"}, headers=headers
    )
    assert refused.status_code == 409
    assert refused.json()["detail"] == NOT_INTERESTED
    detail = await client.get(f"/api/v1/telecaller/leads/{handed_over}", headers=headers)
    assert len(detail.json()["activities"]) == 1  # own calls only, unchanged
    # The previous Telecaller's call also decides the derived progress.
    assert detail.json()["lead_progress"] == "not_converted"


@pytest.mark.asyncio
async def test_converted_lead_can_only_be_closed_even_after_not_interested(
    client: AsyncClient,
) -> None:
    auth_uuid, staff_uuid = await _seed_telecaller("loans")
    headers = _tc_headers(auth_uuid, staff_uuid)
    lead_id = await _seed_assigned_lead("loans", staff_uuid, status="converted")
    await _call(lead_id, staff_uuid, "not_interested", minutes_ago=1)
    base = f"/api/v1/telecaller/leads/{lead_id}"

    detail = (await client.get(base, headers=headers)).json()
    assert detail["lifecycle"]["status_choices"] == [
        {"status": "closed", "allowed": True, "reason": None}
    ]
    back = await client.patch(base, json={"status": "working"}, headers=headers)
    assert back.status_code == 409
    assert back.json()["detail"] == "A converted lead can only be closed."
    closed = await client.patch(base, json={"status": "closed"}, headers=headers)
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "closed"


@pytest.mark.asyncio
@pytest.mark.parametrize("finished", ["disbursed", "rejected", "closed"])
async def test_close_waits_for_open_loan_applications(client: AsyncClient, finished: str) -> None:
    auth_uuid, staff_uuid = await _seed_telecaller("loans")
    headers = _tc_headers(auth_uuid, staff_uuid)
    lead_id = await _seed_assigned_lead("loans", staff_uuid, status="converted")
    application_id = await _seed_loan_application(lead_id)
    ref = await _set_application_status(application_id, "on_hold")
    base = f"/api/v1/telecaller/leads/{lead_id}"
    blocked = f"{ref} is still in progress. Finish or close it first."

    refused = await client.patch(base, json={"status": "closed"}, headers=headers)
    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"] == blocked
    assert (await client.get(base, headers=headers)).json()["lifecycle"]["status_choices"] == [
        {"status": "closed", "allowed": False, "reason": blocked}
    ]
    assert await _lead_status(lead_id) == "converted"

    await _set_application_status(application_id, finished)
    closed = await client.patch(base, json={"status": "closed"}, headers=headers)
    assert closed.status_code == 200, closed.text


@pytest.mark.asyncio
async def test_close_waits_for_open_property_deals_but_not_enquiries(
    client: AsyncClient,
) -> None:
    auth_uuid, staff_uuid = await _seed_telecaller("real_estate")
    headers = _tc_headers(auth_uuid, staff_uuid, "real_estate")
    lead_id = await _seed_assigned_lead("real_estate", staff_uuid, status="working")
    first, first_ref = await _seed_deal(lead_id, "negotiation")
    second, second_ref = await _seed_deal(lead_id, "on_hold")
    base = f"/api/v1/telecaller/leads/{lead_id}"

    refused = await client.patch(base, json={"status": "closed"}, headers=headers)
    assert refused.status_code == 409
    assert refused.json()["detail"] == (
        f"{first_ref} and {second_ref} are still in progress. Finish or close them first."
    )
    # Converting is not blocked by open work.
    detail = (await client.get(base, headers=headers)).json()
    assert {c["status"]: c["allowed"] for c in detail["lifecycle"]["status_choices"]} == {
        "converted": True,
        "closed": False,
    }

    await _set_deal_status(first, "closed")
    await _set_deal_status(second, "rejected")
    # An open property enquiry on the lead does not block closing.
    import app.db.session as session_mod
    from app.models.enquiry import Enquiry

    async with session_mod.AsyncSessionLocal() as db:
        db.add(
            Enquiry(
                user_uuid=uuid.UUID(auth_uuid),
                business_line="real_estate",
                lead_uuid=uuid.UUID(lead_id),
                property_ref="TEST-REF",
                title="Test Apartment",
                locality="Test Locality",
                city="Test City",
                contact_name="Test Person",
                contact_mobile=unique_mobile(),
            )
        )
        await db.commit()
    closed = await client.patch(base, json={"status": "closed"}, headers=headers)
    assert closed.status_code == 200, closed.text


# --- Team Manager ------------------------------------------------------------


@pytest.mark.asyncio
async def test_manager_api_applies_the_same_rules(client: AsyncClient) -> None:
    token, _, _, team_id, asha, _, _ = await _telecaller_team(client)
    base = f"/api/v1/manager/teams/{team_id}/leads"

    not_interested = await _seed_lead(asha, status="assigned")
    await _call(not_interested, asha, "not_interested", minutes_ago=1)
    res = await client.patch(
        f"{base}/{not_interested}", headers=_headers(token), json={"status": "converted"}
    )
    assert res.status_code == 409, res.text
    assert res.json()["detail"] == NOT_INTERESTED
    working = await client.patch(
        f"{base}/{not_interested}", headers=_headers(token), json={"status": "working"}
    )
    assert working.status_code == 200, working.text
    # Round 6 S10b: closing as not converted is allowed.
    closed_cold = await client.patch(
        f"{base}/{not_interested}", headers=_headers(token), json={"status": "closed"}
    )
    assert closed_cold.status_code == 200, closed_cold.text
    assert await _lead_status(not_interested) == "closed"

    with_loan = await _seed_lead(asha, status="converted")
    application_id = await _seed_loan_application(str(with_loan))
    ref = await _set_application_status(application_id, "submitted_to_bank")
    refused = await client.patch(
        f"{base}/{with_loan}", headers=_headers(token), json={"status": "closed"}
    )
    assert refused.status_code == 409
    assert refused.json()["detail"] == f"{ref} is still in progress. Finish or close it first."

    row = (await client.get(f"{base}/{with_loan}", headers=_headers(token))).json()["lead"][
        "lifecycle"
    ]
    assert row == {
        "read_only": False,
        "status_choices": [
            {
                "status": "closed",
                "allowed": False,
                "reason": f"{ref} is still in progress. Finish or close it first.",
            }
        ],
    }

    closed = await _seed_lead(asha, status="closed")
    note = await client.post(
        f"{base}/{closed}/notes", headers=_headers(token), json={"body": "Call again"}
    )
    assert note.status_code == 409, note.text
    assert note.json()["detail"] == CLOSED
    assert "team_note_added" not in await audit_actions(closed)


@pytest.mark.asyncio
async def test_manager_database_function_enforces_the_rules(client: AsyncClient) -> None:
    _, manager_auth, manager, _, asha, _, _ = await _telecaller_team(client)
    set_status = "SELECT team_manager_set_lead_status(:id, :status)"

    converted = await _seed_lead(asha, status="converted")
    await _call(converted, asha, "not_interested", minutes_ago=1)
    assert await _as_manager(
        manager_auth, manager, set_status, {"id": converted, "status": "closed"}
    ) == [("converted",)]
    assert await _lead_status(converted) == "closed"
    with pytest.raises(DBAPIError, match="closed lead is final"):
        await _as_manager(manager_auth, manager, set_status, {"id": converted, "status": "working"})

    back = await _seed_lead(asha, status="converted")
    with pytest.raises(DBAPIError, match="unsupported lead status change"):
        await _as_manager(manager_auth, manager, set_status, {"id": back, "status": "working"})

    cold = await _seed_lead(asha, status="assigned")
    await _call(cold, asha, "connected", minutes_ago=30)
    await _call(cold, asha, "not_interested", minutes_ago=1)
    with pytest.raises(DBAPIError, match="latest decisive call was negative"):
        await _as_manager(manager_auth, manager, set_status, {"id": cold, "status": "converted"})
    assert await _as_manager(
        manager_auth, manager, set_status, {"id": cold, "status": "working"}
    ) == [("assigned",)]
    # Round 6 S10b: closing as not converted is allowed after a negative call.
    assert await _as_manager(
        manager_auth, manager, set_status, {"id": cold, "status": "closed"}
    ) == [("working",)]

    # The new negative outcome counts; a later attempt that never reached the
    # person does not lift it; a later positive call does.
    lost = await _seed_lead(asha, status="working")
    await _call(lost, asha, "number_not_exist", minutes_ago=5)
    await _call(lost, asha, "not_connected", minutes_ago=1)
    with pytest.raises(DBAPIError, match="latest decisive call was negative"):
        await _as_manager(manager_auth, manager, set_status, {"id": lost, "status": "converted"})
    await _call(lost, asha, "callback_requested", minutes_ago=0)
    assert await _as_manager(
        manager_auth, manager, set_status, {"id": lost, "status": "converted"}
    ) == [("working",)]

    warm = await _seed_lead(asha, status="working")
    await _call(warm, asha, "not_interested", minutes_ago=30)
    await _call(warm, asha, "connected", minutes_ago=1)
    application_id = await _seed_loan_application(str(warm))
    with pytest.raises(DBAPIError, match="still open"):
        await _as_manager(manager_auth, manager, set_status, {"id": warm, "status": "closed"})
    await _set_application_status(application_id, "disbursed")
    assert await _as_manager(
        manager_auth, manager, set_status, {"id": warm, "status": "closed"}
    ) == [("working",)]


# --- Admin, database backstop and system updates ------------------------------


@pytest.mark.asyncio
async def test_admin_cannot_edit_a_closed_lead(client: AsyncClient) -> None:
    import app.db.session as session_mod
    from app.models.user import User

    _, staff_uuid = await _seed_telecaller("loans")
    async with session_mod.AsyncSessionLocal() as db:
        admin = User(
            first_name="Test",
            last_name="Admin",
            mobile=unique_mobile(),
            email=f"ad_{uuid.uuid4().hex[:12]}@example.com",
            password_hash="x",
        )
        db.add(admin)
        await db.commit()
        admin_auth = str(admin.id)
    token = await legacy_staff_token(
        {"sub": admin_auth, "role": "admin", "business_line": "", "platform_scope": "true"}
    )
    headers = {"Authorization": f"Bearer {token}"}
    lead_id = await _seed_assigned_lead("loans", staff_uuid, status="closed")

    details = await client.get(f"/api/v1/admin/leads/{lead_id}/details", headers=headers)
    assert details.status_code == 200, details.text
    assert details.json()["editable_fields"] == []
    edit = await client.patch(
        f"/api/v1/admin/leads/{lead_id}/details",
        json={"name": "Corrected Name", "reason": "Verified with the client"},
        headers=headers,
    )
    assert edit.status_code == 409, edit.text
    assert edit.json()["detail"] == CLOSED

    open_lead = await _seed_assigned_lead("loans", staff_uuid, status="working")
    allowed = await client.patch(
        f"/api/v1/admin/leads/{open_lead}/details",
        json={"notes": "Prefers calls after 6 pm", "reason": "Verified with the client"},
        headers=headers,
    )
    assert allowed.status_code == 200, allowed.text


@pytest.mark.asyncio
async def test_database_refuses_any_status_change_out_of_closed() -> None:
    import app.db.session as session_mod
    from app.models.lead import Lead, LeadStatus

    _, staff_uuid = await _seed_telecaller("loans")
    lead_id = uuid.UUID(await _seed_assigned_lead("loans", staff_uuid, status="closed"))

    # Owner session: RLS does not apply, the trigger still does.
    for target in ("working", "released", "new"):
        async with session_mod.AsyncSessionLocal() as db:
            with pytest.raises(DBAPIError, match="closed lead is final"):
                await db.execute(
                    text("UPDATE leads SET status = CAST(:s AS lead_status) WHERE id = :id"),
                    {"s": target, "id": lead_id},
                )
    async with session_mod.AsyncSessionLocal() as db:
        # Status-free updates and closed -> closed stay allowed.
        await db.execute(
            update(Lead)
            .where(Lead.id == lead_id)
            .values(status=LeadStatus.CLOSED, name="Renamed by a system job")
        )
        await db.commit()
    assert await _lead_status(lead_id) == "closed"

    _, open_staff = await _seed_telecaller("loans")
    open_lead = uuid.UUID(await _seed_assigned_lead("loans", open_staff, status="working"))
    async with session_mod.AsyncSessionLocal() as db:
        await db.execute(
            update(Lead).where(Lead.id == open_lead).values(status=LeadStatus.CONVERTED)
        )
        await db.commit()
    assert await _lead_status(open_lead) == "converted"


@pytest.mark.asyncio
async def test_system_client_claim_still_updates_a_closed_lead(client: AsyncClient) -> None:
    import app.db.session as session_mod
    from app.models.lead import Lead, LeadOrigin, LeadStatus
    from app.services.leads import resolve_realestate_client_profile

    _, mobile = await full_registration(client, lines=["loans", "real_estate"])
    async with session_mod.AsyncSessionLocal() as db:
        lead = Lead(
            mobile=mobile,
            business_line="real_estate",
            status=LeadStatus.CLOSED,
            origin=LeadOrigin.DIRECT,
        )
        db.add(lead)
        await db.commit()
        lead_id = lead.id

    client_profile_uuid = await resolve_realestate_client_profile(mobile)
    assert client_profile_uuid is not None
    async with session_mod.AsyncSessionLocal() as db:
        claimed = await db.scalar(select(Lead).where(Lead.id == lead_id))
        assert claimed.client_profile_uuid == client_profile_uuid
        assert claimed.status == LeadStatus.CLOSED
