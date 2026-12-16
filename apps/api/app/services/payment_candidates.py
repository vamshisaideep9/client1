"""Derive candidate amounts and recipients from earning records on the server."""

from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.attendance import AttendanceDay, AttendanceEmployment, AttendanceMonthRevision
from app.models.commission import Commission
from app.models.contest import Contest, ContestFunding, ContestResult
from app.models.fee_cashback import FeeCashback
from app.models.loan import LoanType
from app.models.payment_run import PaymentDestination, PaymentRun, PaymentRunItem, SalaryStructure
from app.models.profile import StaffProfile
from app.models.referral import Referral
from app.models.user import User
from app.schemas.payment_runs import Candidate
from app.services import tds
from app.services.payroll_calculation import (
    calculate_month,
    eligible_working_days,
    structure_for_month,
    totals,
    working_days,
)
from app.services.payroll_requests import accepted_incentives, team_names
from app.services.salary_advances import scheduled_for_month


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
    """Owed company cash prizes. A self-funded contest's prize is given by its
    Team Manager, never by the company, so it never becomes a payroll earning
    or a contest_reward payment (round 6)."""
    return (
        select(ContestResult, Contest)
        .join(Contest, Contest.id == ContestResult.contest_uuid)
        .where(
            ContestResult.business_line == line,
            Contest.funding == ContestFunding.COMPANY.value,
            Contest.status == "finalized",
            ContestResult.won,
            ContestResult.prize_paise > 0,
            ContestResult.item_prize.is_(None),
            ContestResult.payment_status == "unpaid",
            ContestResult.payout_uuid.is_(None),
            ContestResult.recipient_user_uuid.is_not(None),
        )
    )


PAYROLL_ROLES = ("employee", "telecaller", "sub_admin")


def settle(
    item: Candidate,
    incentives: dict[str, int],
    deductions: dict[str, int],
    tds_bps: int,
    esi_bps: int = 0,
    gst_bps: int = 0,
) -> Candidate:
    """Apply incentives, deductions and rates; derive gross, computed lines and net pay.

    The advance earning and its recovery come from the candidate itself (the
    advance schedule), never from the reviewed row.
    """
    item.incentives = dict(incentives)
    item.tds_bps, item.esi_bps, item.gst_bps = tds_bps, esi_bps, gst_bps
    item.gross_paise, item.deductions, item.amount_paise = totals(
        item.fixed,
        item.earned_awards,
        item.incentives,
        deductions,
        tds_bps,
        advances=item.advances,
        recoveries=item.recoveries,
        esi_bps=esi_bps,
        gst_bps=gst_bps,
    )
    return item


async def salary_structures(
    db: AsyncSession, line: str, last: date, staff_ids: list[UUID]
) -> tuple[dict, dict]:
    """Effective-dated components and standing deductions/rates by staff profile."""
    rates: dict[UUID, dict[date, dict[str, int]]] = defaultdict(dict)
    standing: dict[UUID, dict[date, SalaryStructure]] = defaultdict(dict)
    for row in await db.scalars(
        select(SalaryStructure).where(
            SalaryStructure.staff_id.in_(staff_ids),
            SalaryStructure.business_line == line,
            SalaryStructure.effective_from <= last,
        )
    ):
        rates[row.staff_id][row.effective_from] = row.components
        standing[row.staff_id][row.effective_from] = row
    return rates, standing


async def loss_units(
    db: AsyncSession, month: date, last: date, staff_ids: list[UUID]
) -> dict[UUID, dict[date, int | None]]:
    losses: dict[UUID, dict[date, int | None]] = defaultdict(dict)
    for row in await db.scalars(
        select(AttendanceDay).where(
            AttendanceDay.staff_profile_id.in_(staff_ids),
            AttendanceDay.day.between(month, last),
        )
    ):
        losses[row.staff_profile_id][row.day] = row.lop_units
    return losses


def prorate(
    month: date, first: date, end: date, rates: dict, loss: dict[date, int | None]
) -> tuple[dict[str, int], str]:
    """Attendance-prorated structure amounts for the employment window, or an issue."""
    if any(units is None for units in loss.values()) or len(loss) != (end - first).days + 1:
        return {}, "Resolve missing attendance or loss-of-pay units."
    try:
        return calculate_month(month, first, end, rates, loss), ""
    except ValueError as exc:
        return {}, str(exc)


def staff_department(line) -> str | None:
    """A staff profile's business line as the API's department value (None for platform staff)."""
    return str(getattr(line, "value", line)) if line else None


