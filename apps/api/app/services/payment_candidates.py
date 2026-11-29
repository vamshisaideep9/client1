"""Derive candidate amounts and recipients from earning records on the server."""

from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.attendance import AttendanceDay, AttendanceEmployment, AttendanceMonthRevision
from app.models.commission import Commission
from app.models.contest import Contest, ContestResult
from app.models.fee_cashback import FeeCashback
from app.models.payment_run import PaymentDestination, PaymentRun, PaymentRunItem, SalaryStructure
from app.models.profile import StaffProfile
from app.models.referral import Referral
from app.models.user import User
from app.schemas.payment_runs import Candidate
from app.services.payroll_calculation import calculate_month


async def closed_revision(db: AsyncSession, month: date) -> int:
    local_month = datetime.now(timezone(timedelta(hours=5, minutes=30))).date().replace(day=1)
    if month >= local_month:
        raise HTTPException(409, "Choose a completed attendance month.")
    row = await db.scalar(
        select(AttendanceMonthRevision)
        .where(AttendanceMonthRevision.month == month)
        .order_by(AttendanceMonthRevision.version.desc())
        .limit(1)
        .with_for_update(read=True)
    )
    if not row or row.reopened_at is not None:
        raise HTTPException(409, "Close this attendance month before preparing payroll.")
    return row.version


def award_query(line: str):
    return (
        select(ContestResult, Contest)
        .join(Contest, Contest.id == ContestResult.contest_uuid)
        .where(
            ContestResult.business_line == line,
            Contest.status == "finalized",
            ContestResult.won,
            ContestResult.prize_paise > 0,
            ContestResult.item_prize.is_(None),
            ContestResult.payment_status == "unpaid",
            ContestResult.payout_uuid.is_(None),
            ContestResult.recipient_user_uuid.is_not(None),
        )
    )


async def payroll(db: AsyncSession, run: PaymentRun) -> list[Candidate]:
    await closed_revision(db, run.month)
    days = monthrange(run.month.year, run.month.month)[1]
    last = run.month.replace(day=days)
    roster = (
        await db.execute(
            select(AttendanceEmployment, StaffProfile, User)
            .join(StaffProfile, StaffProfile.id == AttendanceEmployment.staff_profile_id)
            .join(User, User.id == StaffProfile.auth_user_uuid)
            .where(
                AttendanceEmployment.business_line == run.business_line,
                AttendanceEmployment.start_day <= last,
                or_(
                    AttendanceEmployment.end_day.is_(None),
                    AttendanceEmployment.end_day >= run.month,
                ),
                StaffProfile.role.in_(("employee", "telecaller")),
            )
        )
    ).all()
    staff_ids = [staff.id for _, staff, _ in roster]
    rates = defaultdict(dict)
    for row in await db.scalars(
        select(SalaryStructure).where(
            SalaryStructure.staff_id.in_(staff_ids),
            SalaryStructure.business_line == run.business_line,
            SalaryStructure.effective_from <= last,
        )
    ):
        rates[row.staff_id][row.effective_from] = row.components
    losses = defaultdict(dict)
    for row in await db.scalars(
        select(AttendanceDay).where(
            AttendanceDay.staff_profile_id.in_(staff_ids),
            AttendanceDay.day.between(run.month, last),
        )
    ):
        losses[row.staff_profile_id][row.day] = row.lop_units
    awards = defaultdict(dict)
    for reward, _contest in (
        await db.execute(
            award_query(run.business_line).where(
                ContestResult.staff_profile_uuid.in_(staff_ids), Contest.ends_on <= last
            )
        )
    ).all():
        awards[reward.staff_profile_uuid][str(reward.id)] = reward.prize_paise
    result = []
    for employment, staff, user in roster:
        first = max(run.month, employment.start_day)
        end = min(last, employment.end_day or last)
        loss = {day: units for day, units in losses[staff.id].items() if first <= day <= end}
        issue = ""
        fixed = {}
        if any(units is None for units in loss.values()) or len(loss) != (end - first).days + 1:
            issue = "Resolve missing attendance or loss-of-pay units."
        else:
            try:
                fixed = calculate_month(run.month, first, end, rates[staff.id], loss)
            except ValueError as exc:
                issue = str(exc)
        prizes = awards[staff.id]
        result.append(
            Candidate(
                key=f"salary:{user.id}:{run.month}",
                recipient_id=user.id,
                name=f"{user.first_name} {user.last_name}".strip(),
                fixed=fixed,
                earned_awards=prizes,
                amount_paise=sum(fixed.values()) + sum(prizes.values()),
                calendar_days=days,
                employment_days=(end - first).days + 1,
                loss_units=sum(x or 0 for x in loss.values()),
                issue=issue,
            )
        )
    return result


