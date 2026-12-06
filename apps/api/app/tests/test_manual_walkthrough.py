from datetime import datetime

import pytest
from sqlalchemy import func, select, text, update

from app.db import session as database
from app.models.attendance import AttendanceDay, AttendanceLineHoliday, AttendanceMonthRevision
from app.models.profile import StaffProfile
from app.models.user import User
from app.scripts import manual_walkthrough as demo
from app.services import attendance_month_close as month_close


@pytest.mark.parametrize(
    ("field", "unsafe"),
    [
        ("ENV", "production"),
        ("DATABASE_URL", "postgresql+asyncpg://localhost/shared"),
        ("DATABASE_URL", "postgresql+asyncpg://remote.invalid/app_manual_walkthrough"),
        (
            "DATABASE_URL",
            "postgresql+asyncpg://localhost/app_manual_walkthrough?host=remote.invalid",
        ),
        ("PUBLIC_WEB_ORIGIN", "https://public.example.com"),
        ("RAZORPAY_KEY_ID", "fixture"),
        ("RAZORPAY_KEY_SECRET", "fixture"),
        ("FINANCE_RUNS_LIVE_RELEASE", True),
    ],
)
def test_guard_refuses_nonlocal_or_live_environment(monkeypatch, field, unsafe):
    for setting, value in {
        "ENV": "development",
        "DATABASE_URL": "postgresql+asyncpg://localhost/app_manual_walkthrough",
        "PUBLIC_WEB_ORIGIN": "http://localhost:3001",
        "RAZORPAY_KEY_ID": "",
        "RAZORPAY_KEY_SECRET": "",
        "FINANCE_RUNS_LIVE_RELEASE": False,
    }.items():
        monkeypatch.setattr(demo.settings, setting, value)
    monkeypatch.setattr(demo.clock, "utc_now", lambda: datetime(2026, 12, 1, tzinfo=demo.clock.IST))
    demo.check_environment()
    monkeypatch.setattr(demo.settings, field, unsafe)
    with pytest.raises(demo.PreparationError):
        demo.check_environment()


@pytest.mark.asyncio
async def test_manual_attendance_preparation_and_conflicts(live_app, monkeypatch):
    # Month close is global. Use connection-local copies of the real migrated tables
    # to exercise the whole clock without depending on another test's historical month.
    monkeypatch.setattr(demo.clock, "utc_now", lambda: datetime(2026, 12, 1, tzinfo=demo.clock.IST))
    async with database.AsyncSessionLocal() as db:
        for name in (
            "auth_users",
            "staff_profiles",
            "attendance_days",
            "attendance_requests",
            "attendance_employment",
            "attendance_policies",
            "attendance_month_revisions",
            "attendance_rollover_state",
            "attendance_holidays",
            "attendance_line_holidays",
            "attendance_recurring_holidays",
        ):
            await db.execute(
                text(f"CREATE TEMP TABLE {name} (LIKE public.{name} INCLUDING ALL) ON COMMIT DROP")
            )
        for actor in demo.ROSTER:
            user = User(
                first_name="Manual",
                last_name=str(actor.number),
                mobile=actor.mobile,
                email=f"manual.{actor.number}@example.com",
                status="active",
            )
            db.add(user)
            await db.flush()
            db.add(
                StaffProfile(
                    auth_user_uuid=user.id,
                    staff_code=str(actor.number),
                    role=actor.role,
                    scope="platform" if actor.role == "sub_admin" else "line",
                    business_line=None if actor.role == "sub_admin" else actor.line,
                )
            )
        db.add(
            AttendanceLineHoliday(
                day=demo.MONTH.replace(day=10), name="Demo holiday", business_line="loans"
            )
        )
        await db.flush()
        with pytest.raises(demo.PreparationError, match="policy"):
            await demo.prepare(db, check=True)
        assert await db.scalar(select(func.count()).select_from(demo.AttendancePolicy)) == 0

        # Last profile conflicts; a late failure rolls all earlier November rows back.
        last = await db.scalar(select(StaffProfile).where(StaffProfile.staff_code == "128"))
        employment = demo.AttendanceEmployment(
            staff_profile_id=last.id, start_day=demo.MONTH, business_line="loans"
        )
        db.add(employment)
        await db.flush()
        with pytest.raises(demo.PreparationError, match="employment"):
            async with db.begin_nested():
                await demo.prepare(db, check=False)
        assert await db.scalar(select(func.count()).select_from(AttendanceDay)) == 0
        employment.business_line = "real_estate"
        await db.flush()

        report = await demo.prepare(db, check=False)
        assert len(report) == 15
        assert "115,loans,30,CL=1 H=1 P=23 SUN=5,0" in report
        assert "116,loans,30,A=1 H=1 P=23 SUN=5,1" in report
        assert "122,real_estate,30,HD=1 P=24 SUN=5,0.5" in report
        assert await demo.prepare(db, check=True) == report
        assert await demo.prepare(db, check=False) == report
        assert await db.scalar(select(func.count()).select_from(AttendanceDay)) == 450
        await month_close._check_ready(db, demo.MONTH, demo.LAST)
        month = await month_close.report(db, demo.MONTH)
        assert month.can_close and not month.revisions
        assert {row.business_line: (row.recorded_days, row.lop_units) for row in month.totals} == {
            "loans": (240, 6),
            "real_estate": (210, 6),
        }
        async with db.begin_nested() as change:
            await db.execute(
                update(AttendanceDay).where(AttendanceDay.day == demo.LAST).values(lop_units=3)
            )
            with pytest.raises(demo.PreparationError, match="conflicting attendance"):
                await demo.prepare(db, check=False)
            await change.rollback()
        db.add(
            AttendanceMonthRevision(
                month=demo.MONTH,
                version=1,
                totals=[],
                closed_at=datetime(2026, 12, 1, tzinfo=demo.clock.IST),
            )
        )
        await db.flush()
        with pytest.raises(demo.PreparationError, match="already closed"):
            await demo.prepare(db, check=False)
