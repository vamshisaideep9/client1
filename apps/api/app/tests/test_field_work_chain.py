"""Field-work approval chain (round 6 S8, migration f238a2b3c4e6).

A Telecaller's field-work request waits for the Telecaller's Team Manager,
then for an Officers' Team Manager to pick an officer from their team, then
for the officer. These tests drive every transition through the API, the
refusals (wrong manager, a Telecaller or Officer acting, a non-member officer,
double decisions, assignment before approval), the skips (no Telecaller Team
Manager, no Officers' Team Manager), the scheduler's 24-hour fallback and
approval skip, completion visibility for all four people in the chain, and the
row-level visibility matrix as ``api_user``.

``isolated_active_employees`` switches every existing Officer off first, so
the Officers seeded here are the only Officer capacity and the only Officer
teams that can assign.

Requires: running Postgres + Redis (docker compose up -d).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text, update

from app.core.security import create_access_token
from app.tests.test_admin_hierarchy_api import _headers, _sub_admin
from app.tests.test_staff_teams_api import audit_actions, seed_line_staff, seed_team
from app.tests.test_team_manager_api import _as_manager, _seed_lead

pytestmark = pytest.mark.usefixtures("isolated_active_employees")


class _Recorder:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, **kwargs: Any) -> None:
        self.calls.append(kwargs)

    def to(self, user_uuid: uuid.UUID) -> list[dict[str, Any]]:
        return [call for call in self.calls if call["user_uuid"] == user_uuid]

    def titles(self, user_uuid: uuid.UUID) -> list[str]:
        return [call["title"] for call in self.to(user_uuid)]


@pytest.fixture
def notes(monkeypatch: pytest.MonkeyPatch) -> _Recorder:
    recorder = _Recorder()
    for module in ("app.services.field_work", "app.services.employee_assignment"):
        monkeypatch.setattr(f"{module}.emit_notification", recorder)
    return recorder


def _line_token(role: str, auth_uuid: uuid.UUID, profile: uuid.UUID) -> dict[str, str]:
    token = create_access_token(
        {
            "sub": str(auth_uuid),
            "role": role,
            "business_line": "loans",
            "staff_profile_uuid": str(profile),
            "platform_scope": "false",
        }
    )
    return {"Authorization": f"Bearer {token}"}


class Chain:
    """A Telecaller in a Team Manager's team, and an Officers' Team Manager
    with one active Officer, all on Loans."""

    tc_auth: uuid.UUID
    tc: uuid.UUID
    tc_manager_token: str
    tc_manager_auth: uuid.UUID
    tc_manager: uuid.UUID
    officer_auth: uuid.UUID
    officer: uuid.UUID
    officer_manager_token: str
    officer_manager_auth: uuid.UUID
    officer_manager: uuid.UUID
    lead: uuid.UUID

    @property
    def tc_headers(self) -> dict[str, str]:
        return _line_token("telecaller", self.tc_auth, self.tc)

    @property
    def officer_headers(self) -> dict[str, str]:
        return _line_token("employee", self.officer_auth, self.officer)

    @property
    def tc_manager_headers(self) -> dict[str, str]:
        return _headers(self.tc_manager_token)

    @property
    def officer_manager_headers(self) -> dict[str, str]:
        return _headers(self.officer_manager_token)


async def _chain(client: AsyncClient, *, tc_team: bool = True, officer_team: bool = True) -> Chain:
    chain = Chain()
    chain.tc_auth, chain.tc = await seed_line_staff("telecaller", first_name="Tara")
    chain.officer_auth, chain.officer = await seed_line_staff("employee", first_name="Omar")
    (
        chain.tc_manager_token,
        chain.tc_manager_auth,
        chain.tc_manager,
        _,
    ) = await _sub_admin(client)
    (
        chain.officer_manager_token,
        chain.officer_manager_auth,
        chain.officer_manager,
        _,
    ) = await _sub_admin(client)
    if tc_team:
        await seed_team(chain.tc_manager, [chain.tc], member_role="telecaller")
    if officer_team:
        await seed_team(chain.officer_manager, [chain.officer], member_role="employee")
    chain.lead = await _seed_lead(chain.tc, name="Chain Client")
    return chain


async def _raise(client: AsyncClient, chain: Chain) -> dict[str, Any]:
    res = await client.post(
        f"/api/v1/telecaller/leads/{chain.lead}/tasks",
        json={"notes": "Collect the last three salary slips."},
        headers=chain.tc_headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


async def _queue(client: AsyncClient, headers: dict[str, str]) -> dict[str, Any]:
    res = await client.get("/api/v1/manager/field-work", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def _ids(rows: list[dict[str, Any]]) -> list[str]:
    return [row["id"] for row in rows]


async def _task_row(task_id: str) -> Any:
    import app.db.session as session_mod
    from app.models.task import Task

    async with session_mod.AsyncSessionLocal() as db:
        return await db.get(Task, uuid.UUID(task_id))


@pytest.mark.asyncio
async def test_the_full_chain_from_request_to_completion(
    client: AsyncClient, notes: _Recorder
) -> None:
    chain = await _chain(client)
    task = await _raise(client, chain)
    task_id = task["id"]
    assert task["status"] == "awaiting_manager_approval"
    assert task["assigned_employee_profile_uuid"] is None
    assert task["field_work"]["approval"] == "pending"
    assert task["field_work"]["requested_by"]["name"] == "Tara Telecaller"
    assert notes.titles(chain.tc_manager_auth) == ["Field work needs your approval"]
    request_href = notes.to(chain.tc_manager_auth)[0]["href"]
    assert request_href == f"/dashboard/team?section=field-work&task={task_id}"

    # The Telecaller's manager has it to approve; the Officers' manager does not
    # see it yet.
    tc_queue = await _queue(client, chain.tc_manager_headers)
    assert _ids(tc_queue["approvals"]) == [task_id]
    assert tc_queue["approvals"][0]["can_review"] is True
    assert tc_queue["approvals"][0]["lead_ref"].startswith("LD-")
    officer_queue = await _queue(client, chain.officer_manager_headers)
    assert task_id not in _ids(officer_queue["assignments"] + officer_queue["recent"])
    hidden = await client.get(
        f"/api/v1/manager/field-work/{task_id}", headers=chain.officer_manager_headers
    )
    assert hidden.status_code == 404

    approved = await client.post(
        f"/api/v1/manager/field-work/{task_id}/approve", headers=chain.tc_manager_headers
    )
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["status"] == "awaiting_officer_assignment"
    assert body["timeline"]["approval"] == "approved"
    assert body["timeline"]["approval_decided_by"]["staff_code"]
    due = datetime.fromisoformat(body["timeline"]["assignment_due_at"])
    assert timedelta(hours=23, minutes=55) < due - datetime.now(UTC) <= timedelta(hours=24)
    assert notes.titles(chain.tc_auth) == ["Field work approved"]
    assert notes.titles(chain.officer_manager_auth) == ["Field work ready to assign"]

    officer_queue = await _queue(client, chain.officer_manager_headers)
    # Other tests' unassigned requests may wait in the same department.
    waiting = next(row for row in officer_queue["assignments"] if row["id"] == task_id)
    assert waiting["can_assign"] is True
    assert [o["staff_profile_uuid"] for o in officer_queue["officers"]] == [str(chain.officer)]

    assigned = await client.post(
        f"/api/v1/manager/field-work/{task_id}/assign",
        json={"officer_staff_profile_uuid": str(chain.officer)},
        headers=chain.officer_manager_headers,
    )
    assert assigned.status_code == 200, assigned.text
    timeline = assigned.json()["timeline"]
    assert assigned.json()["status"] == "assigned"
    assert timeline["assigned_to"]["name"] == "Omar Employee"
    assert timeline["assigned_by"]["staff_code"]
    assert timeline["assigned_automatically"] is False
    assert notes.titles(chain.officer_auth) == ["New field task assigned"]
    assert notes.to(chain.officer_auth)[0]["href"] == f"/dashboard/tasks/{task_id}"
    assert notes.titles(chain.tc_auth) == ["Field work approved", "Field work assigned"]

    # The officer works it exactly as before.
    for step in ("in_progress", "completed"):
        res = await client.patch(
            f"/api/v1/employee/tasks/{task_id}",
            json={"status": step},
            headers=chain.officer_headers,
        )
        assert res.status_code == 200, res.text
    assert notes.titles(chain.tc_auth)[-1] == "Field work completed"
    assert notes.to(chain.tc_auth)[-1]["href"] == f"/dashboard/leads/{chain.lead}"
    assert notes.titles(chain.tc_manager_auth)[-1] == "Field work completed"
    assert notes.titles(chain.officer_manager_auth)[-1] == "Field work completed"
    assert "Field work completed" not in notes.titles(chain.officer_auth)
    for call in notes.calls:
        assert "Chain Client" not in call["body"] and "salary" not in call["body"]

    # All four people read the completed request and its timeline.
    officer_read = await client.get(
        f"/api/v1/employee/tasks/{task_id}", headers=chain.officer_headers
    )
    assert officer_read.status_code == 200
    assert officer_read.json()["field_work"]["completed_at"] is not None
    assert officer_read.json()["field_work"]["approval_decided_by"]["name"]
    lead_read = await client.get(f"/api/v1/telecaller/leads/{chain.lead}", headers=chain.tc_headers)
    assert lead_read.status_code == 200
    tc_task = next(t for t in lead_read.json()["tasks"] if t["id"] == task_id)
    assert tc_task["status"] == "completed"
    assert tc_task["field_work"]["assigned_to"]["name"] == "Omar Employee"
    assert tc_task["field_work"]["completed_at"] is not None
    for headers in (chain.tc_manager_headers, chain.officer_manager_headers):
        read = await client.get(f"/api/v1/manager/field-work/{task_id}", headers=headers)
        assert read.status_code == 200, read.text
        assert read.json()["status"] == "completed"
        assert read.json()["timeline"]["requested_by"]["name"] == "Tara Telecaller"
        assert read.json()["timeline"]["assigned_to"]["name"] == "Omar Employee"
        assert task_id in _ids((await _queue(client, headers))["recent"])

    assert await audit_actions(uuid.UUID(task_id)) == [
        "field_work_requested",
        "field_work_approved",
        "field_work_assigned",
        "field_work_completed",
    ]


@pytest.mark.asyncio
async def test_a_rejection_needs_a_reason_and_ends_the_chain(
    client: AsyncClient, notes: _Recorder
) -> None:
    chain = await _chain(client)
    task_id = (await _raise(client, chain))["id"]
    url = f"/api/v1/manager/field-work/{task_id}/reject"

    for reason, message in (
        ("", "Give a reason for rejecting (at least 3 characters)."),
        (
            "Call +91 98765 43210 first",
            "Write the reason without phone numbers or email addresses.",
        ),
    ):
        res = await client.post(url, json={"reason": reason}, headers=chain.tc_manager_headers)
        assert res.status_code == 422, res.text
        assert res.json()["detail"] == [
            {"loc": ["body", "reason"], "msg": message, "type": "value_error"}
        ]
    assert (await _task_row(task_id)).status.value == "awaiting_manager_approval"

    rejected = await client.post(
        url,
        json={"reason": "  Client already submitted these documents.  "},
        headers=chain.tc_manager_headers,
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["timeline"]["rejection_reason"] == (
        "Client already submitted these documents."
    )
    assert notes.titles(chain.tc_auth) == ["Field work rejected"]
    assert "documents" not in notes.to(chain.tc_auth)[0]["body"]
    assert notes.to(chain.officer_manager_auth) == []

    lead_read = await client.get(f"/api/v1/telecaller/leads/{chain.lead}", headers=chain.tc_headers)
    tc_task = next(t for t in lead_read.json()["tasks"] if t["id"] == task_id)
    assert tc_task["status"] == "rejected"
    assert tc_task["field_work"]["approval"] == "rejected"
    assert tc_task["field_work"]["rejection_reason"] == "Client already submitted these documents."

    # Decided once: a second decision is refused and changes nothing.
    again = await client.post(
        f"/api/v1/manager/field-work/{task_id}/approve", headers=chain.tc_manager_headers
    )
    assert again.status_code == 409
    assert again.json()["detail"] == "This request was already rejected."
    assign = await client.post(
        f"/api/v1/manager/field-work/{task_id}/assign",
        json={"officer_staff_profile_uuid": str(chain.officer)},
        headers=chain.officer_manager_headers,
    )
    assert assign.status_code == 404
    assert await audit_actions(uuid.UUID(task_id)) == [
        "field_work_requested",
        "field_work_rejected",
    ]


@pytest.mark.asyncio
async def test_only_the_telecallers_manager_decides_and_only_once(
    client: AsyncClient, notes: _Recorder
) -> None:
    chain = await _chain(client)
    task_id = (await _raise(client, chain))["id"]
    approve = f"/api/v1/manager/field-work/{task_id}/approve"

    # Another Telecaller team's manager neither sees nor decides it.
    other_token, _, other_manager, _ = await _sub_admin(client)
    _, other_tc = await seed_line_staff("telecaller", first_name="Other")
    await seed_team(other_manager, [other_tc], member_role="telecaller")
    other = _headers(other_token)
    assert (await client.post(approve, headers=other)).status_code == 404
    detail = await client.get(f"/api/v1/manager/field-work/{task_id}", headers=other)
    assert detail.status_code == 404
    queue = await _queue(client, other)
    assert task_id not in _ids(queue["approvals"] + queue["recent"])

    # The Telecaller (their own request) and the Officer have no manager access.
    assert (await client.post(approve, headers=chain.tc_headers)).status_code == 403
    assert (await client.post(approve, headers=chain.officer_headers)).status_code == 403
    # The Officers' manager cannot assign before approval (they cannot see it).
    early = await client.post(
        f"/api/v1/manager/field-work/{task_id}/assign",
        json={"officer_staff_profile_uuid": str(chain.officer)},
        headers=chain.officer_manager_headers,
    )
    assert early.status_code == 404
    assert (await _task_row(task_id)).status.value == "awaiting_manager_approval"

    assert (await client.post(approve, headers=chain.tc_manager_headers)).status_code == 200
    double = await client.post(approve, headers=chain.tc_manager_headers)
    assert double.status_code == 409
    assert double.json()["detail"] == "This request was already approved."
    assert await audit_actions(uuid.UUID(task_id)) == [
        "field_work_requested",
        "field_work_approved",
    ]


@pytest.mark.asyncio
async def test_a_manager_of_both_teams_cannot_assign_before_approving(
    client: AsyncClient, notes: _Recorder
) -> None:
    chain = await _chain(client, officer_team=False)
    # The Telecaller's manager also runs the Officer team.
    await seed_team(chain.tc_manager, [chain.officer], member_role="employee")
    task_id = (await _raise(client, chain))["id"]
    assign = f"/api/v1/manager/field-work/{task_id}/assign"
    body = {"officer_staff_profile_uuid": str(chain.officer)}

    early = await client.post(assign, json=body, headers=chain.tc_manager_headers)
    assert early.status_code == 409
    assert early.json()["detail"] == "This request has not been approved yet."

    approved = await client.post(
        f"/api/v1/manager/field-work/{task_id}/approve", headers=chain.tc_manager_headers
    )
    assert approved.json()["can_assign"] is True
    assigned = await client.post(assign, json=body, headers=chain.tc_manager_headers)
    assert assigned.status_code == 200, assigned.text
    again = await client.post(assign, json=body, headers=chain.tc_manager_headers)
    assert again.status_code == 409
    assert again.json()["detail"] == "This request already has an officer."


@pytest.mark.asyncio
async def test_the_officers_manager_assigns_only_an_active_member_of_their_team(
    client: AsyncClient, notes: _Recorder
) -> None:
    chain = await _chain(client)
    _, stranger = await seed_line_staff("employee", first_name="Stranger")
    _, idle = await seed_line_staff("employee", first_name="Idle")
    task_id = (await _raise(client, chain))["id"]
    await client.post(
        f"/api/v1/manager/field-work/{task_id}/approve", headers=chain.tc_manager_headers
    )
    assign = f"/api/v1/manager/field-work/{task_id}/assign"

    import app.db.session as session_mod
    from app.models.profile import ProfileStatus, StaffProfile
    from app.models.staff_team import StaffTeam, StaffTeamMember

    async with session_mod.AsyncSessionLocal() as db:
        team_id = await db.scalar(
            select(StaffTeamMember.team_uuid).where(
                StaffTeamMember.staff_profile_uuid == chain.officer
            )
        )
        db.add(StaffTeamMember(team_uuid=team_id, staff_profile_uuid=idle, business_line="loans"))
        await db.execute(
            update(StaffProfile)
            .where(StaffProfile.id == idle)
            .values(status=ProfileStatus.INACTIVE)
        )
        team = await db.get(StaffTeam, team_id)
        assert team.manager_staff_profile_uuid == chain.officer_manager
        await db.commit()

    for officer in (stranger, idle, chain.tc):
        res = await client.post(
            assign,
            json={"officer_staff_profile_uuid": str(officer)},
            headers=chain.officer_manager_headers,
        )
        assert res.status_code == 422, res.text
        assert res.json()["detail"] == [
            {
                "loc": ["body", "officer_staff_profile_uuid"],
                "msg": "Choose an active officer from your team.",
                "type": "value_error",
            }
        ]
    assert (await _task_row(task_id)).assigned_employee_profile_uuid is None
    queue = await _queue(client, chain.officer_manager_headers)
    assert [o["staff_profile_uuid"] for o in queue["officers"]] == [str(chain.officer)]


@pytest.mark.asyncio
async def test_no_telecaller_manager_skips_approval(client: AsyncClient, notes: _Recorder) -> None:
    chain = await _chain(client, tc_team=False)
    task = await _raise(client, chain)
    assert task["status"] == "awaiting_officer_assignment"
    assert task["field_work"]["approval"] == "skipped"
    assert task["field_work"]["approval_decided_by"] is None
    assert task["field_work"]["assignment_due_at"] is not None
    assert notes.titles(chain.officer_manager_auth) == ["Field work ready to assign"]
    assert notes.to(chain.tc_manager_auth) == []
    assert task["id"] in _ids((await _queue(client, chain.officer_manager_headers))["assignments"])


@pytest.mark.asyncio
async def test_no_officers_manager_assigns_by_round_robin(
    client: AsyncClient, notes: _Recorder
) -> None:
    # Neither manager: the request goes straight to round-robin.
    chain = await _chain(client, tc_team=False, officer_team=False)
    task = await _raise(client, chain)
    assert task["status"] == "assigned"
    assert task["assigned_employee_profile_uuid"] == str(chain.officer)
    assert task["field_work"]["approval"] == "skipped"
    assert task["field_work"]["assigned_automatically"] is True
    assert task["field_work"]["assigned_by"] is None
    assert task["field_work"]["assigned_at"] is not None
    # The Telecaller sees it in the response; only the officer is told.
    assert notes.to(chain.tc_auth) == []
    assert notes.titles(chain.officer_auth) == ["New field task assigned"]

    # With a Telecaller manager but no Officers' manager, approval hands it
    # to round-robin.
    chain = await _chain(client, officer_team=False)
    task_id = (await _raise(client, chain))["id"]
    approved = await client.post(
        f"/api/v1/manager/field-work/{task_id}/approve", headers=chain.tc_manager_headers
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "assigned"
    assert approved.json()["timeline"]["assigned_automatically"] is True
    assert notes.titles(chain.tc_auth) == ["Field work approved", "Field work assigned"]


@pytest.mark.asyncio
async def test_the_scheduler_assigns_after_24_hours(client: AsyncClient, notes: _Recorder) -> None:
    import app.db.session as session_mod
    from app.models.audit_log import AuditLog
    from app.services.field_work import run_field_work_fallbacks

    chain = await _chain(client)
    task_id = (await _raise(client, chain))["id"]
    await client.post(
        f"/api/v1/manager/field-work/{task_id}/approve", headers=chain.tc_manager_headers
    )

    async with session_mod.AsyncSessionLocal() as session:
        early = await run_field_work_fallbacks(session, now=datetime.now(UTC) + timedelta(hours=23))
    assert (await _task_row(task_id)).status.value == "awaiting_officer_assignment"
    assert task_id not in [str(n.work_id) for n in early.officer_notices]

    async with session_mod.AsyncSessionLocal() as session:
        late = await run_field_work_fallbacks(session, now=datetime.now(UTC) + timedelta(hours=25))
    row = await _task_row(task_id)
    assert row.status.value == "assigned"
    assert row.assigned_employee_profile_uuid == chain.officer
    assert row.assigned_by_staff_profile_uuid is None
    assert row.assigned_at is not None
    notice = next(n for n in late.officer_notices if str(n.work_id) == task_id)
    assert notice.raiser_user_uuid == chain.tc_auth

    async with session_mod.AsyncSessionLocal() as db:
        detail = await db.scalar(
            select(AuditLog.detail).where(
                AuditLog.entity_uuid == uuid.UUID(task_id),
                AuditLog.action == "employee_work_assigned",
            )
        )
    assert detail["field_work_fallback"] == "assignment_deadline"
    assert detail["mode"] == "automatic"

    read = await client.get(
        f"/api/v1/manager/field-work/{task_id}", headers=chain.officer_manager_headers
    )
    assert read.json()["timeline"]["assigned_automatically"] is True
    # The officer manager can no longer assign it.
    late_assign = await client.post(
        f"/api/v1/manager/field-work/{task_id}/assign",
        json={"officer_staff_profile_uuid": str(chain.officer)},
        headers=chain.officer_manager_headers,
    )
    assert late_assign.status_code == 409


@pytest.mark.asyncio
async def test_the_scheduler_waits_when_no_officer_is_free(
    client: AsyncClient, notes: _Recorder
) -> None:
    import app.db.session as session_mod
    from app.models.profile import ProfileStatus, StaffProfile
    from app.services.field_work import run_field_work_fallbacks

    chain = await _chain(client)
    task_id = (await _raise(client, chain))["id"]
    await client.post(
        f"/api/v1/manager/field-work/{task_id}/approve", headers=chain.tc_manager_headers
    )
    async with session_mod.AsyncSessionLocal() as db:
        await db.execute(
            update(StaffProfile)
            .where(StaffProfile.id == chain.officer)
            .values(status=ProfileStatus.INACTIVE)
        )
        await db.commit()
    async with session_mod.AsyncSessionLocal() as session:
        await run_field_work_fallbacks(session, now=datetime.now(UTC) + timedelta(hours=25))
    row = await _task_row(task_id)
    assert row.status.value == "awaiting_officer_assignment"
    assert row.assigned_employee_profile_uuid is None


@pytest.mark.asyncio
async def test_the_scheduler_skips_approval_when_the_manager_is_gone(
    client: AsyncClient, notes: _Recorder
) -> None:
    import app.db.session as session_mod
    from app.models.staff_team import StaffTeam
    from app.services.field_work import notify_field_work_notices, run_field_work_fallbacks

    chain = await _chain(client)
    task_id = (await _raise(client, chain))["id"]
    async with session_mod.AsyncSessionLocal() as db:
        await db.execute(
            update(StaffTeam)
            .where(StaffTeam.manager_staff_profile_uuid == chain.tc_manager)
            .values(archived_at=datetime.now(UTC))
        )
        await db.commit()

    async with session_mod.AsyncSessionLocal() as session:
        result = await run_field_work_fallbacks(session)
    assert result.skipped >= 1
    row = await _task_row(task_id)
    assert row.status.value == "awaiting_officer_assignment"
    assert row.manager_decision == "skipped"
    assert row.manager_decided_by_staff_profile_uuid is None
    await notify_field_work_notices(result.manager_notices)
    assert notes.titles(chain.officer_manager_auth) == ["Field work ready to assign"]
    assert await audit_actions(uuid.UUID(task_id)) == [
        "field_work_requested",
        "field_work_approval_skipped",
    ]


@pytest.mark.asyncio
async def test_a_product_specialist_team_gets_the_request(
    client: AsyncClient, notes: _Recorder
) -> None:
    import app.db.session as session_mod
    from app.models.lead import Lead
    from app.models.loan import LoanType
    from app.models.profile import StaffProfile

    chain = await _chain(client)
    async with session_mod.AsyncSessionLocal() as db:
        product = LoanType(name=f"fw_{uuid.uuid4().hex[:8]}", label="Field Work Loan")
        db.add(product)
        await db.flush()
        (await db.get(Lead, chain.lead)).product_id = product.id
        await db.commit()
        product_id = product.id
    specialist_auth, specialist = await seed_line_staff("employee", first_name="Spec")
    async with session_mod.AsyncSessionLocal() as db:
        (await db.get(StaffProfile, specialist)).loan_specialty_id = product_id
        await db.commit()
    spec_token, spec_manager_auth, spec_manager, _ = await _sub_admin(client)
    await seed_team(spec_manager, [specialist], member_role="employee")

    task_id = (await _raise(client, chain))["id"]
    approved = await client.post(
        f"/api/v1/manager/field-work/{task_id}/approve", headers=chain.tc_manager_headers
    )
    assert approved.json()["product_label"] == "Field Work Loan"
    # Only the specialist team's manager is told and may assign.
    assert notes.titles(spec_manager_auth) == ["Field work ready to assign"]
    assert notes.to(chain.officer_manager_auth) == []
    assert task_id in _ids((await _queue(client, _headers(spec_token)))["assignments"])
    generalist_queue = await _queue(client, chain.officer_manager_headers)
    assert task_id not in _ids(generalist_queue["assignments"] + generalist_queue["recent"])
    generalist = await client.post(
        f"/api/v1/manager/field-work/{task_id}/assign",
        json={"officer_staff_profile_uuid": str(chain.officer)},
        headers=chain.officer_manager_headers,
    )
    assert generalist.status_code == 404
    assert specialist_auth


@pytest.mark.asyncio
async def test_the_scheduler_job_assigns_an_overdue_request(
    client: AsyncClient, notes: _Recorder
) -> None:
    import app.db.session as session_mod
    from app.jobs.assign_unassigned_employee_work import assign_unassigned_employee_work
    from app.models.task import Task

    chain = await _chain(client)
    task_id = (await _raise(client, chain))["id"]
    await client.post(
        f"/api/v1/manager/field-work/{task_id}/approve", headers=chain.tc_manager_headers
    )
    async with session_mod.AsyncSessionLocal() as db:
        await db.execute(
            update(Task)
            .where(Task.id == uuid.UUID(task_id))
            .values(assignment_due_at=datetime.now(UTC) - timedelta(minutes=1))
        )
        await db.commit()

    result = await assign_unassigned_employee_work()
    assert result["field_work_auto_assigned"] >= 1
    row = await _task_row(task_id)
    assert row.status.value == "assigned"
    assert row.assigned_employee_profile_uuid == chain.officer
    assert row.assigned_by_staff_profile_uuid is None
    assert f"/dashboard/tasks/{task_id}" in [c["href"] for c in notes.to(chain.officer_auth)]
    assert notes.titles(chain.tc_auth) == ["Field work approved", "Field work assigned"]
    assert notes.to(chain.tc_auth)[-1]["href"] == f"/dashboard/leads/{chain.lead}"


# --- Row-level security, as api_user ------------------------------------------------


async def _as_line_staff(
    role: str, auth_uuid: uuid.UUID, profile: uuid.UUID, sql: str, params: dict[str, Any]
) -> list[tuple]:
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import settings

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
                    "set_config('app.business_line', 'loans', true),"
                    "set_config('app.client_profile_uuid', '', true),"
                    "set_config('app.agent_profile_uuid', '', true),"
                    "set_config('app.staff_profile_uuid', :profile, true),"
                    "set_config('app.platform_scope', 'false', true)"
                ),
                {"auth": str(auth_uuid), "profile": str(profile), "role": role},
            )
            return list((await conn.execute(text(sql), params)).fetchall())
    finally:
        await engine.dispose()


_SEE = "SELECT id FROM tasks WHERE id = :task"
_PEOPLE = "SELECT requested_by_name FROM field_work_people(ARRAY[CAST(:task AS uuid)])"


@pytest.mark.asyncio
async def test_the_telecallers_manager_reads_chain_requests_not_older_tasks(
    client: AsyncClient, notes: _Recorder
) -> None:
    import app.db.session as session_mod
    from app.models.lead import Lead
    from app.models.task import Task, TaskStatus, TaskType

    chain = await _chain(client)
    task_id = (await _raise(client, chain))["id"]
    # The lead moves to a Telecaller outside the team, so only the new
    # raiser policy can show the manager anything on it.
    _, holder = await seed_line_staff("telecaller", first_name="Holder")
    async with session_mod.AsyncSessionLocal() as db:
        (await db.get(Lead, chain.lead)).assigned_telecaller_profile_uuid = holder
        older = Task(
            lead_uuid=chain.lead,
            business_line="loans",
            task_type=TaskType.DOCUMENT_COLLECTION,
            status=TaskStatus.UNASSIGNED,
            raised_by_staff_profile_uuid=chain.tc,
            notes="Raised before the chain existed.",
        )
        db.add(older)
        await db.commit()
        older_id = str(older.id)

    async def manager_sees(task: str) -> bool:
        return bool(
            await _as_manager(chain.tc_manager_auth, chain.tc_manager, _SEE, {"task": task})
        )

    assert await manager_sees(task_id)
    assert not await manager_sees(older_id)


@pytest.mark.asyncio
async def test_rls_visibility_matrix(client: AsyncClient, notes: _Recorder) -> None:
    chain = await _chain(client)
    task_id = (await _raise(client, chain))["id"]
    params = {"task": task_id}

    other_tm_token, other_tm_auth, other_tm, _ = await _sub_admin(client)
    _, other_tc_member = await seed_line_staff("telecaller", first_name="Else")
    await seed_team(other_tm, [other_tc_member], member_role="telecaller")
    other_officer_tm_token, other_otm_auth, other_otm, _ = await _sub_admin(client)
    del other_tm_token, other_officer_tm_token
    other_tc_auth, other_tc = await seed_line_staff("telecaller", first_name="Nobody")
    other_officer_auth, other_officer = await seed_line_staff("employee", first_name="Nobody")

    async def sees(kind: str, auth: uuid.UUID, profile: uuid.UUID) -> bool:
        if kind == "sub_admin":
            rows = await _as_manager(auth, profile, _SEE, params)
            names = await _as_manager(auth, profile, _PEOPLE, params)
        else:
            rows = await _as_line_staff(kind, auth, profile, _SEE, params)
            names = await _as_line_staff(kind, auth, profile, _PEOPLE, params)
        # The confined names function follows the same chain.
        assert bool(rows) == bool(names), (kind, rows, names)
        return bool(rows)

    # Awaiting approval: the Telecaller and their manager only.
    assert await sees("telecaller", chain.tc_auth, chain.tc)
    assert await sees("sub_admin", chain.tc_manager_auth, chain.tc_manager)
    assert not await sees("sub_admin", chain.officer_manager_auth, chain.officer_manager)
    assert not await sees("sub_admin", other_tm_auth, other_tm)
    assert not await sees("telecaller", other_tc_auth, other_tc)
    assert not await sees("employee", chain.officer_auth, chain.officer)

    await client.post(
        f"/api/v1/manager/field-work/{task_id}/approve", headers=chain.tc_manager_headers
    )
    # Awaiting an officer: the Officers' manager joins. A manager with no
    # eligible Officer team (an empty one) does not.
    await seed_team(other_otm, [], member_role="employee")
    assert await sees("sub_admin", chain.officer_manager_auth, chain.officer_manager)
    assert not await sees("sub_admin", other_otm_auth, other_otm)
    assert not await sees("employee", chain.officer_auth, chain.officer)

    await client.post(
        f"/api/v1/manager/field-work/{task_id}/assign",
        json={"officer_staff_profile_uuid": str(chain.officer)},
        headers=chain.officer_manager_headers,
    )
    for step in ("in_progress", "completed"):
        await client.patch(
            f"/api/v1/employee/tasks/{task_id}",
            json={"status": step},
            headers=chain.officer_headers,
        )
    # Completed: all four in the chain; nobody else.
    assert await sees("telecaller", chain.tc_auth, chain.tc)
    assert await sees("sub_admin", chain.tc_manager_auth, chain.tc_manager)
    assert await sees("sub_admin", chain.officer_manager_auth, chain.officer_manager)
    assert await sees("employee", chain.officer_auth, chain.officer)
    assert not await sees("sub_admin", other_tm_auth, other_tm)
    assert not await sees("sub_admin", other_otm_auth, other_otm)
    assert not await sees("telecaller", other_tc_auth, other_tc)
    assert not await sees("employee", other_officer_auth, other_officer)

    # Managers still cannot write tasks directly; their functions refuse others.
    rows = await _as_manager(
        other_tm_auth,
        other_tm,
        "UPDATE tasks SET status = 'cancelled' WHERE id = :task RETURNING id",
        params,
    )
    assert rows == [] or rows == [(0,)]
    with pytest.raises(Exception, match="insufficient_privilege|not in the caller"):
        await _as_manager(
            other_tm_auth,
            other_tm,
            "SELECT field_work_review(CAST(:task AS uuid), true, NULL)",
            params,
        )