async def candidates(db: AsyncSession, run: PaymentRun) -> list[Candidate]:
    if run.category == "salary":
        result = await payroll(db, run)
    else:
        if run.category == "contest_reward":
            stmt = (
                award_query(run.business_line)
                .where(ContestResult.agent_profile_uuid.is_not(None))
                .with_only_columns(
                    ContestResult.id, ContestResult.recipient_user_uuid, ContestResult.prize_paise
                )
            )
        elif run.category == "commission":
            stmt = select(
                Commission.id, Commission.agent_auth_user_uuid, Commission.agreed_amount_paise
            ).where(
                Commission.business_line == run.business_line,
                Commission.status == "pending",
                Commission.payout_uuid.is_(None),
            )
        elif run.category == "referral_bonus":
            stmt = select(
                Referral.id, Referral.referrer_auth_user_uuid, Referral.bonus_amount_paise
            ).where(
                Referral.business_line == run.business_line,
                Referral.conversion_status == "accrued",
                Referral.reward_payout_uuid.is_(None),
            )
        else:
            stmt = select(
                FeeCashback.id, FeeCashback.recipient_auth_user_uuid, FeeCashback.amount_paise
            ).where(
                FeeCashback.business_line == run.business_line,
                FeeCashback.status == "pending",
                FeeCashback.payout_uuid.is_(None),
            )
        src = stmt.subquery()
        source, recipient, amount = list(src.c)
        result = [
            Candidate(
                key=f"{run.category}:{sid}",
                recipient_id=uid,
                name=f"{first} {last}".strip(),
                amount_paise=paise,
            )
            for sid, uid, paise, first, last in (
                await db.execute(
                    select(source, recipient, amount, User.first_name, User.last_name)
                    .join(User, User.id == recipient)
                    .where(amount > 0)
                )
            ).all()
        ]
    if run.supplemental:
        previous = dict(
            (
                await db.execute(
                    select(PaymentRunItem.source_key, PaymentRunItem.id)
                    .join(PaymentRun)
                    .where(
                        PaymentRun.state == "approved",
                        PaymentRun.business_line == run.business_line,
                        PaymentRunItem.source_key.in_([x.key for x in result]),
                    )
                )
            ).all()
        )
        for item in result:
            if original := previous.get(item.key):
                item.corrects_payslip = original
                item.key = f"adjust:{run.id}:{item.recipient_id}"
                item.fixed = {}
                item.amount_paise = sum(item.earned_awards.values())
                item.issue = ""
    destinations = {
        row.user_id: row
        for row in await db.scalars(
            select(PaymentDestination)
            .where(
                PaymentDestination.business_line == run.business_line,
                PaymentDestination.user_id.in_([x.recipient_id for x in result]),
            )
            .with_for_update(read=True)
        )
    }
    held = dict(
        (
            await db.execute(
                select(PaymentRunItem.source_key, PaymentRunItem.run_id).where(
                    PaymentRunItem.source_key.in_([x.key for x in result]),
                    PaymentRunItem.run_id != run.id,
                )
            )
        ).all()
    )
    for item in result:
        if item.key in held:
            item.issue = f"Reserved by payment run {held[item.key]}."
        if item.recipient_id == run.owner_id:
            item.issue = "The owner's payment requires a different preparer."
        dest = destinations.get(item.recipient_id)
        if dest and dest.verified_by:
            item.destination_version, item.destination = dest.version, dest.hint
        elif not item.issue and item.amount_paise:
            item.issue = "Verify a payment destination."
    return sorted(result, key=lambda x: (x.name.casefold(), x.key))