def payroll_roster(line: str, first: date, last: date):
    """Staff employed in ``line`` during the month, with their product specialty label."""
    return (
        select(AttendanceEmployment, StaffProfile, User, LoanType.label)
        .join(StaffProfile, StaffProfile.id == AttendanceEmployment.staff_profile_id)
        .join(User, User.id == StaffProfile.auth_user_uuid)
        .outerjoin(LoanType, LoanType.id == StaffProfile.loan_specialty_id)
        .where(
            AttendanceEmployment.business_line == line,
            AttendanceEmployment.start_day <= last,
            or_(AttendanceEmployment.end_day.is_(None), AttendanceEmployment.end_day >= first),
            StaffProfile.role.in_(PAYROLL_ROLES),
        )
    )


async def payroll(db: AsyncSession, run: PaymentRun) -> list[Candidate]:
    await closed_revision(db, run.month)
    days = monthrange(run.month.year, run.month.month)[1]
    last = run.month.replace(day=days)
    roster = (await db.execute(payroll_roster(run.business_line, run.month, last))).all()
    staff_ids = [staff.id for _, staff, _, _ in roster]
    rates, standing = await salary_structures(db, run.business_line, last, staff_ids)
    losses = await loss_units(db, run.month, last, staff_ids)
    requested = await accepted_incentives(db, run.business_line, run.month, staff_ids)
    advances, recoveries = await scheduled_for_month(db, run.business_line, run.month, staff_ids)
    teams = await team_names(db, run.business_line, staff_ids)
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
    for employment, staff, user, product in roster:
        first = max(run.month, employment.start_day)
        end = min(last, employment.end_day or last)
        loss = {day: units for day, units in losses[staff.id].items() if first <= day <= end}
        fixed, issue = prorate(run.month, first, end, rates[staff.id], loss)
        current = structure_for_month(rates[staff.id], run.month, end)
        statutory, rate = {}, {"tds": 0, "esi": 0, "gst": 0}
        if current:
            structure = standing[staff.id][current[0]]
            statutory = structure.statutory()
            rate = {
                "tds": structure.tds_bps or 0,
                "esi": structure.esi_bps or 0,
                "gst": structure.gst_bps or 0,
            }
        tds_bps = rate["tds"]
        standard = {key: value for key, value in statutory.items() if value}
        candidate = Candidate(
            key=f"salary:{user.id}:{run.month}",
            recipient_id=user.id,
            name=f"{user.first_name} {user.last_name}".strip(),
            fixed=fixed,
            earned_awards=awards[staff.id],
            amount_paise=0,
            calendar_days=days,
            employment_days=(end - first).days + 1,
            loss_units=sum(x or 0 for x in loss.values()),
            role=str(getattr(staff.role, "value", staff.role)),
            staff_code=staff.staff_code,
            designation=staff.designation or "",
            department=staff_department(staff.business_line),
            product=product,
            joined_on=employment.start_day,
            working_days=working_days(run.month),
            payable_days=eligible_working_days(run.month, first, end),
            actual=current[1] if current else {},
            standard_deductions=standard,
            standard_tds_bps=tds_bps,
            standard_esi_bps=rate["esi"],
            standard_gst_bps=rate["gst"],
            requested=requested.get(staff.id, {}),
            advances=advances.get(staff.id, {}),
            recoveries=recoveries.get(staff.id, {}),
            team=teams.get(staff.id, ""),
            issue=issue,
        )
        result.append(
            settle(candidate, candidate.requested, standard, tds_bps, rate["esi"], rate["gst"])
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
        for item in result:
            # CS-034 and round 4: Agent and Client earnings pay the net after the
            # recipient's TDS and GST rates.
            item.gross_paise = item.amount_paise  # the source amount is the Gross Income
            split = await tds.withhold(
                db, item.recipient_id, run.business_line, run.category, item.gross_paise
            )
            item.tds_bps, item.gst_bps, item.amount_paise = split.bps, split.gst_bps, split.net
            item.deductions = split.deductions
            if split.net <= 0:
                item.issue = "Nothing is payable after TDS and GST. Review the rates."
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
                # Standing deductions, rates, the month's advances and their
                # recoveries were applied on the original payslip.
                item.standard_deductions = {}
                item.standard_tds_bps = item.standard_esi_bps = item.standard_gst_bps = 0
                item.requested = {}
                item.advances, item.recoveries = {}, {}
                settle(item, {}, {}, 0)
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
            item.destination_method = dest.method
        elif not item.issue and item.amount_paise:
            item.issue = "Verify a payment destination."
    return sorted(result, key=lambda x: (x.name.casefold(), x.key))
