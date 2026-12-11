"""A property deal from start to end for its Telecaller (round 5, item 5).

API: GET /api/v1/telecaller/property-deals/{deal} returns the listing, the
client's enquiries and site visits for that listing on the lead (with pickup
status and times), the stage timeline, quoted price and booking amount, the
caller's field tasks on the lead and the calls about the deal, its visits or
its enquiries. Another Telecaller, or the first one after reassignment, gets
the same 404 as a missing deal. No commission, payout, KYC or driver key is
serialized.

Database (migration f231a2b3c4df): ``property_deal_status_history`` is written
only by the deal trigger (create and real status changes, with the session's
role), is SELECT-only for ``api_user``, is readable by the lead's Telecaller,
a platform Admin and the holder's Team Manager, and the migration's backfill
rebuilds ordered milestones for older deals. ``telecaller_visit_pickups``
returns only status and times, only for the caller's own leads.

Requires: running Postgres + Redis (docker compose up -d).
"""

from __future__ import annotations

import importlib.util
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.security import create_access_token
from app.tests.contest_support import main_admin_identity, main_admin_token
from app.tests.test_admin_hierarchy_api import _sub_admin
from app.tests.test_staff_teams_api import seed_line_staff, seed_team
from app.tests.test_team_lead_applications import _telecaller_fields_denied
from conftest import unique_mobile

_NOW = datetime.now(UTC)
_DRIVER_NAME = "Suresh Driverkumar"
_DRIVER_MOBILE = "+919811122233"
_VEHICLE_REG = "TS09ZZ4321"
_PICKUP_ADDRESS = "Flat 4B, Secret Residency, Road 12"
_PICKUP_COLUMNS = [
    "visit_uuid",
    "pickup_status",
    "pickup_scheduled_at",
    "pickup_completed_at",
    "pickup_cancelled_at",
]


def _token(auth_uuid: uuid.UUID, staff_uuid: uuid.UUID, business_line: str = "real_estate") -> str:
    return create_access_token(
        {
            "sub": str(auth_uuid),
            "role": "telecaller",
            "business_line": business_line,
            "staff_profile_uuid": str(staff_uuid),
            "platform_scope": "false",
        }
    )


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _url(deal_id: uuid.UUID | str) -> str:
    return f"/api/v1/telecaller/property-deals/{deal_id}"


async def _as_role(
    sql: str,
    params: dict[str, Any] | None = None,
    *,
    role: str,
    auth_uuid: uuid.UUID | None = None,
    staff_uuid: uuid.UUID | None = None,
    business_line: str = "",
    platform_scope: str = "false",
) -> list[tuple]:
    """Run SQL as api_user with a real RLS context."""
    engine = create_async_engine(
        settings.DATABASE_URL.replace("pgbouncer:5432", "postgres:5432"),
        poolclass=NullPool,
        connect_args={
            "statement_cache_size": 0,
            "prepared_statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__asyncpg_{uuid.uuid4()}__",
        },
    )
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SET LOCAL ROLE api_user"))
            await conn.execute(
                text(
                    "SELECT set_config('app.auth_user_uuid', :auth, true),"
                    "set_config('app.role', :role, true),"
                    "set_config('app.business_line', :line, true),"
                    "set_config('app.client_profile_uuid', '', true),"
                    "set_config('app.agent_profile_uuid', '', true),"
                    "set_config('app.staff_profile_uuid', :staff, true),"
                    "set_config('app.platform_scope', :scope, true)"
                ),
                {
                    "auth": str(auth_uuid or uuid.uuid4()),
                    "role": role,
                    "line": business_line,
                    "staff": str(staff_uuid) if staff_uuid else "",
                    "scope": platform_scope,
                },
            )
            result = await conn.execute(text(sql), params or {})
            return list(result.fetchall()) if result.returns_rows else [(result.rowcount,)]
    finally:
        await engine.dispose()


