"""Team Manager lead details show the full request picture (round 5, item 13).

API: GET /api/v1/manager/teams/{team}/leads/{lead} returns the lead's loan
applications with transaction history, card/insurance requests, property
enquiries, site visits, property deals and field tasks through the
Telecaller's own mappers and field rules, plus every call by a team member
with the request it concerned. Another team's manager gets 404, a manager in
the other line reaches no rows, and an Employee-team manager who reaches the
lead only through a field task gets no transactions.

RLS (direct, as ``api_user``): migration f230a2b3c4de's
``loan_txn_history_team_manager_select`` and ``tasks_team_manager_lead_select``
answer only for the manager of the lead's current holder, SELECT only; moving
the lead to another team's Telecaller moves its transactions and field tasks
with it.

Requires: running Postgres + Redis (docker compose up -d).
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.tests.test_admin_hierarchy_api import _headers, _sub_admin
from app.tests.test_staff_teams_api import audit_actions, seed_line_staff, seed_team
from app.tests.test_team_manager_api import _as_manager
from conftest import unique_mobile

_NOW = datetime.now(UTC)


async def _client_profile(db: Any, business_line: str) -> tuple[Any, Any]:
    from app.models.profile import ClientProfile, ProfileStatus
    from app.models.user import User

    user = User(
        first_name="Picture",
        last_name="Client",
        mobile=unique_mobile(),
        email=f"tla_{uuid.uuid4().hex[:12]}@example.com",
        password_hash="x",
    )
    db.add(user)
    await db.flush()
    profile = ClientProfile(
        auth_user_uuid=user.id,
        business_line=business_line,
        customer_code=f"TL{uuid.uuid4().hex[:8]}",
        status=ProfileStatus.ACTIVE,
    )
    db.add(profile)
    await db.flush()
    return user, profile


def _call(
    lead: Any,
    caller: uuid.UUID,
    minutes_ago: int,
    *,
    business_line: str = "loans",
    note: str,
    **link: uuid.UUID,
) -> Any:
    from app.models.lead_activity import CallDisposition, InterestLevel, LeadActivity

    return LeadActivity(
        lead_uuid=lead.id,
        telecaller_staff_profile_uuid=caller,
        business_line=business_line,
        disposition=CallDisposition.CONNECTED,
        interest_level=InterestLevel.WARM,
        notes=note,
        created_at=_NOW - timedelta(minutes=minutes_ago),
        **link,
    )


async def _seed_loans_lead(
    telecaller: uuid.UUID,
    *,
    teammate: uuid.UUID,
    outsider: uuid.UUID,
    employee: uuid.UUID,
) -> dict[str, uuid.UUID]:
    """A Loans lead held by ``telecaller`` with one loan application (two
    transactions), one card request, a field task raised by the holder and
    one raised by ``outsider`` (an earlier holder), and calls by the holder, a
    teammate and the outsider."""
    import app.db.session as session_mod
    from app.models.lead import Lead, LeadOrigin, LeadStatus
    from app.models.loan import (
        Bank,
        FinancialServiceEnquiry,
        LoanApplication,
        LoanTxnHistory,
        LoanType,
    )
    from app.models.task import Task, TaskStatus, TaskType

    async with session_mod.AsyncSessionLocal() as db:
        _, client_profile = await _client_profile(db, "loans")
        lead = Lead(
            name="Picture Lead",
            mobile=unique_mobile(),
            business_line="loans",
            status=LeadStatus.WORKING,
            origin=LeadOrigin.DIRECT,
            client_profile_uuid=client_profile.id,
            assigned_telecaller_profile_uuid=telecaller,
        )
        loan_type = LoanType(name=f"tla_{uuid.uuid4().hex[:8]}", label="Home Loan")
        card = LoanType(
            name=f"tlc_{uuid.uuid4().hex[:8]}", label="Platinum Card", category="credit_card"
        )
        bank = Bank(name=f"Picture Bank {uuid.uuid4().hex[:8]}")
        db.add_all([lead, loan_type, card, bank])
        await db.flush()
        application = LoanApplication(
            lead_uuid=lead.id,
            client_profile_uuid=client_profile.id,
            business_line="loans",
            loan_type_id=loan_type.id,
            bank_id=bank.id,
            amount_requested=Decimal("750000"),
        )
        enquiry = FinancialServiceEnquiry(
            lead_uuid=lead.id,
            client_profile_uuid=client_profile.id,
            business_line="loans",
            product_id=card.id,
            product_category="credit_card",
            status="submitted",
            form_version=1,
            form_schema_snapshot={"sections": []},
        )
        db.add_all([application, enquiry])
        await db.flush()
        older_txn = LoanTxnHistory(
            loan_application_uuid=application.id,
            business_line="loans",
            entered_by_staff_profile_uuid=telecaller,
            bank_name="First Quote Bank",
            amount=Decimal("500000"),
            interest_rate=Decimal("8.500"),
            txn_date=date.today() - timedelta(days=3),
            created_at=_NOW - timedelta(hours=2),
        )
        newer_txn = LoanTxnHistory(
            loan_application_uuid=application.id,
            business_line="loans",
            entered_by_staff_profile_uuid=telecaller,
            bank_name="Second Quote Bank",
            amount=Decimal("600000"),
            interest_rate=Decimal("8.250"),
            txn_date=date.today() - timedelta(days=1),
            created_at=_NOW - timedelta(hours=1),
        )
        own_task = Task(
            raised_by_staff_profile_uuid=telecaller,
            assigned_employee_profile_uuid=employee,
            business_line="loans",
            task_type=TaskType.DOCUMENT_COLLECTION,
            lead_uuid=lead.id,
            status=TaskStatus.IN_PROGRESS,
            notes="Collect salary slips",
        )
        foreign_task = Task(
            raised_by_staff_profile_uuid=outsider,
            business_line="loans",
            task_type=TaskType.DOCUMENT_COLLECTION,
            lead_uuid=lead.id,
            status=TaskStatus.UNASSIGNED,
            notes="Raised before the lead moved",
        )
        calls = [
            _call(
                lead,
                telecaller,
                180,
                note="About the home loan",
                loan_application_uuid=application.id,
            ),
            _call(lead, teammate, 120, note="General follow-up by a teammate"),
            _call(lead, outsider, 60, note="Outside the team"),
            _call(
                lead,
                telecaller,
                30,
                note="About the card",
                financial_service_enquiry_uuid=enquiry.id,
            ),
        ]
        db.add_all([older_txn, newer_txn, own_task, foreign_task, *calls])
        await db.commit()
        return {
            "lead": lead.id,
            "application": application.id,
            "enquiry": enquiry.id,
            "older_txn": older_txn.id,
            "newer_txn": newer_txn.id,
            "own_task": own_task.id,
            "foreign_task": foreign_task.id,
            "call_application": calls[0].id,
            "call_teammate": calls[1].id,
            "call_outsider": calls[2].id,
            "call_enquiry": calls[3].id,
        }


async def _seed_real_estate_lead(telecaller: uuid.UUID) -> dict[str, uuid.UUID]:
    import app.db.session as session_mod
    from app.models.enquiry import Enquiry
    from app.models.lead import Lead, LeadOrigin, LeadStatus
    from app.models.property import Property
    from app.models.property_deal import PropertyDeal
    from app.models.site_visit import SiteVisit, SiteVisitTimeSlot

    async with session_mod.AsyncSessionLocal() as db:
        user, client_profile = await _client_profile(db, "real_estate")
        lead = Lead(
            name="Estate Lead",
            mobile=unique_mobile(),
            business_line="real_estate",
            status=LeadStatus.WORKING,
            origin=LeadOrigin.DIRECT,
            client_profile_uuid=client_profile.id,
            assigned_telecaller_profile_uuid=telecaller,
        )
        prop = Property(
            business_line="real_estate",
            active=True,
            title="Lakeview Residency",
            type="Apartment",
            location="Gachibowli, Hyderabad",
            price_display="₹80 L",
            meta="2 bed",
            category="apartments",
            city="Hyderabad",
            locality="Gachibowli",
            pincode="500032",
            price_paise=8_000_000_0,
            bhk=2,
            area_sqft=1100,
            furnishing="furnished",
            construction_status="ready",
            amenities=[],
            age_years=1,
            rera_number=f"RERA/TLA/{uuid.uuid4().hex[:8]}",
            details={},
        )
        db.add_all([lead, prop])
        await db.flush()
        common = {
            "user_uuid": user.id,
            "lead_uuid": lead.id,
            "business_line": "real_estate",
            "property_ref": str(prop.id),
            "title": "Lakeview Residency",
            "locality": "Gachibowli",
            "city": "Hyderabad",
            "contact_name": "Picture Client",
            "contact_mobile": user.mobile,
        }
        enquiry = Enquiry(**common, message="Is parking included?")
        visit = SiteVisit(
            **common,
            preferred_date=date.today() + timedelta(days=2),
            preferred_time_slot=SiteVisitTimeSlot.MORNING,
        )
        deal = PropertyDeal(
            lead_uuid=lead.id,
            client_profile_uuid=client_profile.id,
            property_id=prop.id,
            business_line="real_estate",
            price_quoted=Decimal("8000000"),
        )
        db.add_all([enquiry, visit, deal])
        await db.flush()
        call = _call(
            lead,
            telecaller,
            15,
            business_line="real_estate",
            note="About the deal",
            property_deal_uuid=deal.id,
        )
        db.add(call)
        await db.commit()
        return {
            "lead": lead.id,
            "enquiry": enquiry.id,
            "visit": visit.id,
            "deal": deal.id,
            "call": call.id,
        }


@asynccontextmanager
async def _telecaller_fields_denied(*keys: tuple[str, str]) -> AsyncIterator[None]:
    """Hide the given (entity, field) pairs from Telecallers, then restore."""
    import app.db.session as session_mod
    from app.models.field_visibility import (
        FieldTargetRole,
        FieldVisibilityConfig,
        FieldVisibilityMode,
    )

    def _where(entity: str, field_key: str) -> Any:
        return select(FieldVisibilityConfig).where(
            FieldVisibilityConfig.target_role == FieldTargetRole.TELECALLER,
            FieldVisibilityConfig.entity == entity,
            FieldVisibilityConfig.field_key == field_key,
        )

    previous: dict[tuple[str, str], Any] = {}
    async with session_mod.AsyncSessionLocal() as db:
        for entity, field_key in keys:
            row = await db.scalar(_where(entity, field_key))
            previous[(entity, field_key)] = row.mode if row else None
            if row is None:
                db.add(
                    FieldVisibilityConfig(
                        target_role=FieldTargetRole.TELECALLER,
                        entity=entity,
                        field_key=field_key,
                        mode=FieldVisibilityMode.DENY,
                    )
                )
            else:
                row.mode = FieldVisibilityMode.DENY
        await db.commit()
    try:
        yield
    finally:
        async with session_mod.AsyncSessionLocal() as db:
            for (entity, field_key), mode in previous.items():
                row = await db.scalar(_where(entity, field_key))
                if mode is None:
                    await db.delete(row)
                else:
                    row.mode = mode
            await db.commit()


async def _loans_team(client: AsyncClient) -> dict[str, Any]:
    token, manager_auth, manager, _ = await _sub_admin(client)
    _, asha = await seed_line_staff("telecaller", first_name="Asha")
    _, bala = await seed_line_staff("telecaller", first_name="Bala")
    _, outsider = await seed_line_staff("telecaller", first_name="Out")
    _, officer = await seed_line_staff("employee", first_name="Officer")
    team_id = await seed_team(manager, [asha, bala])
    seeded = await _seed_loans_lead(asha, teammate=bala, outsider=outsider, employee=officer)
    return {
        "token": token,
        "manager_auth": manager_auth,
        "manager": manager,
        "team": team_id,
        "asha": asha,
        "bala": bala,
        "outsider": outsider,
        **seeded,
    }


@pytest.mark.asyncio
async def test_manager_sees_applications_transactions_tasks_and_every_team_call(
    client: AsyncClient,
) -> None:
    ctx = await _loans_team(client)
    detail = await client.get(
        f"/api/v1/manager/teams/{ctx['team']}/leads/{ctx['lead']}",
        headers=_headers(ctx["token"]),
    )
    assert detail.status_code == 200, detail.text
    assert detail.headers["cache-control"] == "private, no-store"
    body = detail.json()

    [application] = body["loan_applications"]
    assert application["id"] == str(ctx["application"])
    assert application["application_ref"].startswith("LN-")
    assert application["loan_type_name"] == "Home Loan"
    assert application["bank_name"].startswith("Picture Bank")
    assert Decimal(application["amount_requested"]) == Decimal("750000")
    # Transaction history, newest first, through the manager's own RLS.
    assert [txn["id"] for txn in application["txns"]] == [
        str(ctx["newer_txn"]),
        str(ctx["older_txn"]),
    ]
    assert application["txns"][0]["bank_name"] == "Second Quote Bank"
    assert Decimal(application["txns"][0]["amount"]) == Decimal("600000")

    [enquiry] = body["financial_enquiries"]
    assert enquiry["id"] == str(ctx["enquiry"])
    assert enquiry["enquiry_ref"].startswith("CC-")
    assert enquiry["product_name"] == "Platinum Card"
    assert body["property_enquiries"] == []
    assert body["site_visits"] == []
    assert body["property_deals"] == []

    # Every field task on the lead the member holds, whoever raised it
    # (tasks_team_manager_lead_select follows the lead, not the raiser).
    tasks = {task["id"]: task for task in body["tasks"]}
    assert set(tasks) == {str(ctx["own_task"]), str(ctx["foreign_task"])}
    assert tasks[str(ctx["own_task"])]["status"] == "in_progress"
    assert tasks[str(ctx["own_task"])]["notes"] == "Collect salary slips"

    # Every call by a team member, newest first, each with its request and
    # caller; the outsider's call is not the team's to read.
    calls = body["activities"]
    assert [call["id"] for call in calls] == [
        str(ctx["call_enquiry"]),
        str(ctx["call_teammate"]),
        str(ctx["call_application"]),
    ]
    assert calls[0]["request"] == {"kind": "financial_enquiry", "id": str(ctx["enquiry"])}
    assert calls[1]["request"] is None
    assert calls[2]["request"] == {"kind": "loan_application", "id": str(ctx["application"])}
    assert [call["caller"]["first_name"] for call in calls] == ["Asha", "Bala", "Asha"]

    # Nothing the Telecaller's own lead page does not show.
    assert "commission" not in detail.text.lower()
    assert "document" not in {key for item in body["loan_applications"] for key in item}
    assert await audit_actions(ctx["lead"]) == ["team_lead_viewed"]


@pytest.mark.asyncio
async def test_real_estate_manager_sees_enquiries_visits_and_deals(client: AsyncClient) -> None:
    token, _, manager, _ = await _sub_admin(client)
    _, rita = await seed_line_staff("telecaller", "real_estate", first_name="Rita")
    team_id = await seed_team(manager, [rita], business_line="real_estate")
    seeded = await _seed_real_estate_lead(rita)

    detail = await client.get(
        f"/api/v1/manager/teams/{team_id}/leads/{seeded['lead']}", headers=_headers(token)
    )
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert [e["id"] for e in body["property_enquiries"]] == [str(seeded["enquiry"])]
    assert body["property_enquiries"][0]["message"] == "Is parking included?"
    assert [v["id"] for v in body["site_visits"]] == [str(seeded["visit"])]
    [deal] = body["property_deals"]
    assert deal["id"] == str(seeded["deal"])
    assert deal["deal_ref"].startswith("RE-")
    assert deal["property_title"] == "Lakeview Residency"
    assert Decimal(deal["price_quoted"]) == Decimal("8000000")
    assert body["loan_applications"] == []
    assert body["financial_enquiries"] == []
    [call] = body["activities"]
    assert call["request"] == {"kind": "property_deal", "id": str(seeded["deal"])}


@pytest.mark.asyncio
async def test_another_team_manager_gets_404_and_reaches_no_rows(client: AsyncClient) -> None:
    ctx = await _loans_team(client)
    other_token, other_auth, other_manager, _ = await _sub_admin(client)
    _, other_member = await seed_line_staff("telecaller", first_name="Other")
    other_team = await seed_team(other_manager, [other_member])

    for team_id in (other_team, ctx["team"]):
        refused = await client.get(
            f"/api/v1/manager/teams/{team_id}/leads/{ctx['lead']}",
            headers=_headers(other_token),
        )
        assert refused.status_code == 404
    assert await audit_actions(ctx["lead"]) == []

    ids = {"lead": ctx["lead"], "app": ctx["application"]}
    for sql in (
        "SELECT id FROM loan_applications WHERE lead_uuid = :lead",
        "SELECT id FROM loan_txn_history WHERE loan_application_uuid = :app",
        "SELECT id FROM tasks WHERE lead_uuid = :lead",
        "SELECT id FROM lead_activities WHERE lead_uuid = :lead",
    ):
        assert await _as_manager(other_auth, other_manager, sql, ids) == []


@pytest.mark.asyncio
async def test_other_line_manager_reaches_no_cross_line_rows(client: AsyncClient) -> None:
    loans_token, loans_auth, loans_manager, _ = await _sub_admin(client)
    estate_token, estate_auth, estate_manager, _ = await _sub_admin(client)
    _, dual = await seed_line_staff("telecaller", "both", first_name="Dual")
    _, teammate = await seed_line_staff("telecaller", first_name="Mate")
    _, outsider = await seed_line_staff("telecaller", first_name="Out")
    _, officer = await seed_line_staff("employee", first_name="Officer")
    loans_team = await seed_team(loans_manager, [dual, teammate])
    estate_team = await seed_team(estate_manager, [dual], business_line="real_estate")
    seeded = await _seed_loans_lead(dual, teammate=teammate, outsider=outsider, employee=officer)

    # The Real Estate team holds the same Telecaller, but not this Loans lead.
    refused = await client.get(
        f"/api/v1/manager/teams/{estate_team}/leads/{seeded['lead']}",
        headers=_headers(estate_token),
    )
    assert refused.status_code == 404
    ids = {"lead": seeded["lead"], "app": seeded["application"]}
    queries = (
        "SELECT id FROM leads WHERE id = :lead",
        "SELECT id FROM loan_applications WHERE lead_uuid = :lead",
        "SELECT id FROM financial_service_enquiries WHERE lead_uuid = :lead",
        "SELECT id FROM loan_txn_history WHERE loan_application_uuid = :app",
        "SELECT id FROM tasks WHERE lead_uuid = :lead",
        "SELECT id FROM lead_activities WHERE lead_uuid = :lead",
    )
    for sql in queries:
        assert await _as_manager(estate_auth, estate_manager, sql, ids) == [], sql

    # The Loans manager of the same Telecaller reaches all of it.
    allowed = await client.get(
        f"/api/v1/manager/teams/{loans_team}/leads/{seeded['lead']}",
        headers=_headers(loans_token),
    )
    assert allowed.status_code == 200, allowed.text
    assert len(allowed.json()["loan_applications"][0]["txns"]) == 2
    assert {task["id"] for task in allowed.json()["tasks"]} == {
        str(seeded["own_task"]),
        str(seeded["foreign_task"]),
    }
    for sql in queries:
        assert await _as_manager(loans_auth, loans_manager, sql, ids) != [], sql


@pytest.mark.asyncio
async def test_employee_team_manager_through_a_task_gets_no_transactions(
    client: AsyncClient,
) -> None:
    token, manager_auth, manager, _ = await _sub_admin(client)
    _, holder = await seed_line_staff("telecaller", first_name="Holder")
    _, teammate = await seed_line_staff("telecaller", first_name="Mate")
    _, outsider = await seed_line_staff("telecaller", first_name="Out")
    _, officer = await seed_line_staff("employee", first_name="Officer")
    team_id = await seed_team(manager, [officer], member_role="employee")
    seeded = await _seed_loans_lead(holder, teammate=teammate, outsider=outsider, employee=officer)
    ids = {"lead": seeded["lead"], "app": seeded["application"]}

    # Reach through the Officer's task: the lead and that task, nothing else.
    assert await _as_manager(
        manager_auth, manager, "SELECT id FROM leads WHERE id = :lead", ids
    ) == [(seeded["lead"],)]
    assert await _as_manager(
        manager_auth, manager, "SELECT id FROM tasks WHERE lead_uuid = :lead", ids
    ) == [(seeded["own_task"],)]
    for sql in (
        "SELECT id FROM loan_applications WHERE lead_uuid = :lead",
        "SELECT id FROM loan_txn_history WHERE loan_application_uuid = :app",
    ):
        assert await _as_manager(manager_auth, manager, sql, ids) == [], sql

    # No lead detail for an Employee team; the task detail and work row carry
    # no transaction data.
    lead_detail = await client.get(
        f"/api/v1/manager/teams/{team_id}/leads/{seeded['lead']}", headers=_headers(token)
    )
    assert lead_detail.status_code == 404
    task_detail = await client.get(
        f"/api/v1/manager/teams/{team_id}/tasks/{seeded['own_task']}", headers=_headers(token)
    )
    assert task_detail.status_code == 200, task_detail.text
    assert "txns" not in task_detail.text
    assert "loan_applications" not in task_detail.json()
    work = await client.get(f"/api/v1/manager/teams/{team_id}/work", headers=_headers(token))
    row = next(r for r in work.json()["tasks"] if r["id"] == str(seeded["own_task"]))
    assert row["signals"]["transactions"] is None


@pytest.mark.asyncio
async def test_fields_hidden_from_telecallers_are_hidden_from_the_manager(
    client: AsyncClient,
) -> None:
    ctx = await _loans_team(client)
    url = f"/api/v1/manager/teams/{ctx['team']}/leads/{ctx['lead']}"
    async with _telecaller_fields_denied(
        ("loan_application", "amount_requested"),
        ("loan_transaction", "amount"),
    ):
        body = (await client.get(url, headers=_headers(ctx["token"]))).json()
        [application] = body["loan_applications"]
        assert application["amount_requested"] is None
        assert all(txn["amount"] is None for txn in application["txns"])
        # Other fields still follow their own rules.
        assert application["txns"][0]["bank_name"] == "Second Quote Bank"
        assert "750000" not in str(body) and "600000" not in str(body)

    restored = (await client.get(url, headers=_headers(ctx["token"]))).json()
    assert Decimal(restored["loan_applications"][0]["amount_requested"]) == Decimal("750000")


@pytest.mark.asyncio
async def test_manager_txn_and_task_policies_are_select_only_and_reach_bound(
    client: AsyncClient,
) -> None:
    ctx = await _loans_team(client)
    manager_auth, manager = ctx["manager_auth"], ctx["manager"]
    ids = {"lead": ctx["lead"], "app": ctx["application"]}
    txn_sql = (
        "SELECT id FROM loan_txn_history WHERE loan_application_uuid = :app ORDER BY created_at"
    )
    task_sql = "SELECT id FROM tasks WHERE lead_uuid = :lead"
    both_tasks = {(ctx["own_task"],), (ctx["foreign_task"],)}

    assert await _as_manager(manager_auth, manager, txn_sql, ids) == [
        (ctx["older_txn"],),
        (ctx["newer_txn"],),
    ]
    assert set(await _as_manager(manager_auth, manager, task_sql, ids)) == both_tasks

    # A Sub Admin without the team, or borrowing the manager's profile id from
    # another account, reads nothing.
    _, stranger_auth, stranger, _ = await _sub_admin(client)
    assert await _as_manager(stranger_auth, stranger, txn_sql, ids) == []
    assert await _as_manager(stranger_auth, stranger, task_sql, ids) == []
    assert await _as_manager(uuid.uuid4(), manager, txn_sql, ids) == []
    assert await _as_manager(uuid.uuid4(), manager, task_sql, ids) == []

    # No write path: an insert fails the existing Telecaller-only check and a
    # task update matches nothing.
    with pytest.raises(DBAPIError, match="row-level security"):
        await _as_manager(
            manager_auth,
            manager,
            "INSERT INTO loan_txn_history (id, loan_application_uuid, business_line, "
            "bank_name, created_at) VALUES (gen_random_uuid(), :app, 'loans', 'Forged', now())",
            ids,
        )
    assert await _as_manager(
        manager_auth,
        manager,
        "UPDATE tasks SET due_at = now() + interval '1 day' WHERE lead_uuid = :lead",
        ids,
    ) == [(0,)]

    # Removing the holder from the team ends the transaction and task reach at once.
    import app.db.session as session_mod
    from app.models.staff_team import StaffTeamMember

    async with session_mod.AsyncSessionLocal() as db:
        await db.delete(await db.get(StaffTeamMember, (ctx["team"], ctx["asha"])))
        await db.commit()
    assert await _as_manager(manager_auth, manager, txn_sql, ids) == []
    assert await _as_manager(manager_auth, manager, task_sql, ids) == []


@pytest.mark.asyncio
async def test_reassigned_lead_takes_its_tasks_and_transactions_to_the_new_team(
    client: AsyncClient,
) -> None:
    ctx = await _loans_team(client)
    new_token, new_auth, new_manager, _ = await _sub_admin(client)
    _, carl = await seed_line_staff("telecaller", first_name="Carl")
    new_team = await seed_team(new_manager, [carl])
    ids = {"lead": ctx["lead"], "app": ctx["application"]}
    task_sql = "SELECT id FROM tasks WHERE lead_uuid = :lead"
    txn_sql = "SELECT id FROM loan_txn_history WHERE loan_application_uuid = :app"
    both_tasks = {(ctx["own_task"],), (ctx["foreign_task"],)}

    assert set(await _as_manager(ctx["manager_auth"], ctx["manager"], task_sql, ids)) == both_tasks
    assert await _as_manager(new_auth, new_manager, task_sql, ids) == []

    import app.db.session as session_mod
    from app.models.lead import Lead

    async with session_mod.AsyncSessionLocal() as db:
        lead = await db.get(Lead, ctx["lead"])
        lead.assigned_telecaller_profile_uuid = carl
        await db.commit()

    # The first manager loses the lead's tasks, including the one their own
    # member raised, and its transactions.
    for sql in (task_sql, txn_sql):
        assert await _as_manager(ctx["manager_auth"], ctx["manager"], sql, ids) == [], sql
    refused = await client.get(
        f"/api/v1/manager/teams/{ctx['team']}/leads/{ctx['lead']}",
        headers=_headers(ctx["token"]),
    )
    assert refused.status_code == 404

    # The new holder's manager reads them; earlier calls stay with the team
    # that logged them (lead_activities_team_manager_select).
    assert set(await _as_manager(new_auth, new_manager, task_sql, ids)) == both_tasks
    detail = await client.get(
        f"/api/v1/manager/teams/{new_team}/leads/{ctx['lead']}", headers=_headers(new_token)
    )
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert {task["id"] for task in body["tasks"]} == {
        str(ctx["own_task"]),
        str(ctx["foreign_task"]),
    }
    assert len(body["loan_applications"][0]["txns"]) == 2
    assert body["activities"] == []


@pytest.mark.asyncio
async def test_lead_holder_helper_is_a_confined_definer() -> None:
    """tasks_team_manager_lead_select reads the lead through a SECURITY
    DEFINER helper (an inline read of leads recurses with
    leads_team_manager_task_select); it must stay pinned and private."""
    import app.db.session as session_mod

    signature = "team_manager_reaches_lead_holder(uuid, text)"
    async with session_mod.AsyncSessionLocal() as db:
        secdef, config, acl = (
            await db.execute(
                text(
                    "SELECT prosecdef, proconfig, proacl::text FROM pg_proc "
                    "WHERE oid = to_regprocedure(:sig)"
                ),
                {"sig": signature},
            )
        ).one()
        can_run = await db.scalar(
            text("SELECT has_function_privilege('api_user', :sig, 'EXECUTE')"),
            {"sig": signature},
        )
        [policy] = (
            await db.execute(
                text(
                    "SELECT cmd, qual FROM pg_policies "
                    "WHERE tablename = 'tasks' AND policyname = 'tasks_team_manager_lead_select'"
                )
            )
        ).all()
    assert secdef is True
    assert config == ["search_path=pg_catalog, public, pg_temp"]
    # No PUBLIC grant ("=X/owner"); only the API role may call it.
    assert "{=X" not in acl and ",=X" not in acl
    assert can_run is True
    assert policy.cmd == "SELECT"
    assert "team_manager_reaches_lead_holder" in policy.qual
    assert "FROM leads" not in policy.qual
