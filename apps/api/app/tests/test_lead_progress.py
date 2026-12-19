"""Derived lead progress (client feedback round 6, S10b).

The first half checks ``derive_progress`` against the client's table with
no database: every loan status with no call, each positive, neutral and
negative call, the no-loan fallback, later facts that end Not Converted and
the needs-review flag. The second half needs Postgres + Redis (docker compose
up -d): the facts query (calls by anyone, neutral attempts skipped, a fixed
number of queries), the two new call outcomes on the call-log endpoint, and
what each role's list returns.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import event

from app.models.lead import Lead, LeadStatus
from app.models.lead_activity import CallDisposition
from app.models.loan import LoanStatus
from app.services.lead_progress import (
    CallFact,
    LeadProgressResult,
    LoanFact,
    ProgressFacts,
    derive_progress,
    progress_facts,
)
from app.tests.contest_support import admin_token
from app.tests.test_admin_hierarchy_api import _headers
from app.tests.test_agent_api import _agent_token, _seed_agent
from app.tests.test_lead_lifecycle import _call, _set_application_status
from app.tests.test_loans_api import _client_profile_uuid
from app.tests.test_loans_api import _seed_loan_application as _seed_client_application
from app.tests.test_team_manager_api import _seed_lead, _telecaller_team
from app.tests.test_telecaller_api import (
    _seed_assigned_lead,
    _seed_loan_application,
    _seed_telecaller,
    _telecaller_token,
)
from conftest import full_registration

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
BEFORE = T0 - timedelta(hours=1)
AFTER = T0 + timedelta(hours=1)

# The client's table (requirements doc, decisions locked 2026-12-16).
LOAN_PROGRESS = {
    LoanStatus.NEW: "open",
    LoanStatus.ASSIGNED: "open",
    LoanStatus.CONTACTED: "open",
    LoanStatus.DOCS_COLLECTED: "under_process",
    LoanStatus.SUBMITTED_TO_BANK: "under_process",
    LoanStatus.UNDER_REVIEW: "under_process",
    LoanStatus.SANCTIONED: "under_process",
    LoanStatus.AGREEMENT_COLLECTED: "under_process",
    LoanStatus.AGREEMENT_SUBMITTED_TO_BANK: "under_process",
    LoanStatus.DISBURSED: "under_process",
    LoanStatus.ON_HOLD: "under_process",
    LoanStatus.CLOSED: "converted",
    LoanStatus.REJECTED: "not_converted",
}
POSITIVE = (CallDisposition.CONNECTED, CallDisposition.CALLBACK_REQUESTED)
NEGATIVE = (
    CallDisposition.NOT_INTERESTED,
    CallDisposition.WRONG_NUMBER,
    CallDisposition.NUMBER_NOT_EXIST,
)
NEUTRAL = (
    CallDisposition.NO_ANSWER,
    CallDisposition.BUSY,
    CallDisposition.SWITCHED_OFF,
    CallDisposition.NOT_CONNECTED,
)


def _lead(status: LeadStatus = LeadStatus.WORKING, **moments: datetime | None) -> Lead:
    return Lead(
        status=status,
        last_reassigned_at=moments.get("reassigned"),
        last_resubmitted_at=moments.get("resubmitted"),
        released_at=moments.get("released"),
    )


def _facts(
    loans: tuple[tuple[LoanStatus, datetime], ...] = (),
    decisive: tuple[CallDisposition, datetime] | None = None,
    last_call_at: datetime | None = None,
) -> ProgressFacts:
    return ProgressFacts(
        loans=tuple(LoanFact(status=s, stage_at=at) for s, at in loans),
        decisive_call=CallFact(disposition=decisive[0], at=decisive[1]) if decisive else None,
        last_call_at=last_call_at or (decisive[1] if decisive else None),
    )


def test_the_table_covers_every_loan_status_and_call_outcome() -> None:
    assert set(LOAN_PROGRESS) == set(LoanStatus)
    assert set(POSITIVE) | set(NEGATIVE) | set(NEUTRAL) == set(CallDisposition)


def test_staff_analytics_buckets_every_call_outcome() -> None:
    from app.services.staff_analytics import _CALL_GROUP

    assert set(_CALL_GROUP) == {d.value for d in CallDisposition}
    assert _CALL_GROUP["not_connected"] == "not_reached"
    assert _CALL_GROUP["number_not_exist"] == "lost"


@pytest.mark.parametrize("loan_status", list(LoanStatus))
def test_loan_status_without_a_call(loan_status: LoanStatus) -> None:
    result = derive_progress(_lead(), _facts(((loan_status, T0),)))
    assert result == LeadProgressResult(LOAN_PROGRESS[loan_status])


@pytest.mark.parametrize("loan_status", list(LoanStatus))
@pytest.mark.parametrize("call", POSITIVE)
def test_a_positive_call_never_changes_the_loan_progress(
    loan_status: LoanStatus, call: CallDisposition
) -> None:
    result = derive_progress(_lead(), _facts(((loan_status, T0),), (call, AFTER)))
    assert result == LeadProgressResult(LOAN_PROGRESS[loan_status])


@pytest.mark.parametrize("loan_status", list(LoanStatus))
@pytest.mark.parametrize("call", NEUTRAL)
def test_an_attempt_that_did_not_reach_the_person_changes_nothing(
    loan_status: LoanStatus, call: CallDisposition
) -> None:
    # Neutral outcomes are never the decisive call; only the last call time moves.
    facts = ProgressFacts(
        loans=(LoanFact(status=loan_status, stage_at=T0),),
        decisive_call=None,
        last_call_at=AFTER,
    )
    assert derive_progress(_lead(), facts) == LeadProgressResult(LOAN_PROGRESS[loan_status])


@pytest.mark.parametrize("loan_status", list(LoanStatus))
@pytest.mark.parametrize("call", NEGATIVE)
def test_a_negative_call_after_the_loan_stage(
    loan_status: LoanStatus, call: CallDisposition
) -> None:
    result = derive_progress(_lead(), _facts(((loan_status, T0),), (call, AFTER)))
    if loan_status in (LoanStatus.DISBURSED, LoanStatus.CLOSED):
        # Disbursed or closed: unchanged, flagged for the manager and Admin.
        assert result == LeadProgressResult(LOAN_PROGRESS[loan_status], needs_review=True)
    else:
        assert result == LeadProgressResult("not_converted")


@pytest.mark.parametrize("loan_status", [s for s in LoanStatus if s != LoanStatus.REJECTED])
@pytest.mark.parametrize("call", NEGATIVE)
def test_a_loan_stage_after_the_negative_call_brings_the_lead_back(
    loan_status: LoanStatus, call: CallDisposition
) -> None:
    result = derive_progress(_lead(), _facts(((loan_status, AFTER),), (call, T0)))
    assert result == LeadProgressResult(LOAN_PROGRESS[loan_status])


def test_a_hand_over_after_the_negative_call_brings_the_lead_back() -> None:
    facts = _facts(((LoanStatus.DOCS_COLLECTED, BEFORE),), (CallDisposition.NOT_INTERESTED, T0))
    assert derive_progress(_lead(), facts).progress == "not_converted"
    assert derive_progress(_lead(reassigned=AFTER), facts).progress == "under_process"
    assert derive_progress(_lead(resubmitted=AFTER), facts).progress == "under_process"


def test_the_most_advanced_application_governs() -> None:
    def progress(*loans: LoanStatus, call: CallDisposition | None = None) -> LeadProgressResult:
        return derive_progress(
            _lead(),
            _facts(tuple((s, T0) for s in loans), (call, AFTER) if call else None),
        )

    assert progress(LoanStatus.REJECTED, LoanStatus.CLOSED) == LeadProgressResult("converted")
    assert progress(LoanStatus.REJECTED, LoanStatus.NEW) == LeadProgressResult("open")
    assert progress(LoanStatus.NEW, LoanStatus.SANCTIONED) == LeadProgressResult("under_process")
    assert progress(LoanStatus.CLOSED, LoanStatus.DOCS_COLLECTED) == LeadProgressResult("converted")
    # A disbursed loan beside one in process: a negative call is reviewed.
    assert progress(
        LoanStatus.DOCS_COLLECTED, LoanStatus.DISBURSED, call=CallDisposition.WRONG_NUMBER
    ) == LeadProgressResult("under_process", needs_review=True)
    # A rejection after the call is not a fact that brings the lead back.
    facts = _facts(
        ((LoanStatus.DOCS_COLLECTED, BEFORE), (LoanStatus.REJECTED, AFTER)),
        (CallDisposition.NOT_INTERESTED, T0),
    )
    assert derive_progress(_lead(), facts) == LeadProgressResult("not_converted")


@pytest.mark.parametrize(
    ("lead", "facts", "expected"),
    [
        (_lead(LeadStatus.NEW), _facts(), "new"),
        (_lead(LeadStatus.RELEASED, released=T0), _facts(), "new"),
        (_lead(LeadStatus.NEW, resubmitted=T0), _facts(), "resubmitted"),
        (
            _lead(LeadStatus.NEW, resubmitted=BEFORE),
            _facts(decisive=(CallDisposition.CONNECTED, T0)),
            "new",
        ),
        (_lead(LeadStatus.ASSIGNED), _facts(), "assigned"),
        (_lead(LeadStatus.ASSIGNED, reassigned=T0), _facts(), "reassigned"),
        (
            _lead(LeadStatus.WORKING, reassigned=T0),
            _facts(last_call_at=BEFORE),
            "reassigned",
        ),
        (
            _lead(LeadStatus.WORKING, reassigned=BEFORE),
            _facts(last_call_at=T0),
            "open",
        ),
        (
            # A resubmission is named before the reassignment that follows it.
            _lead(LeadStatus.ASSIGNED, resubmitted=T0, reassigned=AFTER),
            _facts(),
            "resubmitted",
        ),
        (
            _lead(LeadStatus.ASSIGNED, released=T0),
            _facts(last_call_at=BEFORE),
            "assigned",
        ),
        (_lead(LeadStatus.WORKING), _facts(last_call_at=T0), "open"),
        (_lead(LeadStatus.WORKING), _facts(), "open"),
        (
            _lead(LeadStatus.WORKING),
            _facts(decisive=(CallDisposition.CALLBACK_REQUESTED, T0)),
            "open",
        ),
        (
            _lead(LeadStatus.WORKING),
            _facts(decisive=(CallDisposition.NUMBER_NOT_EXIST, T0)),
            "not_converted",
        ),
        (
            # Re-assigned after the negative call: a fresh attempt.
            _lead(LeadStatus.ASSIGNED, reassigned=AFTER),
            _facts(decisive=(CallDisposition.NOT_INTERESTED, T0)),
            "reassigned",
        ),
        (_lead(LeadStatus.CONVERTED), _facts(), "converted"),
        (_lead(LeadStatus.CLOSED), _facts(), "not_converted"),
        (
            _lead(LeadStatus.CLOSED),
            _facts(decisive=(CallDisposition.CONNECTED, T0)),
            "not_converted",
        ),
    ],
)
def test_without_a_loan_application_the_lead_status_decides(
    lead: Lead, facts: ProgressFacts, expected: str
) -> None:
    assert derive_progress(lead, facts) == LeadProgressResult(expected)


@pytest.mark.parametrize("call", NEGATIVE)
def test_a_converted_lead_without_a_loan_is_reviewed_after_a_negative_call(
    call: CallDisposition,
) -> None:
    result = derive_progress(_lead(LeadStatus.CONVERTED), _facts(decisive=(call, T0)))
    assert result == LeadProgressResult("converted", needs_review=True)


# --- Database: facts, call log and each role's view ----------------------------

_TC_LEADS = "/api/v1/telecaller/leads"


def _tc_headers(auth_uuid: str, staff_uuid: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_telecaller_token(auth_uuid, staff_uuid, 'loans')}"}


async def _lead_ref(lead_id: str | uuid.UUID) -> str:
    import app.db.session as session_mod

    async with session_mod.AsyncSessionLocal() as db:
        return (await db.get(Lead, uuid.UUID(str(lead_id)))).lead_ref


@pytest.mark.asyncio
async def test_facts_use_every_callers_latest_decisive_call(client: AsyncClient) -> None:
    auth_uuid, staff_uuid = await _seed_telecaller("loans")
    _, other_staff = await _seed_telecaller("loans")

    # A neutral attempt after a negative call keeps the negative one decisive.
    lost = await _seed_assigned_lead("loans", staff_uuid, status="working")
    await _call(lost, other_staff, "number_not_exist", minutes_ago=30)
    await _call(lost, staff_uuid, "not_connected", minutes_ago=5)
    # A later positive call ends Not Converted.
    back = await _seed_assigned_lead("loans", staff_uuid, status="working")
    await _call(back, staff_uuid, "not_interested", minutes_ago=30)
    await _call(back, staff_uuid, "callback_requested", minutes_ago=5)
    # A new application after the negative call brings the lead back.
    applied = await _seed_assigned_lead("loans", staff_uuid, status="working")
    await _call(applied, staff_uuid, "wrong_number", minutes_ago=30)
    await _seed_loan_application(applied)

    facts = await progress_facts([uuid.UUID(lost), uuid.UUID(back), uuid.UUID(applied)])
    assert facts[uuid.UUID(lost)].decisive_call.disposition == CallDisposition.NUMBER_NOT_EXIST
    assert facts[uuid.UUID(back)].decisive_call.disposition == CallDisposition.CALLBACK_REQUESTED

    headers = _tc_headers(auth_uuid, staff_uuid)
    listed = {row["id"]: row for row in (await client.get(_TC_LEADS, headers=headers)).json()}
    assert listed[lost]["lead_progress"] == "not_converted"
    assert listed[back]["lead_progress"] == "open"
    assert listed[applied]["lead_progress"] == "open"
    # The Telecaller's list carries the label only, never the review flag.
    assert "needs_review" not in listed[lost]


@pytest.mark.asyncio
async def test_facts_take_a_fixed_number_of_queries() -> None:
    import app.db.session as session_mod

    _, staff_uuid = await _seed_telecaller("loans")
    leads = []
    for _ in range(6):
        lead_id = await _seed_assigned_lead("loans", staff_uuid, status="working")
        await _seed_loan_application(lead_id)
        await _call(lead_id, staff_uuid, "connected", minutes_ago=3)
        await _call(lead_id, staff_uuid, "busy", minutes_ago=1)
        leads.append(uuid.UUID(lead_id))

    engine = session_mod.AsyncSessionLocal.kw["bind"].sync_engine
    statements: list[str] = []

    def count(conn, cursor, statement, parameters, context, executemany) -> None:  # noqa: ANN001
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", count)
    try:
        await progress_facts(leads[:1])
        one = len(statements)
        statements.clear()
        facts = await progress_facts(leads)
        six = len(statements)
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert one == six == 3
    assert all(len(facts[lead].loans) == 1 for lead in leads)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("disposition", "progress"),
    # Not connected never reached the person: the lead is just being worked.
    [("not_connected", "open"), ("number_not_exist", "not_converted")],
)
async def test_the_call_log_accepts_the_two_new_outcomes(
    client: AsyncClient, disposition: str, progress: str
) -> None:
    auth_uuid, staff_uuid = await _seed_telecaller("loans")
    headers = _tc_headers(auth_uuid, staff_uuid)
    lead_id = await _seed_assigned_lead("loans", staff_uuid, status="assigned")
    base = f"{_TC_LEADS}/{lead_id}"

    logged = await client.post(
        f"{base}/activities", json={"disposition": disposition}, headers=headers
    )
    assert logged.status_code == 201, logged.text
    assert logged.json()["disposition"] == disposition

    detail = (await client.get(base, headers=headers)).json()
    assert detail["last_disposition"] == disposition
    assert detail["lead_progress"] == progress

    unknown = await client.post(
        f"{base}/activities", json={"disposition": "voicemail"}, headers=headers
    )
    assert unknown.status_code == 422
    # Interest level stays only for connected calls.
    with_interest = await client.post(
        f"{base}/activities",
        json={"disposition": disposition, "interest_level": "warm"},
        headers=headers,
    )
    assert with_interest.status_code == 422


@pytest.mark.asyncio
async def test_team_manager_rows_show_progress_and_needs_review(client: AsyncClient) -> None:
    token, _, _, team_id, asha, _, _ = await _telecaller_team(client)
    reviewed = await _seed_lead(asha, status="working", name="Disbursed Lead")
    application_id = await _seed_loan_application(str(reviewed))
    await _set_application_status(application_id, "disbursed")
    await _call(reviewed, asha, "not_interested", minutes_ago=-1)
    lost = await _seed_lead(asha, status="working", calls=("wrong_number",), name="Lost Lead")

    res = await client.get(
        f"/api/v1/manager/teams/{team_id}/work", params={"scope": "all"}, headers=_headers(token)
    )
    assert res.status_code == 200, res.text
    rows = {row["id"]: row for row in res.json()["leads"]}
    assert rows[str(reviewed)]["lead_progress"] == "under_process"
    assert rows[str(reviewed)]["needs_review"] is True
    assert rows[str(lost)]["lead_progress"] == "not_converted"
    assert rows[str(lost)]["needs_review"] is False

    detail = await client.get(
        f"/api/v1/manager/teams/{team_id}/leads/{reviewed}", headers=_headers(token)
    )
    assert detail.json()["lead"]["needs_review"] is True


@pytest.mark.asyncio
async def test_admin_assignment_list_shows_progress_and_needs_review(
    client: AsyncClient,
) -> None:
    token, _ = await admin_token()
    _, staff_uuid = await _seed_telecaller("loans")
    lead_id = await _seed_assigned_lead("loans", staff_uuid, status="working")
    application_id = await _seed_loan_application(lead_id)
    await _set_application_status(application_id, "closed")
    await _call(lead_id, staff_uuid, "number_not_exist", minutes_ago=-1)

    res = await client.get(
        "/api/v1/admin/leads/assigned",
        params={"lead_ref": await _lead_ref(lead_id)},
        headers=_headers(token),
    )
    assert res.status_code == 200, res.text
    [row] = res.json()
    assert row["lead_progress"] == "converted"
    assert row["needs_review"] is True


@pytest.mark.asyncio
async def test_agent_sees_progress_and_review_flag_of_own_leads_only(
    client: AsyncClient,
) -> None:
    """User decision of 2026-12-18: the introducing Agent also gets the review
    flag. The call outcomes behind it stay in the lead history."""
    import app.db.session as session_mod
    from app.models.lead import LeadOrigin

    agent_auth, agent_profile = await _seed_agent("loans")
    _, staff_uuid = await _seed_telecaller("loans")

    async def agent_lead() -> str:
        lead_id = await _seed_assigned_lead("loans", staff_uuid, status="working")
        async with session_mod.AsyncSessionLocal() as db:
            lead = await db.get(Lead, uuid.UUID(lead_id))
            lead.origin = LeadOrigin.AGENT
            lead.origin_agent_profile_uuid = uuid.UUID(agent_profile)
            lead.expires_at = datetime.now(UTC) + timedelta(days=30)
            await db.commit()
        return lead_id

    lost = await agent_lead()
    await _call(lost, staff_uuid, "not_interested", minutes_ago=1)
    # A negative call after the loan closed: still converted, flagged for review.
    reviewed = await agent_lead()
    application_id = await _seed_loan_application(reviewed)
    await _set_application_status(application_id, "closed")
    await _call(reviewed, staff_uuid, "number_not_exist", minutes_ago=-1)
    headers = {"Authorization": f"Bearer {_agent_token(agent_auth, agent_profile)}"}

    listed = {
        row["id"]: row for row in (await client.get("/api/v1/agent/leads", headers=headers)).json()
    }
    assert (listed[lost]["lead_progress"], listed[lost]["needs_review"]) == (
        "not_converted",
        False,
    )
    assert (listed[reviewed]["lead_progress"], listed[reviewed]["needs_review"]) == (
        "converted",
        True,
    )
    # No call outcome on the list itself.
    for hidden in ("last_disposition", "last_interest_level", "activities"):
        assert hidden not in listed[reviewed]
    single = (await client.get(f"/api/v1/agent/leads/{reviewed}", headers=headers)).json()
    assert (single["lead_progress"], single["needs_review"]) == ("converted", True)

    # Another Agent never reaches the leads, label, flag or not.
    other_auth, other_profile = await _seed_agent("loans")
    other = {"Authorization": f"Bearer {_agent_token(other_auth, other_profile)}"}
    for lead_id in (lost, reviewed):
        url = f"/api/v1/agent/leads/{lead_id}"
        assert (await client.get(url, headers=other)).status_code == 404
    assert {lost, reviewed}.isdisjoint(
        row["id"] for row in (await client.get("/api/v1/agent/leads", headers=other)).json()
    )


@pytest.mark.asyncio
async def test_client_sees_the_label_of_own_applications_only(client: AsyncClient) -> None:
    import app.db.session as session_mod
    from app.models.loan import LoanApplication

    token, mobile = await full_registration(client, lines=["loans"])
    application_id = await _seed_client_application(await _client_profile_uuid(mobile))
    headers = {"Authorization": f"Bearer {token}"}

    listed = (await client.get("/api/v1/loans/applications", headers=headers)).json()
    [row] = [row for row in listed["applications"] if row["id"] == application_id]
    assert row["lead_progress"] == "under_process"  # submitted to bank

    async with session_mod.AsyncSessionLocal() as db:
        lead_id = (await db.get(LoanApplication, uuid.UUID(application_id))).lead_uuid
    _, staff_uuid = await _seed_telecaller("loans")
    await _call(lead_id, staff_uuid, "wrong_number", minutes_ago=-1)
    single = await client.get(f"/api/v1/loans/applications/{application_id}", headers=headers)
    assert single.status_code == 200
    assert single.json()["lead_progress"] == "not_converted"
    for hidden in ("needs_review", "last_disposition", "lead_uuid", "lead_id"):
        assert hidden not in single.json()

    # Another client neither reads the application nor its label.
    other_token, _ = await full_registration(client, lines=["loans"])
    other = {"Authorization": f"Bearer {other_token}"}
    missing = await client.get(f"/api/v1/loans/applications/{application_id}", headers=other)
    assert missing.status_code == 404
    other_list = (await client.get("/api/v1/loans/applications", headers=other)).json()
    assert other_list == {"applications": []}
