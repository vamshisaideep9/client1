"""Team Manager payroll requests, Account Manager decisions and RLS (CS-033). Fictional data."""

import pytest
from fastapi import BackgroundTasks, HTTPException

from app.core.deps import CurrentUser
from app.db import session as database
from app.models.profile import StaffRole, SubAdminAccessProfile
from app.models.staff_team import StaffTeam, StaffTeamMember
from app.schemas.payment_runs import RunAction, RunPeriod, RunSelection
from app.schemas.payroll_requests import PayrollRequestDecision, PayrollRequestInput
from app.services import payment_runs as runs
from app.services import payroll_requests
from app.services.payment_candidates import candidates
from app.tests.contest_support import as_role, seed_staff
from app.tests.payroll_support import attendance_policy, close_month, enroll, unique_month
from app.tests.test_payment_runs import actor


async def team_manager(lines=("loans", "real_estate"), actions=("edit", "review", "view")):
    user, staff = await seed_staff(StaffRole.SUB_ADMIN)
    async with database.AsyncSessionLocal() as db, db.begin():
        db.add(
            SubAdminAccessProfile(
                staff_profile_uuid=staff.id,
                status="active",
                version=1,
                grants=[
                    {"assignment": "team_manager", "business_line": line, "actions": list(actions)}
                    for line in lines
                ],
            )
        )
    return CurrentUser(
        id=user.id,
        role="sub_admin",
        mobile="",
        jti="synthetic",
        exp=0,
        platform_scope="true",
        staff_profile_uuid=staff.id,
    )


async def team(manager, line, role, members):
    async with database.AsyncSessionLocal() as db, db.begin():
        row = StaffTeam(
            name=f"Synthetic {line} team",
            business_line=line,
            member_role=role,
            manager_staff_profile_uuid=manager.staff_profile_uuid,
        )
        db.add(row)
        await db.flush()
        for member in members:
            db.add(
                StaffTeamMember(
                    team_uuid=row.id,
                    staff_profile_uuid=member.staff_profile_uuid,
                    business_line=line,
                )
            )
    return row


async def call(fn, *args):
    async with database.AsyncSessionLocal() as db, db.begin():
        return await fn(db, *args)


