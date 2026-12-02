from datetime import date
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core.deps import CurrentUser
from app.db import session as database
from app.models.profile import StaffRole, SubAdminAccessProfile
from app.schemas.payment_runs import RunAction, RunPeriod
from app.services import payment_runs
from app.tests.contest_support import seed_staff


async def actor(role, *, payroll=True):
    user, staff = await seed_staff(role)
    if role == StaffRole.SUB_ADMIN:
        async with database.AsyncSessionLocal() as db, db.begin():
            db.add(
                SubAdminAccessProfile(
                    staff_profile_uuid=staff.id,
                    status="active",
                    version=1,
                    grants=[
                        {
                            "assignment": "account_manager",
                            "business_line": "loans",
                            "actions": ["view", "prepare"] + (["payroll"] if payroll else []),
                        }
                    ],
                )
            )
    return CurrentUser(
        id=user.id,
        role=role.value,
        mobile="",
        jti="synthetic",
        exp=0,
        platform_scope="true",
        staff_profile_uuid=staff.id,
    )


@pytest.mark.asyncio
async def test_concurrent_managers_claim_one_run_then_handoff():
    import asyncio

    first = await actor(StaffRole.SUB_ADMIN)
    second = await actor(StaffRole.SUB_ADMIN)
    admin = await actor(StaffRole.ADMIN)
    # Unique test month makes the test repeatable on the same synthetic database.
    month = date(2200 + uuid4().int % 6000, 1, 1)
    period = RunPeriod(month=month, category="commission", business_line="loans")

    async def claim(who):
        async with database.AsyncSessionLocal() as db, db.begin():
            return await payment_runs.claim(db, who, period)

    a, b = await asyncio.gather(claim(first), claim(second))
    assert a.run.id == b.run.id
    assert a.run.mine != b.run.mine
    owner, peer = (first, second) if a.run.mine else (second, first)
    async with database.AsyncSessionLocal() as db, db.begin():
        run = await payment_runs.locked(db, a.run.id, admin, admin_only=True)
        handed = await payment_runs.change(
            db,
            run,
            admin,
            "handoff",
            RunAction(version=a.run.version, owner_id=peer.id, reason="Annual leave"),
        )
        assert handed.run.owner_id == peer.id
        assert [e.action for e in handed.history] == ["Claimed", "Reassigned"]
        assert owner.id in payment_runs.preparers(run)
        with pytest.raises(HTTPException) as stale:
            payment_runs.current_version(run, a.run.version)
        assert stale.value.status_code == 409
        with pytest.raises(HTTPException):
            payment_runs.require_owner(run, owner)


@pytest.mark.asyncio
async def test_legacy_manager_cross_line_and_payroll_permissions_fail_closed():
    manager = await actor(StaffRole.SUB_ADMIN, payroll=False)
    for category, line in [("salary", "loans"), ("cashback", "real_estate")]:
        async with database.AsyncSessionLocal() as db, db.begin():
            with pytest.raises(HTTPException) as denied:
                await payment_runs.claim(
                    db,
                    manager,
                    RunPeriod(month=date(2026, 10, 1), category=category, business_line=line),
                )
            assert denied.value.status_code == 403
    async with database.AsyncSessionLocal() as db, db.begin():
        grant = await db.get(SubAdminAccessProfile, manager.staff_profile_uuid)
        grant.status = "inactive"
        grant.grants = []
    async with database.AsyncSessionLocal() as db, db.begin():
        with pytest.raises(HTTPException) as revoked:
            await payment_runs.claim(
                db,
                manager,
                RunPeriod(month=date(2026, 10, 1), category="cashback", business_line="loans"),
            )
        assert revoked.value.status_code == 403