async def _as_telecaller(
    auth_uuid: uuid.UUID, staff_uuid: uuid.UUID, sql: str, params: dict[str, Any]
) -> list[tuple]:
    return await _as_role(
        sql,
        params,
        role="telecaller",
        auth_uuid=auth_uuid,
        staff_uuid=staff_uuid,
        business_line="real_estate",
    )


def _migration() -> Any:
    path = (
        Path(__file__).resolve().parents[2]
        / "alembic"
        / "versions"
        / "f231a2b3c4df_property_deal_status_history.py"
    )
    spec = importlib.util.spec_from_file_location("property_deal_status_history", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _property(title: str, **extra: Any) -> Any:
    from app.models.property import Property

    return Property(
        business_line="real_estate",
        active=True,
        title=title,
        type="Apartment",
        location="Kondapur, Hyderabad",
        price_display="₹95 L",
        meta="3 bed · 1,650 sqft",
        category="apartments",
        city="Hyderabad",
        locality="Kondapur",
        pincode="500084",
        price_paise=95_000_000_0,
        bhk=3,
        area_sqft=1650,
        furnishing="semi",
        construction_status="ready",
        amenities=[],
        age_years=2,
        rera_number=f"RERA/TDD/{uuid.uuid4().hex[:8]}",
        details={},
        **extra,
    )


def _call(lead: Any, telecaller: uuid.UUID, minutes_ago: int, note: str, **link: Any) -> Any:
    from app.models.lead_activity import CallDisposition, InterestLevel, LeadActivity

    return LeadActivity(
        lead_uuid=lead.id,
        telecaller_staff_profile_uuid=telecaller,
        business_line="real_estate",
        disposition=CallDisposition.CONNECTED,
        interest_level=InterestLevel.HOT,
        notes=note,
        created_at=_NOW - timedelta(minutes=minutes_ago),
        **link,
    )


async def _client(db: Any) -> tuple[Any, Any]:
    from app.models.profile import ClientProfile, ProfileStatus
    from app.models.user import User

    user = User(
        first_name="Deal",
        last_name="Client",
        mobile=unique_mobile(),
        email=f"tdd_{uuid.uuid4().hex[:12]}@example.com",
        password_hash="x",
    )
    db.add(user)
    await db.flush()
    profile = ClientProfile(
        auth_user_uuid=user.id,
        business_line="real_estate",
        customer_code=f"TD{uuid.uuid4().hex[:8]}",
        status=ProfileStatus.ACTIVE,
    )
    db.add(profile)
    await db.flush()
    return user, profile


async def _seed_deal_world(telecaller: uuid.UUID) -> dict[str, uuid.UUID]:
    """A Real Estate lead held by ``telecaller`` with one deal on a listing,
    the client's enquiry and site visit (with a driver-staffed pickup) for that
    listing, an enquiry and visit for another listing, a field task, and calls
    about the deal, the visit, the enquiry, the other visit and nothing."""
    import app.db.session as session_mod
    from app.models.enquiry import Enquiry
    from app.models.lead import Lead, LeadOrigin, LeadStatus
    from app.models.property_deal import PropertyDeal
    from app.models.site_visit import SiteVisit, SiteVisitTimeSlot
    from app.models.task import Task, TaskStatus, TaskType
    from app.models.vehicle_arrangement import VehicleArrangement, VehicleArrangementStatus

    async with session_mod.AsyncSessionLocal() as db:
        user, client_profile = await _client(db)
        lead = Lead(
            name="Deal Lead",
            mobile=user.mobile,
            business_line="real_estate",
            status=LeadStatus.WORKING,
            origin=LeadOrigin.DIRECT,
            client_profile_uuid=client_profile.id,
            assigned_telecaller_profile_uuid=telecaller,
        )
        prop = _property("Skyline Heights", image="/images/skyline-cover.jpg")
        other = _property("Other Towers")
        db.add_all([lead, prop, other])
        await db.flush()

        def common(listing: Any) -> dict[str, Any]:
            return {
                "user_uuid": user.id,
                "lead_uuid": lead.id,
                "business_line": "real_estate",
                "property_ref": str(listing.id),
                "title": listing.title,
                "locality": "Kondapur",
                "city": "Hyderabad",
                "contact_name": "Deal Client",
                "contact_mobile": user.mobile,
            }

        enquiry = Enquiry(**common(prop), message="Is the clubhouse ready?")
        other_enquiry = Enquiry(**common(other), message="Other listing")
        visit = SiteVisit(
            **common(prop),
            preferred_date=date.today() + timedelta(days=1),
            preferred_time_slot=SiteVisitTimeSlot.MORNING,
        )
        other_visit = SiteVisit(
            **common(other),
            preferred_date=date.today() + timedelta(days=3),
            preferred_time_slot=SiteVisitTimeSlot.EVENING,
        )
        db.add_all([enquiry, other_enquiry, visit, other_visit])
        await db.flush()
        pickup_at = _NOW + timedelta(days=1)
        db.add_all(
            [
                VehicleArrangement(
                    site_visit_uuid=visit.id,
                    business_line="real_estate",
                    pickup_location=_PICKUP_ADDRESS,
                    pickup_at=pickup_at,
                    status=VehicleArrangementStatus.ASSIGNED,
                    vehicle_make_model="Swift Dzire",
                    vehicle_registration=_VEHICLE_REG,
                    driver_name=_DRIVER_NAME,
                    driver_mobile=_DRIVER_MOBILE,
                ),
                VehicleArrangement(
                    site_visit_uuid=other_visit.id,
                    business_line="real_estate",
                    pickup_location=_PICKUP_ADDRESS,
                    pickup_at=pickup_at + timedelta(days=2),
                ),
            ]
        )
        deal = PropertyDeal(
            lead_uuid=lead.id,
            client_profile_uuid=client_profile.id,
            property_id=prop.id,
            business_line="real_estate",
            site_visit_uuid=visit.id,
            price_quoted=Decimal("9500000"),
            booking_amount=Decimal("250000"),
        )
        task = Task(
            raised_by_staff_profile_uuid=telecaller,
            business_line="real_estate",
            task_type=TaskType.DOCUMENT_COLLECTION,
            lead_uuid=lead.id,
            status=TaskStatus.UNASSIGNED,
            notes="Collect the booking cheque copy",
        )
        db.add_all([deal, task])
        await db.flush()
        calls = [
            _call(lead, telecaller, 50, "About the enquiry", enquiry_uuid=enquiry.id),
            _call(lead, telecaller, 40, "About the visit", site_visit_uuid=visit.id),
            _call(lead, telecaller, 30, "About the deal", property_deal_uuid=deal.id),
            _call(lead, telecaller, 20, "About the other visit", site_visit_uuid=other_visit.id),
            _call(lead, telecaller, 10, "General follow-up"),
        ]
        db.add_all(calls)
        await db.commit()
        return {
            "lead": lead.id,
            "property": prop.id,
            "deal": deal.id,
            "enquiry": enquiry.id,
            "other_enquiry": other_enquiry.id,
            "visit": visit.id,
            "other_visit": other_visit.id,
            "task": task.id,
            "call_enquiry": calls[0].id,
            "call_visit": calls[1].id,
            "call_deal": calls[2].id,
        }


async def _set_deal_status(deal_id: uuid.UUID, status: str, reason: str | None = None) -> None:
    """A bypass-session status change (no RLS context, so no actor)."""
    import app.db.session as session_mod

    async with session_mod.AsyncSessionLocal() as db:
        await db.execute(
            text(
                "UPDATE property_deals SET status = CAST(:status AS property_deal_status), "
                "status_reason = :reason WHERE id = :deal"
            ),
            {"status": status, "reason": reason, "deal": deal_id},
        )
        await db.commit()


async def _history(deal_id: uuid.UUID) -> list[Any]:
    import app.db.session as session_mod

    async with session_mod.AsyncSessionLocal() as db:
        return list(
            (
                await db.execute(
                    text(
                        "SELECT h.from_status::text AS from_status, "
                        "h.to_status::text AS to_status, h.reason, h.actor_user_uuid, "
                        "h.actor_role, h.source, h.changed_at "
                        "FROM property_deal_status_history AS h WHERE h.deal_uuid = :deal "
                        "ORDER BY h.changed_at, h.to_status"
                    ),
                    {"deal": deal_id},
                )
            ).all()
        )


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in _keys(item)}
    if isinstance(value, list):
        return {key for item in value for key in _keys(item)}
    return set()


