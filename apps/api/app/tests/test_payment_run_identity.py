"""Round 6: salary run items name each employee's staff ID, department, product
and role beside gross and net salary. Fictional data only."""

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select, update

from app.core.deps import CurrentUser
from app.db import session as database
from app.models.loan import LoanType
from app.models.payment_run import PaymentRunItem
from app.models.profile import StaffProfile, StaffRole
from app.schemas.admin_hierarchy import Grant
from app.schemas.payment_runs import Candidate, RunPeriod, RunSelection
from app.services import payment_runs as runs
from app.services.payment_candidates import candidates
from app.tests.contest_support import seed_staff
from app.tests.payroll_support import attendance_policy, close_month, enroll, person, unique_month
from app.tests.test_payment_runs import actor


async def _product(label: str) -> tuple[uuid.UUID, str]:
    async with database.AsyncSessionLocal() as db, db.begin():
        row = LoanType(
            name=f"identity-{uuid.uuid4().hex}",
            label=f"{label} {uuid.uuid4().hex[:6]}",
            active=True,
            category="loan",
        )
        db.add(row)
        await db.flush()
        return row.id, row.label


async def _specialize(who: CurrentUser, product_id: uuid.UUID | None) -> None:
    async with database.AsyncSessionLocal() as db, db.begin():
        await db.execute(
            update(StaffProfile)
            .where(StaffProfile.id == who.staff_profile_uuid)
            .values(loan_specialty_id=product_id)
        )


async def _staff_code(who: CurrentUser) -> str:
    async with database.AsyncSessionLocal() as db:
        return (await db.get(StaffProfile, who.staff_profile_uuid)).staff_code


async def _read(run_id, who: CurrentUser):
    async with database.AsyncSessionLocal() as db, db.begin():
        return await runs.detail(db, await runs.locked(db, run_id, who), who)


def _by_recipient(detail) -> dict:
    return {item.recipient_id: item for item in detail.items}


def _delegate(admin: CurrentUser, *lines: str) -> CurrentUser:
    """The same Admin on reviewed grants: payment runs in ``lines`` only."""
    return CurrentUser(
        id=admin.id,
        role="admin",
        mobile="",
        jti="synthetic",
        exp=0,
        platform_scope="true",
        staff_profile_uuid=admin.staff_profile_uuid,
        admin_grants=frozenset(Grant(action="payment_runs.read_run", scope=x) for x in lines),
        admin_action="payment_runs.read_run",
    )


async def _saved_payroll():
    """A saved Loans payroll draft for four staff: an Officer with a product, a
    Telecaller without one, a dual-line Officer and a Sub Admin."""
    manager, checker = await actor(StaffRole.SUB_ADMIN), await actor(StaffRole.ADMIN)
    month = unique_month()
    policy = await attendance_policy(month)
    common = {"entered_by": checker}
    officer = await enroll(
        StaffRole.EMPLOYEE, month, policy, checker, components={"Basic": 2_000_000}, **common
    )
    telecaller = await enroll(
        StaffRole.TELECALLER, month, policy, checker, components={"Basic": 1_500_000}, **common
    )
    user, profile = await seed_staff(StaffRole.EMPLOYEE, business_line="both")
    dual = await enroll(
        StaffRole.EMPLOYEE,
        month,
        policy,
        checker,
        components={"Basic": 2_500_000},
        existing=person(user, profile),
        **common,
    )
    sub_admin = await enroll(
        StaffRole.SUB_ADMIN, month, policy, checker, components={"Basic": 3_000_000}, **common
    )
    home, home_label = await _product("Home Loan")
    car, car_label = await _product("Car Loan")
    await _specialize(officer, home)
    await _specialize(dual, car)
    await close_month(month)
    staff = {"officer": officer, "telecaller": telecaller, "dual": dual, "sub_admin": sub_admin}
    expected = {
        "officer": ("loans", home_label, "employee", 2_000_000),
        "telecaller": ("loans", None, "telecaller", 1_500_000),
        # A dual-line Officer employed in Loans: their department is both lines.
        "dual": ("both", car_label, "employee", 2_500_000),
        # A Sub Admin is platform staff: no department and no product.
        "sub_admin": (None, None, "sub_admin", 3_000_000),
    }

    async with database.AsyncSessionLocal() as db, db.begin():
        start = await runs.claim(
            db, manager, RunPeriod(month=month, category="salary", business_line="loans")
        )
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        found = {c.recipient_id: c for c in await candidates(db, run)}
    for name, (department, product, role, gross) in expected.items():
        item = found[staff[name].id]
        assert (item.department, item.product, item.role) == (department, product, role), name
        assert item.staff_code == await _staff_code(staff[name])
        assert item.gross_paise == gross and item.amount_paise == gross and not item.issue

    async with database.AsyncSessionLocal() as db, db.begin():
        run = await runs.locked(db, start.run.id, manager, prepare=True)
        saved = await runs.save(
            db,
            run,
            manager,
            RunSelection(
                version=run.version,
                rows=[{"key": found[staff[name].id].key} for name in expected],
            ),
        )
    return {
        "manager": manager,
        "checker": checker,
        "month": month,
        "run_id": start.run.id,
        "saved": saved,
        "staff": staff,
        "expected": expected,
    }


