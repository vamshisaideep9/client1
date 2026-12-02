"""Generate each department's regular salary draft once its attendance month closes (CS-032).

The draft is unowned: the first Account Manager with the payroll grant who claims
it becomes its owner through the existing claim flow. Generation is idempotent
(the claim lock plus ``uq_regular_payroll``), never moves money and leaves every
calculated figure to the same candidate service a manager uses.
"""

from __future__ import annotations

import logging
from calendar import month_name
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.db import session as database
from app.models.notification import NotificationType
from app.models.payment_run import PaymentRun
from app.services.admin_notify import notify_admins
from app.services.finance_access import person_name
from app.services.notifications import emit_notification
from app.services.payment_candidates import candidates, closed_revision
from app.services.payment_runs import GENERATED, event, reserve, transaction_lock
from app.services.payment_setup import managers

logger = logging.getLogger(__name__)
LINES = ("loans", "real_estate")
LINE_LABELS = {"loans": "Loans", "real_estate": "Real Estate"}
IST = timezone(timedelta(hours=5, minutes=30))
FINANCE_PATH = "/dashboard/payment-runs"


def previous_month(today: date) -> date:
    return (today.replace(day=1) - timedelta(days=1)).replace(day=1)


def label(month: date) -> str:
    return f"{month_name[month.month]} {month.year}"


async def draft_line(db, line: str, month: date, note: str) -> tuple[str, int]:
    """Create the line's regular draft with every ready payslip; return (outcome, items)."""
    await transaction_lock(db, f"finance:{line}:salary:{month}")
    existing = await db.scalar(
        select(PaymentRun.id).where(
            PaymentRun.business_line == line,
            PaymentRun.category == "salary",
            PaymentRun.month == month,
            PaymentRun.supplemental.is_(False),
        )
    )
    if existing:
        return "exists", 0
    try:
        revision = await closed_revision(db, month)
    except HTTPException:
        return "attendance_open", 0
    run = PaymentRun(
        category="salary",
        business_line=line,
        month=month,
        supplemental=False,
        owner_id=None,
        state="draft",
        attendance_revision=revision,
    )
    event(run, None, GENERATED, note)
    db.add(run)
    await db.flush()
    added = 0
    for candidate in await candidates(db, run):
        if (
            candidate.issue
            or candidate.amount_paise < 0
            or (candidate.amount_paise and not candidate.destination_version)
        ):
            continue  # the claiming manager resolves it before selecting
        try:
            await reserve(db, run, candidate)
        except HTTPException:
            continue  # already reserved by another run
        added += 1
    await db.flush()
    return "created", added


async def generate(month: date, *, note: str, remind: bool = False) -> dict[str, str]:
    """Draft every department for ``month``; notify Finance (and Admins when attendance is open)."""
    outcomes: dict[str, str] = {}
    for line in LINES:
        try:
            async with database.AsyncSessionLocal() as db, db.begin():
                outcomes[line], added = await draft_line(db, line, month, note)
                people = [m.id for m in await managers(db, line, True)]
        except Exception:
            logger.exception("payroll_drafts.failed line=%s month=%s", line, month)
            outcomes[line] = "failed"
            continue
        logger.info(
            "payroll_drafts.%s line=%s month=%s items=%d", outcomes[line], line, month, added
        )
        if outcomes[line] == "created":
            for user_id in people:
                await emit_notification(
                    user_uuid=user_id,
                    notification_type=NotificationType.PAYROLL_UPDATED,
                    title="Payroll draft ready",
                    body=(
                        f"The {label(month)} {LINE_LABELS[line]} payroll draft is ready to "
                        f"claim and review ({added} payslips prefilled)."
                    ),
                    href=FINANCE_PATH,
                )
        elif outcomes[line] == "attendance_open" and remind:
            for user_id in people:
                await emit_notification(
                    user_uuid=user_id,
                    notification_type=NotificationType.PAYROLL_UPDATED,
                    title="Close attendance to prepare payroll",
                    body=(
                        f"{label(month)} attendance is still open. Close it to generate the "
                        f"{LINE_LABELS[line]} payroll draft."
                    ),
                    href=FINANCE_PATH,
                )
    if remind and "attendance_open" in outcomes.values():
        await notify_admins(
            notification_type=NotificationType.PAYROLL_UPDATED,
            title="Close attendance to prepare payroll",
            body=f"{label(month)} attendance is still open, so payroll drafts were not generated.",
            href="/dashboard/attendance-management",
        )
    return outcomes


async def generate_after_close(month: date, actor_id: UUID) -> dict[str, str]:
    """Best-effort hook after an attendance close commits; never fails the close."""
    try:
        async with database.AsyncSessionLocal() as db:
            name = await person_name(db, actor_id)
        return await generate(month, note=f"Attendance closed by {name}")
    except Exception:  # pragma: no cover - defensive; generate() already isolates lines
        logger.exception("payroll_drafts.after_close_failed month=%s", month)
        return {}


def scheduled_month(now: datetime | None = None) -> date:
    return previous_month((now or datetime.now(IST)).astimezone(IST).date())