@pytest.mark.asyncio
async def test_assigned_telecaller_gets_the_full_deal_picture(client: AsyncClient) -> None:
    auth, rita = await seed_line_staff("telecaller", "real_estate", first_name="Rita")
    seeded = await _seed_deal_world(rita)
    await _set_deal_status(seeded["deal"], "site_visit_done")
    await _set_deal_status(seeded["deal"], "booked")

    response = await client.get(_url(seeded["deal"]), headers=_headers(_token(auth, rita)))
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    body = response.json()

    assert body["id"] == str(seeded["deal"])
    assert body["deal_ref"].startswith("RE-")
    assert body["lead_uuid"] == str(seeded["lead"])
    assert body["status"] == "booked"
    assert Decimal(body["price_quoted"]) == Decimal("9500000")
    assert Decimal(body["booking_amount"]) == Decimal("250000")

    listing = body["listing"]
    assert listing["id"] == str(seeded["property"])
    assert listing["title"] == "Skyline Heights"
    assert listing["location"] == "Kondapur, Hyderabad"
    assert listing["price_display"] == "₹95 L"
    assert (listing["bhk"], listing["area_sqft"], listing["type"]) == (3, 1650, "Apartment")
    assert listing["cover_image_url"] == "/images/skyline-cover.jpg"

    # Only this listing's enquiry and visit; the visit carries pickup status
    # and times, nothing about the driver.
    assert [e["id"] for e in body["enquiries"]] == [str(seeded["enquiry"])]
    assert body["enquiries"][0]["message"] == "Is the clubhouse ready?"
    [visit] = body["site_visits"]
    assert visit["id"] == str(seeded["visit"])
    assert visit["pickup"]["status"] == "assigned"
    assert set(visit["pickup"]) == {"status", "scheduled_at", "completed_at", "cancelled_at"}

    # Stage timeline, oldest first: the insert, then each change.
    assert [(s["from_status"], s["status"]) for s in body["timeline"]] == [
        (None, "new"),
        ("new", "site_visit_done"),
        ("site_visit_done", "booked"),
    ]
    assert {s["source"] for s in body["timeline"]} == {"live"}
    assert all(s["actor_role"] is None for s in body["timeline"])  # bypass-session writes

    [task] = body["tasks"]
    assert task["id"] == str(seeded["task"])
    assert task["notes"] == "Collect the booking cheque copy"
    assert "completed_at" in task

    # Calls about the deal, its visit or its enquiry, newest first.
    assert [a["id"] for a in body["activities"]] == [
        str(seeded["call_deal"]),
        str(seeded["call_visit"]),
        str(seeded["call_enquiry"]),
    ]
    assert body["activities"][0]["request"] == {"kind": "property_deal", "id": str(seeded["deal"])}

    # Never commission, payout, KYC, documents or driver/pickup PII.
    keys = {key.lower() for key in _keys(body)}
    for forbidden in (
        "commission",
        "payout",
        "kyc",
        "document",
        "driver",
        "vehicle",
        "pickup_location",
        "contact_name",
        "contact_mobile",
        "actor_user",
        "mobile",
    ):
        assert not [key for key in keys if forbidden in key], forbidden
    for secret in (_DRIVER_NAME, _DRIVER_MOBILE, _VEHICLE_REG, _PICKUP_ADDRESS):
        assert secret not in response.text