@pytest.mark.asyncio
async def test_team_manager_requests_reviewed_by_account_manager_prefill_payroll(monkeypatch):
    month = unique_month(month=11)
    monkeypatch.setattr(payroll_requests, "open_months", lambda now=None: (month, month))
    manager, admin = await actor(StaffRole.SUB_ADMIN), await actor(StaffRole.ADMIN)
    tm, outsider = await team_manager(), await team_manager(lines=("loans",), actions=("view",))
    policy = await attendance_policy(month)
    officer = await enroll(
        StaffRole.EMPLOYEE,
        month,
        policy,
        admin,
        components={"Basic": 2_000_000},
        entered_by=admin,
    )
    caller = await enroll(
        StaffRole.TELECALLER,
        month,
        policy,
        admin,
        components={"Basic": 1_500_000},
        entered_by=admin,
        line="real_estate",
    )
    loans_team = await team(tm, "loans", "employee", [officer])
    await team(tm, "real_estate", "telecaller", [caller])

    status = await call(payroll_requests.team_status, tm, month)
    assert [t.name for t in status.teams] == [loans_team.name, "Synthetic real_estate team"]
    assert status.teams[0].can_request and status.teams[0].members[0].run_state == "not_started"

    def ask(who, kind, amount, *, line="loans", target=officer):
        data = PayrollRequestInput(
            staff_profile_id=target.staff_profile_uuid,
            business_line=line,
            month=month,
            kind=kind,
            amount_paise=amount,
            note="Exceeded the monthly target",
        )
        return call(payroll_requests.create, who, data, BackgroundTasks())

    bonus = await ask(tm, "performance_bonus", 50_000)
    petrol = await ask(tm, "petrol_allowance", 20_000)
    assert bonus.status == "pending" and bonus.team_name == loans_team.name and bonus.mine
    # Round 4: petrol allowance is a special allowance for every payroll role.
    caller_petrol = await ask(tm, "petrol_allowance", 20_000, line="real_estate", target=caller)
    assert caller_petrol.status == "pending"
    for who, kind, kwargs, code in (
        (tm, "performance_bonus", {}, 409),  # one open request per kind
        (tm, "allowance", {"target": caller}, 404),  # not in the loans team
        (outsider, "allowance", {}, 403),  # view-only grant cannot request
    ):
        with pytest.raises(HTTPException) as refused:
            await ask(who, kind, 1_000, **kwargs)
        assert refused.value.status_code == code

    inbox = await call(payroll_requests.inbox, manager, "loans", month, "pending")
    assert {r.id for r in inbox} == {bonus.id, petrol.id}

    def decide(who, request, decision, **body):
        data = PayrollRequestDecision(decision=decision, **body)
        return call(payroll_requests.decide, who, request.id, data, BackgroundTasks())

    for who, request, decision, body, code in (
        (tm, bonus, "accept", {}, 403),  # no payroll grant
        (manager, bonus, "accept", {"amount_paise": 40_000}, 422),  # changed amount needs a note
        (manager, petrol, "reject", {}, 422),  # a rejection needs a note
    ):
        with pytest.raises(HTTPException) as refused:
            await decide(who, request, decision, **body)
        assert refused.value.status_code == code
    accepted = await decide(manager, bonus, "accept", amount_paise=40_000, note="Capped")
    rejected = await decide(manager, petrol, "reject", note="Travel claim used instead")
    assert accepted.status == "accepted" and accepted.approved_paise == 40_000
    assert rejected.status == "rejected"

    # RLS: Admin, the department's payroll manager and the reaching Team Manager only.
    sql = "SELECT id FROM payroll_requests WHERE id::text = ANY(CAST(:ids AS text[]))"
    ids = {"ids": [str(bonus.id), str(petrol.id)]}

    async def visible(who, role):
        return len(
            await as_role(
                sql,
                user_uuid=who.id,
                role=role,
                platform_scope="true",
                staff_profile_uuid=who.staff_profile_uuid,
                params=ids,
            )
        )

    assert await visible(admin, "admin") == 2
    assert await visible(manager, "sub_admin") == 2
    assert await visible(tm, "sub_admin") == 2
    assert await visible(outsider, "sub_admin") == 0
    other_line = await actor(StaffRole.SUB_ADMIN)
    async with database.AsyncSessionLocal() as db, db.begin():
        access = await db.get(SubAdminAccessProfile, other_line.staff_profile_uuid)
        access.grants = [
            {
                "assignment": "account_manager",
                "business_line": "real_estate",
                "actions": ["payroll", "prepare", "view"],
            }
        ]
    assert await visible(other_line, "sub_admin") == 0

    # The accepted amount pre-fills the named incentive without needing a reason.
    await close_month(month)
    async with database.AsyncSessionLocal() as db, db.begin():
        start = await runs.claim(
            db, manager, RunPeriod(month=month, category="salary", business_line="loans")
        )
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        found = next(c for c in await candidates(db, run) if c.recipient_id == officer.id)
        assert found.incentives == found.requested == {"performance_bonus": 40_000}
        assert found.team == loans_team.name and found.amount_paise == 2_040_000
        await runs.save(
            db, run, manager, RunSelection(version=run.version, rows=[{"key": found.key}])
        )
    late = await ask(tm, "allowance", 5_000)
    await decide(manager, late, "accept")
    with pytest.raises(HTTPException) as stale:
        async with database.AsyncSessionLocal() as db, db.begin():
            run = await runs.locked(db, start.run.id, manager, prepare=True)
            await runs.change(db, run, manager, "submit", RunAction(version=run.version))
    assert stale.value.status_code == 409 and "Team Manager request" in stale.value.detail
    async with database.AsyncSessionLocal() as db, db.begin():
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        saved = await runs.save(
            db, run, manager, RunSelection(version=run.version, rows=[{"key": found.key}])
        )
        assert saved.items[0].incentives == {"performance_bonus": 40_000, "allowance": 5_000}
        await runs.change(db, run, manager, "submit", RunAction(version=run.version))
    with pytest.raises(HTTPException) as locked:
        await ask(tm, "petrol_allowance", 10_000)
    assert locked.value.status_code == 409
    status = await call(payroll_requests.team_status, tm, month)
    member = status.teams[0].members[0]
    assert member.run_state == "submitted" and member.included
    assert member.gross_paise == 2_045_000 and member.net_paise == 2_045_000
    assert not status.teams[0].can_request