@pytest.mark.asyncio
async def test_salary_items_name_staff_id_department_product_and_role():
    payroll = await _saved_payroll()
    staff, expected = payroll["staff"], payroll["expected"]
    items = _by_recipient(payroll["saved"])
    for name, (department, product, role, gross) in expected.items():
        item = items[staff[name].id]
        assert (item.department, item.product, item.role) == (department, product, role), name
        assert item.staff_code == await _staff_code(staff[name])
        assert item.gross_paise == gross and item.amount_paise == gross
    assert payroll["saved"].run.total_paise == sum(gross for *_, gross in expected.values())

    # The saved item keeps the product it was saved with, like its role and team.
    await _specialize(staff["officer"], None)
    later = _by_recipient(await _read(payroll["run_id"], payroll["manager"]))
    assert later[staff["officer"].id].product == expected["officer"][1]

    # An item saved before round 6 has no department or product, so the read
    # takes them from the staff profile it was paid as.
    async with database.AsyncSessionLocal() as db, db.begin():
        for row in await db.scalars(
            select(PaymentRunItem).where(PaymentRunItem.run_id == payroll["run_id"])
        ):
            row.snapshot = {
                k: v for k, v in row.snapshot.items() if k not in ("department", "product")
            }
    older = _by_recipient(await _read(payroll["run_id"], payroll["manager"]))
    identity = {
        name: (older[who.id].department, older[who.id].product) for name, who in staff.items()
    }
    assert identity == {
        # The officer's profile has no product any more, and the read says so.
        "officer": ("loans", None),
        "telecaller": ("loans", None),
        "dual": ("both", expected["dual"][1]),
        "sub_admin": (None, None),
    }
    assert older[staff["dual"].id].staff_code == await _staff_code(staff["dual"])


@pytest.mark.asyncio
async def test_only_finance_readers_of_the_runs_department_see_salary_identity():
    payroll = await _saved_payroll()
    checker, run_id, staff = payroll["checker"], payroll["run_id"], payroll["staff"]

    # An Additional Admin granted payment runs in Loans reads the Loans run.
    loans_only = _delegate(checker, "loans")
    seen = _by_recipient(await _read(run_id, loans_only))
    assert seen[staff["dual"].id].department == "both"
    assert seen[staff["officer"].id].product == payroll["expected"]["officer"][1]

    # The same delegate cannot open a Real Estate payroll run.
    async with database.AsyncSessionLocal() as db, db.begin():
        estate = await runs.claim(
            db,
            checker,
            RunPeriod(month=payroll["month"], category="salary", business_line="real_estate"),
        )
    with pytest.raises(HTTPException) as outside:
        await _read(estate.run.id, loans_only)
    assert outside.value.status_code == 403
    assert (await _read(estate.run.id, _delegate(checker, "real_estate"))).run.id == estate.run.id
    # A grant for the other department alone gives no Loans run.
    with pytest.raises(HTTPException) as other:
        await _read(run_id, _delegate(checker, "real_estate"))
    assert other.value.status_code == 403

    # Without the payroll action an Account Manager cannot read a salary run;
    # staff on the run, a Telecaller included, have no finance access at all.
    no_payroll = await actor(StaffRole.SUB_ADMIN, payroll=False)
    for outsider in (no_payroll, staff["telecaller"], staff["officer"]):
        with pytest.raises(HTTPException) as denied:
            await _read(run_id, outsider)
        assert denied.value.status_code == 403


@pytest.mark.asyncio
async def test_non_salary_items_carry_no_staff_identity():
    """Agent and Client payouts leave department and product empty, even when
    an item names a staff code (non-salary runs never read staff profiles)."""
    checker = await actor(StaffRole.ADMIN)
    officer = person(*await seed_staff(StaffRole.EMPLOYEE, business_line="loans"))
    async with database.AsyncSessionLocal() as db, db.begin():
        start = await runs.claim(
            db,
            checker,
            RunPeriod(month=unique_month(), category="commission", business_line="loans"),
        )
        legacy = Candidate(
            key=f"commission:{uuid.uuid4()}",
            recipient_id=officer.id,
            name="Synthetic Payee",
            amount_paise=10_000,
            staff_code=await _staff_code(officer),
        ).model_dump(mode="json")
        legacy.pop("department")
        legacy.pop("product")
        db.add(
            PaymentRunItem(
                run_id=start.run.id,
                user_id=officer.id,
                source_key=legacy["key"],
                amount_paise=10_000,
                snapshot=legacy,
            )
        )
    (item,) = (await _read(start.run.id, checker)).items
    assert item.department is None and item.product is None and item.amount_paise == 10_000