@pytest.mark.asyncio
async def test_other_telecaller_and_reassigned_holder_get_the_missing_deal_404(
    client: AsyncClient,
) -> None:
    auth, rita = await seed_line_staff("telecaller", "real_estate", first_name="Rita")
    other_auth, other = await seed_line_staff("telecaller", "real_estate", first_name="Omar")
    seeded = await _seed_deal_world(rita)

    missing = await client.get(_url(uuid.uuid4()), headers=_headers(_token(auth, rita)))
    assert missing.status_code == 404
    not_yours = await client.get(_url(seeded["deal"]), headers=_headers(_token(other_auth, other)))
    assert not_yours.status_code == 404
    assert not_yours.json() == missing.json() == {"detail": "Property deal not found."}

    import app.db.session as session_mod
    from app.models.lead import Lead

    async with session_mod.AsyncSessionLocal() as db:
        lead = await db.get(Lead, seeded["lead"])
        lead.assigned_telecaller_profile_uuid = other
        await db.commit()

    moved = await client.get(_url(seeded["deal"]), headers=_headers(_token(auth, rita)))
    assert moved.status_code == 404
    assert moved.json() == missing.json()
    # The new holder reads it, including the earlier stages.
    taken = await client.get(_url(seeded["deal"]), headers=_headers(_token(other_auth, other)))
    assert taken.status_code == 200, taken.text
    assert [s["status"] for s in taken.json()["timeline"]] == ["new"]
    # Calls stay with whoever logged them.
    assert taken.json()["activities"] == []

    # The history and pickups follow the holder at the database too.
    sql = "SELECT count(*) FROM property_deal_status_history WHERE deal_uuid = :deal"
    assert await _as_telecaller(auth, rita, sql, {"deal": seeded["deal"]}) == [(0,)]
    assert await _as_telecaller(other_auth, other, sql, {"deal": seeded["deal"]}) == [(1,)]


@pytest.mark.asyncio
async def test_trigger_records_create_and_each_status_change_with_the_actor_role(
    client: AsyncClient,
) -> None:
    auth, rita = await seed_line_staff("telecaller", "real_estate", first_name="Rita")
    headers = _headers(_token(auth, rita))
    seeded = await _seed_deal_world(rita)
    import app.db.session as session_mod

    async with session_mod.AsyncSessionLocal() as db:
        prop = _property("Created Through The API")
        db.add(prop)
        await db.commit()
        property_id = prop.id

    created = await client.post(
        f"/api/v1/telecaller/leads/{seeded['lead']}/property-deals",
        json={"property_id": str(property_id)},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    deal_id = uuid.UUID(created.json()["id"])
    [row] = await _history(deal_id)
    assert (row.from_status, row.to_status, row.source) == (None, "new", "live")
    assert (row.actor_user_uuid, row.actor_role) == (auth, "telecaller")

    moved = await client.patch(_url(deal_id), json={"status": "contacted"}, headers=headers)
    assert moved.status_code == 200, moved.text
    # A change that leaves the status alone writes nothing.
    noted = await client.patch(
        _url(deal_id), json={"status_reason": "Client travelling"}, headers=headers
    )
    assert noted.status_code == 200, noted.text
    await _set_deal_status(deal_id, "contacted", "Client travelling")
    assert [(r.from_status, r.to_status) for r in await _history(deal_id)] == [
        (None, "new"),
        ("new", "contacted"),
    ]

    admin_user, _ = await main_admin_identity()
    rejected = await client.patch(
        f"/api/v1/admin/property-deals/{deal_id}",
        json={"status": "rejected", "status_reason": "Budget mismatch"},
        headers=_headers(await main_admin_token()),
    )
    assert rejected.status_code == 200, rejected.text
    rows = await _history(deal_id)
    assert [(r.from_status, r.to_status, r.actor_role) for r in rows] == [
        (None, "new", "telecaller"),
        ("new", "contacted", "telecaller"),
        ("contacted", "rejected", "admin"),
    ]
    assert rows[2].actor_user_uuid == admin_user.id
    assert rows[2].reason == "Budget mismatch"

    detail = await client.get(_url(deal_id), headers=headers)
    assert detail.status_code == 200, detail.text
    timeline = detail.json()["timeline"]
    assert [(s["status"], s["actor_role"], s.get("reason")) for s in timeline] == [
        ("new", "telecaller", None),
        ("contacted", "telecaller", None),
        ("rejected", "admin", "Budget mismatch"),
    ]


@pytest.mark.asyncio
async def test_history_is_select_only_for_the_api_role() -> None:
    auth, rita = await seed_line_staff("telecaller", "real_estate", first_name="Rita")
    seeded = await _seed_deal_world(rita)
    params = {"deal": seeded["deal"]}
    assert await _as_telecaller(
        auth,
        rita,
        "SELECT count(*) FROM property_deal_status_history WHERE deal_uuid = :deal",
        params,
    ) == [(1,)]
    for sql in (
        "INSERT INTO property_deal_status_history (id, deal_uuid, business_line, to_status, "
        "source) VALUES (gen_random_uuid(), :deal, 'real_estate', 'closed', 'live')",
        "UPDATE property_deal_status_history SET reason = 'forged' WHERE deal_uuid = :deal",
        "DELETE FROM property_deal_status_history WHERE deal_uuid = :deal",
    ):
        with pytest.raises(DBAPIError, match="permission denied"):
            await _as_telecaller(auth, rita, sql, params)

    import app.db.session as session_mod

    async with session_mod.AsyncSessionLocal() as db:
        for function in (
            "record_property_deal_status_change()",
            "reject_property_deal_status_history_update()",
        ):
            assert not await db.scalar(
                text("SELECT has_function_privilege('api_user', :fn, 'EXECUTE')"),
                {"fn": function},
            ), function

    # Even the owner session cannot edit a recorded stage.
    async with session_mod.AsyncSessionLocal() as db:
        with pytest.raises(DBAPIError, match="append-only"):
            await db.execute(
                text(
                    "UPDATE property_deal_status_history SET reason = 'forged' "
                    "WHERE deal_uuid = :deal"
                ),
                params,
            )
        await db.rollback()
    [row] = await _history(seeded["deal"])
    assert row.reason is None


@pytest.mark.asyncio
async def test_team_manager_and_admin_read_history_per_policy(client: AsyncClient) -> None:
    _, manager_auth, manager, _ = await _sub_admin(client)
    _, outsider_auth, outsider, _ = await _sub_admin(client)
    auth, rita = await seed_line_staff("telecaller", "real_estate", first_name="Rita")
    _, omar = await seed_line_staff("telecaller", "real_estate", first_name="Omar")
    await seed_team(manager, [rita], business_line="real_estate")
    await seed_team(outsider, [omar], business_line="real_estate")
    seeded = await _seed_deal_world(rita)
    sql = "SELECT count(*) FROM property_deal_status_history WHERE deal_uuid = :deal"
    params = {"deal": seeded["deal"]}

    def as_manager(auth_uuid: uuid.UUID, profile: uuid.UUID) -> Any:
        return _as_role(
            sql,
            params,
            role="sub_admin",
            auth_uuid=auth_uuid,
            staff_uuid=profile,
            platform_scope="true",
        )

    assert await as_manager(manager_auth, manager) == [(1,)]
    assert await as_manager(outsider_auth, outsider) == [(0,)]
    # Borrowing the manager's profile id from another account reaches nothing.
    assert await as_manager(outsider_auth, manager) == [(0,)]

    admin_user, admin_profile = await main_admin_identity()
    assert await _as_role(
        sql,
        params,
        role="admin",
        auth_uuid=admin_user.id,
        staff_uuid=admin_profile.id,
        platform_scope="true",
    ) == [(1,)]
    # A line-scoped role outside these branches (an Officer) reads nothing.
    _, officer = await seed_line_staff("employee", "real_estate", first_name="Officer")
    assert await _as_role(
        sql, params, role="employee", staff_uuid=officer, business_line="real_estate"
    ) == [(0,)]


@pytest.mark.asyncio
async def test_backfill_rebuilds_ordered_milestones_for_an_older_deal() -> None:
    import app.db.session as session_mod
    from app.models.lead import Lead, LeadOrigin, LeadStatus
    from app.models.property_deal import PropertyDeal, PropertyDealStatus

    _, rita = await seed_line_staff("telecaller", "real_estate", first_name="Rita")
    opened = _NOW - timedelta(days=30)
    jumped = _NOW - timedelta(days=10)
    async with session_mod.AsyncSessionLocal() as db:
        user, client_profile = await _client(db)
        lead = Lead(
            name="Older Deal Lead",
            mobile=user.mobile,
            business_line="real_estate",
            status=LeadStatus.WORKING,
            origin=LeadOrigin.DIRECT,
            client_profile_uuid=client_profile.id,
            assigned_telecaller_profile_uuid=rita,
        )
        props = [_property(f"Backfill {index}") for index in range(3)]
        db.add_all([lead, *props])
        await db.flush()

        def deal(prop: Any, **fields: Any) -> PropertyDeal:
            return PropertyDeal(
                lead_uuid=lead.id,
                client_profile_uuid=client_profile.id,
                property_id=prop.id,
                business_line="real_estate",
                opened_at=opened,
                **fields,
            )

        # A forward jump stamps every passed stage at one moment.
        closed = deal(
            props[0],
            status=PropertyDealStatus.CLOSED,
            site_visit_done_at=jumped,
            booked_at=jumped,
            agreement_signed_at=jumped,
            closed_at=_NOW - timedelta(days=2),
        )
        rejected = deal(
            props[1],
            status=PropertyDealStatus.REJECTED,
            status_reason="Loan not approved",
            site_visit_done_at=jumped,
            closed_at=_NOW - timedelta(days=1),
        )
        on_hold = deal(
            props[2], status=PropertyDealStatus.ON_HOLD, status_reason="Waiting for bonus"
        )
        db.add_all([closed, rejected, on_hold])
        await db.commit()
        ids = [closed.id, rejected.id, on_hold.id]

        # Pretend these predate the trigger, then run the migration's backfill
        # narrowed to them.
        await db.execute(
            text("DELETE FROM property_deal_status_history WHERE deal_uuid = ANY(:ids)"),
            {"ids": ids},
        )
        id_list = ", ".join(f"'{deal_id}'" for deal_id in ids)
        backfill = _migration().BACKFILL_SQL.format(deal_filter=f"deal.id IN ({id_list})")
        await db.execute(text(backfill))
        await db.commit()
        # Idempotent: deals that already have history are skipped.
        await db.execute(text(backfill))
        await db.commit()

    def chain(rows: list[Any]) -> list[tuple]:
        return [(r.from_status, r.to_status) for r in rows]

    # _history orders by time then enum order, the stage order.
    closed_rows = await _history(closed.id)
    assert chain(closed_rows) == [
        (None, "new"),
        ("new", "site_visit_done"),
        ("site_visit_done", "booked"),
        ("booked", "agreement_signed"),
        ("agreement_signed", "closed"),
    ]
    assert {r.source for r in closed_rows} == {"backfill"}
    assert all(r.actor_user_uuid is None and r.actor_role is None for r in closed_rows)
    assert closed_rows[0].changed_at == opened

    rejected_rows = await _history(rejected.id)
    assert chain(rejected_rows) == [
        (None, "new"),
        ("new", "site_visit_done"),
        ("site_visit_done", "rejected"),
    ]
    assert [r.reason for r in rejected_rows] == [None, None, "Loan not approved"]
    # No timestamp for on hold, so only the opening is dated.
    assert chain(await _history(on_hold.id)) == [(None, "new")]


@pytest.mark.asyncio
async def test_pickup_function_returns_only_status_and_times_for_own_leads(
    client: AsyncClient,
) -> None:
    auth, rita = await seed_line_staff("telecaller", "real_estate", first_name="Rita")
    other_auth, other = await seed_line_staff("telecaller", "real_estate", first_name="Omar")
    mine = await _seed_deal_world(rita)
    theirs = await _seed_deal_world(other)
    sql = "SELECT * FROM telecaller_visit_pickups(CAST(:ids AS uuid[]))"
    params = {"ids": [str(mine["visit"]), str(mine["other_visit"]), str(theirs["visit"])]}

    engine_rows = await _as_telecaller(
        auth, rita, f"SELECT row_to_json(p)::text FROM ({sql}) AS p", params
    )
    import json

    rows = [json.loads(row[0]) for row in engine_rows]
    assert sorted(row["visit_uuid"] for row in rows) == sorted(
        [str(mine["visit"]), str(mine["other_visit"])]
    )
    assert all(list(row) == _PICKUP_COLUMNS for row in rows)
    by_visit = {row["visit_uuid"]: row for row in rows}
    assert by_visit[str(mine["visit"])]["pickup_status"] == "assigned"
    assert by_visit[str(mine["other_visit"])]["pickup_status"] == "requested"

    # Another Telecaller, a borrowed profile id, the wrong line or another role
    # gets nothing for these visits.
    own_ids = {"ids": [str(mine["visit"])]}
    assert await _as_telecaller(other_auth, other, sql, own_ids) == []
    assert await _as_telecaller(other_auth, rita, sql, own_ids) == []
    assert (
        await _as_role(
            sql, own_ids, role="telecaller", auth_uuid=auth, staff_uuid=rita, business_line="loans"
        )
        == []
    )
    assert (
        await _as_role(
            sql,
            own_ids,
            role="employee",
            auth_uuid=auth,
            staff_uuid=rita,
            business_line="real_estate",
        )
        == []
    )
    with pytest.raises(DBAPIError, match="at most 100"):
        await _as_telecaller(auth, rita, sql, {"ids": [str(uuid.uuid4()) for _ in range(101)]})

    # The definer stays confined: pinned search path, no PUBLIC execute.
    import app.db.session as session_mod

    async with session_mod.AsyncSessionLocal() as db:
        secdef, config, acl = (
            await db.execute(
                text(
                    "SELECT prosecdef, proconfig, proacl::text FROM pg_proc "
                    "WHERE oid = to_regprocedure('telecaller_visit_pickups(uuid[])')"
                )
            )
        ).one()
    assert secdef is True
    assert config == ["search_path=pg_catalog, public, pg_temp"]
    assert "{=X" not in acl and ",=X" not in acl


@pytest.mark.asyncio
async def test_hidden_fields_are_left_out_of_the_deal_and_every_stage(
    client: AsyncClient,
) -> None:
    auth, rita = await seed_line_staff("telecaller", "real_estate", first_name="Rita")
    seeded = await _seed_deal_world(rita)
    await _set_deal_status(seeded["deal"], "on_hold", "Waiting for bonus")
    headers = _headers(_token(auth, rita))

    async with _telecaller_fields_denied(
        ("property_deal", "booking_amount"), ("property_deal", "status_reason")
    ):
        body = (await client.get(_url(seeded["deal"]), headers=headers)).json()
        assert "booking_amount" not in body and "status_reason" not in body
        assert Decimal(body["price_quoted"]) == Decimal("9500000")
        assert all("reason" not in stage for stage in body["timeline"])
        assert "Waiting for bonus" not in str(body) and "250000" not in str(body)

    restored = (await client.get(_url(seeded["deal"]), headers=headers)).json()
    assert restored["status_reason"] == "Waiting for bonus"
    assert restored["timeline"][-1]["reason"] == "Waiting for bonus"


@pytest.mark.asyncio
async def test_withdrawn_listing_leaves_the_rest_of_the_deal_readable(client: AsyncClient) -> None:
    """An Admin can deactivate a listing; Telecallers no longer read it under
    RLS, so the deal opens without its listing instead of failing."""
    import app.db.session as session_mod

    auth, rita = await seed_line_staff("telecaller", "real_estate", first_name="Rita")
    seeded = await _seed_deal_world(rita)
    async with session_mod.AsyncSessionLocal() as db:
        await db.execute(
            text("UPDATE properties SET active = false WHERE id = :prop"),
            {"prop": seeded["property"]},
        )
        await db.commit()

    response = await client.get(_url(seeded["deal"]), headers=_headers(_token(auth, rita)))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["listing"] is None
    assert [v["id"] for v in body["site_visits"]] == [str(seeded["visit"])]
    assert [s["status"] for s in body["timeline"]] == ["new"]
