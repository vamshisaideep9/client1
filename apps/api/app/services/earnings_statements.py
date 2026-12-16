"""Agent and Client earnings statements (client feedback round 4, slice 10).

A statement lists one person's PAID Agent or Client payouts in one department
for a week (ISO, Monday to Sunday), a month or an Indian financial year (1 April
to 31 March), by settlement date in India Standard Time. Earnings are the gross
amounts (commission, referral rewards, the special contest prize and any fee
cashback); deductions are the TDS and GST recorded on each payout when it was
authorized. Nothing is recomputed from today's rates, so a statement for a past
period never changes when a rate changes.

Access (owner-session finance read, like pay documents):

* an Agent or Client reads only their own statement (``own_subject``);
* an Account Manager with the department's view grant, or a platform Admin,
  reads any Agent or Client of that department (``person_subject``); other
  staff get 403 from the grant check, and an Agent or Client asking for
  someone else gets 404, so the endpoint never confirms another person exists.
"""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.core.deps import CurrentUser
from app.core.lead_reference import format_optional_lead_ref
from app.core.masking import mask_mobile
from app.core.record_reference import format_application_ref, format_deal_type_ref
from app.models.commission import Commission, CommissionPayoutItem
from app.models.contest import Contest, ContestFunding, ContestResult
from app.models.fee_cashback import FeeCashback
from app.models.lead import Lead
from app.models.loan import LoanApplication
from app.models.payout import Payout, PayoutStatus, PayoutType
from app.models.profile import AgentProfile, ClientProfile
from app.models.property_deal import PropertyDeal
from app.models.referral import Referral
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.earnings_statements import (
    EarningsStatement,
    StatementDeduction,
    StatementGroup,
    StatementPerson,
    StatementRow,
)
from app.services.commissions import commission_record_number
from app.services.csv_export import csv_cell
from app.services.finance_access import finance_access

IST = timezone(timedelta(hours=5, minutes=30))
LINES = ("loans", "real_estate")
LINE_LABELS = {"loans": "Loans", "real_estate": "Real Estate"}
ROLE_LABELS = {"agent": "Agent", "client": "Client"}
# Statement order. Salary is never part of an Agent or Client statement.
CATEGORIES = ("commission", "referral_bonus", "contest_reward", "cashback")
PAYOUT_TYPES = tuple(PayoutType(category) for category in CATEGORIES)
GROUP_LABELS = {
    "commission": "Commission",
    "referral_bonus": "Referral rewards",
    "contest_reward": "Special contest prize",
    "cashback": "Fee cashback",
}
ROW_LABELS = {
    "commission": "Commission",
    "referral_bonus": "Referral reward",
    "contest_reward": "Contest prize",
    "cashback": "Fee cashback",
}
# Always shown, even when empty: the role's own earning and the contest prize.
PRIMARY = {"agent": "commission", "client": "referral_bonus"}
EARLIEST = date(2000, 1, 1)
UNAVAILABLE = "Statement unavailable."
PEOPLE_LIMIT = 500


# ---------------------------------------------------------------------------
# Periods (pure; unit-tested without a database)
# ---------------------------------------------------------------------------


def today_ist(now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(IST).date()


def period_bounds(period: str, start: date) -> tuple[date, date]:
    """``[start, end)`` of an aligned period, or ValueError naming the alignment."""
    if period == "week":
        if start.weekday() != 0:
            raise ValueError("A weekly statement starts on a Monday.")
        return start, start + timedelta(days=7)
    if period == "month":
        if start.day != 1:
            raise ValueError("A monthly statement starts on the 1st of a month.")
        following = date(start.year + start.month // 12, start.month % 12 + 1, 1)
        return start, following
    if period == "year":
        if (start.month, start.day) != (4, 1):
            raise ValueError("A yearly statement covers a financial year from 1 April.")
        return start, date(start.year + 1, 4, 1)
    raise ValueError("Choose a week, month or year.")


def financial_year_label(start: date) -> str:
    """``FY 2026-27`` for the year starting 1 April 2026."""
    return f"FY {start.year}-{(start.year + 1) % 100:02d}"


def _day(value: date) -> str:
    return f"{value.day} {value:%b %Y}"


def period_label(period: str, start: date) -> str:
    first, end = period_bounds(period, start)
    if period == "week":
        year, week, _ = first.isocalendar()
        return f"Week {week}, {year} ({_day(first)} – {_day(end - timedelta(days=1))})"
    if period == "month":
        return f"{first:%B %Y}"
    return financial_year_label(first)


def validate_period(period: str, start: date, today: date) -> tuple[date, date]:
    """The aligned window, or 422 for a misaligned, too early or future period.

    A period is one week, one month or one financial year, so a request can
    never span more than a year.
    """
    if start < EARLIEST:
        raise HTTPException(422, "Choose a period from 2000 onwards.")
    if start > today:
        raise HTTPException(422, "This period has not started yet.")
    try:
        return period_bounds(period, start)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


def utc_window(first: date, end: date) -> tuple[datetime, datetime]:
    """IST midnight at both ends, as aware datetimes for timestamptz comparison."""
    return datetime.combine(first, time(), IST), datetime.combine(end, time(), IST)


def paid_on(moment: datetime) -> date:
    if moment.tzinfo is None:  # timestamptz reads are aware; be safe with naive UTC
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(IST).date()


def rupees(paise: int) -> str:
    """Exact rupees from integer paise: 1234505 -> ``12345.05``."""
    sign = "-" if paise < 0 else ""
    value = abs(paise)
    return f"{sign}{value // 100}.{value % 100:02d}"


def rate_text(bps: int) -> str:
    return f"{bps / 100:g}"


def deduction_lines(rows: list[StatementRow]) -> list[StatementDeduction]:
    """TDS then GST, one line per recorded rate; a zero line when none was withheld."""
    result = []
    for key, label in (("tds", "TDS"), ("gst", "GST")):
        by_rate: dict[int, int] = defaultdict(int)
        for row in rows:
            amount = getattr(row, f"{key}_paise")
            if amount:
                by_rate[getattr(row, f"{key}_bps")] += amount
        if not by_rate:
            result.append(StatementDeduction(key=key, label=label, paise=0))
        for bps in sorted(by_rate):
            result.append(
                StatementDeduction(
                    key=key, label=f"{label} ({rate_text(bps)}%)", bps=bps, paise=by_rate[bps]
                )
            )
    return result


def assemble(
    subject: Subject, period: str, first: date, end: date, rows: list[StatementRow]
) -> EarningsStatement:
    """Group the rows and total them. Net paid equals earnings minus deductions
    because every payout records gross = net + TDS + GST (a database CHECK)."""
    groups = []
    for category in CATEGORIES:
        members = [row for row in rows if row.category == category]
        if members or category in (PRIMARY[subject.role], "contest_reward"):
            groups.append(
                StatementGroup(
                    category=category,
                    label=GROUP_LABELS[category],
                    rows=members,
                    subtotal_paise=sum(row.gross_paise for row in members),
                )
            )
    tds = sum(row.tds_paise for row in rows)
    gst = sum(row.gst_paise for row in rows)
    return EarningsStatement(
        recipient_id=subject.user_id,
        recipient=subject.name,
        role=subject.role,
        code=subject.code,
        business_line=subject.line,
        lines=subject.lines,
        period=period,
        start=first,
        end=end - timedelta(days=1),
        label=period_label(period, first),
        generated_at=datetime.now(UTC),
        earnings=groups,
        deductions=deduction_lines(rows),
        total_earnings_paise=sum(row.gross_paise for row in rows),
        total_tds_paise=tds,
        total_gst_paise=gst,
        total_deductions_paise=tds + gst,
        net_paid_paise=sum(row.net_paise for row in rows),
    )


# ---------------------------------------------------------------------------
# Who the statement is for
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Subject:
    user_id: UUID
    name: str
    role: str
    code: str
    line: str
    lines: list[str]


async def _profiles(db, user_id: UUID) -> dict[str, tuple[str, str]]:
    """Department -> (role, code) for the person's Agent and Client profiles."""
    found: dict[str, tuple[str, str]] = {}
    for line, code in (
        await db.execute(
            select(ClientProfile.business_line, ClientProfile.customer_code).where(
                ClientProfile.auth_user_uuid == user_id
            )
        )
    ).all():
        found[str(line)] = ("client", code or "")
    for line, code in (
        await db.execute(
            select(AgentProfile.business_line, AgentProfile.agent_code).where(
                AgentProfile.auth_user_uuid == user_id
            )
        )
    ).all():
        found[str(line)] = ("agent", code or "")  # an Agent profile names the role
    return {line: value for line, value in found.items() if line in LINES}


async def _subject(db, user_id: UUID, line: str | None) -> Subject:
    profiles = await _profiles(db, user_id)
    lines = [value for value in LINES if value in profiles]
    chosen = line or (lines[0] if lines else None)
    if chosen not in profiles:
        raise HTTPException(404, UNAVAILABLE)
    name = (
        await db.execute(select(User.first_name, User.last_name).where(User.id == user_id))
    ).one_or_none()
    role, code = profiles[chosen]
    return Subject(
        user_id=user_id,
        name=" ".join(part for part in (name or ()) if part).strip() or "Former account",
        role=role,
        code=code,
        line=chosen,
        lines=lines,
    )


async def own_subject(db, actor: CurrentUser, line: str | None) -> Subject:
    """The caller's own statement; 404 unless they are an Agent or Client there."""
    return await _subject(db, actor.id, line)


async def person_subject(db, actor: CurrentUser, user_id: UUID, line: str) -> Subject:
    """Another person's statement for the department's Account Manager or an Admin."""
    if actor.role in ROLE_LABELS:
        raise HTTPException(404, UNAVAILABLE)
    await finance_access(db, actor, line)
    if user_id == actor.id:
        raise HTTPException(404, UNAVAILABLE)
    return await _subject(db, user_id, line)


async def people(db, actor: CurrentUser, line: str) -> list[StatementPerson]:
    """Agents and Clients of the department with at least one paid payout there."""
    await finance_access(db, actor, line)
    paid = (
        select(Payout.recipient_user_uuid)
        .where(
            Payout.business_line == line,
            Payout.status == PayoutStatus.PAID,
            Payout.type.in_(PAYOUT_TYPES),
            Payout.recipient_user_uuid.is_not(None),
        )
        .distinct()
    )
    found: dict[UUID, StatementPerson] = {}
    for role, profile, code in (
        ("client", ClientProfile, ClientProfile.customer_code),
        ("agent", AgentProfile, AgentProfile.agent_code),
    ):
        for uid, first, last, value in (
            await db.execute(
                select(User.id, User.first_name, User.last_name, code)
                .join(profile, profile.auth_user_uuid == User.id)
                .where(profile.business_line == line, User.id.in_(paid))
            )
        ).all():
            found[uid] = StatementPerson(
                id=uid,
                name=" ".join(part for part in (first, last) if part).strip() or "Unnamed",
                role=role,
                code=value or "",
            )
    ordered = sorted(found.values(), key=lambda p: (p.name.casefold(), p.code, str(p.id)))
    return ordered[:PEOPLE_LIMIT]


# ---------------------------------------------------------------------------
# Rows
# ---------------------------------------------------------------------------


async def _references(db, payouts: list[Payout], *, include_leads: bool) -> dict[UUID, list[str]]:
    """Business references per payout. Lead references (LD-) are staff and Agent
    only (core/lead_reference.py), so a Client statement never carries one."""
    by_type: dict[str, list[UUID]] = defaultdict(list)
    for payout in payouts:
        by_type[str(getattr(payout.type, "value", payout.type))].append(payout.id)
    refs: dict[UUID, list[str]] = defaultdict(list)
    if ids := by_type.get("commission"):
        for payout_id, lead_number, loan_id, record_number in (
            await db.execute(
                select(
                    CommissionPayoutItem.payout_uuid,
                    Lead.lead_number,
                    Commission.loan_application_uuid,
                    commission_record_number(),
                )
                .join(Commission, Commission.id == CommissionPayoutItem.commission_uuid)
                .outerjoin(Lead, Lead.id == Commission.lead_uuid)
                .outerjoin(LoanApplication, LoanApplication.id == Commission.loan_application_uuid)
                .outerjoin(PropertyDeal, PropertyDeal.id == Commission.property_deal_uuid)
                .where(CommissionPayoutItem.payout_uuid.in_(ids))
                .order_by(Commission.created_at, Commission.id)
            )
        ).all():
            deal = "loan_application" if loan_id else "property_deal"
            lead = format_optional_lead_ref(lead_number) if include_leads else None
            parts = [lead, format_deal_type_ref(deal, record_number)]
            if text := " · ".join(part for part in parts if part):
                refs[payout_id].append(text)
    if ids := by_type.get("referral_bonus"):
        for payout_id, mobile in (
            await db.execute(
                select(Referral.reward_payout_uuid, Referral.referred_mobile)
                .where(Referral.reward_payout_uuid.in_(ids))
                .order_by(Referral.created_at, Referral.id)
            )
        ).all():
            refs[payout_id].append(f"Referral {mask_mobile(mobile)}")
    if ids := by_type.get("contest_reward"):
        for payout_id, title in (
            await db.execute(
                select(ContestResult.payout_uuid, Contest.title)
                .join(Contest, Contest.id == ContestResult.contest_uuid)
                # Round 6: a self-funded contest never has a company payout.
                .where(
                    ContestResult.payout_uuid.in_(ids),
                    Contest.funding == ContestFunding.COMPANY.value,
                )
                .order_by(Contest.title, ContestResult.id)
            )
        ).all():
            refs[payout_id].append(title)
    if ids := by_type.get("cashback"):
        for payout_id, number in (
            await db.execute(
                select(FeeCashback.payout_uuid, LoanApplication.application_number)
                .outerjoin(LoanApplication, LoanApplication.id == FeeCashback.loan_application_uuid)
                .where(FeeCashback.payout_uuid.in_(ids))
                .order_by(FeeCashback.created_at, FeeCashback.id)
            )
        ).all():
            if number is not None:
                refs[payout_id].append(format_application_ref(number))
    return refs


def _row(payout: Payout, settled: datetime, references: list[str]) -> StatementRow:
    category = str(getattr(payout.type, "value", payout.type))
    gross = payout.amount_paise if payout.gross_amount_paise is None else payout.gross_amount_paise
    return StatementRow(
        payout_id=payout.id,
        paid_on=paid_on(settled),
        category=category,
        description=ROW_LABELS[category],
        references=references,
        receipt_reference=payout.gateway_payout_id or str(payout.id),
        gross_paise=gross,
        tds_bps=payout.tds_bps or 0,
        tds_paise=payout.tds_paise or 0,
        gst_bps=payout.gst_bps or 0,
        gst_paise=payout.gst_paise or 0,
        net_paise=payout.amount_paise,
    )


async def statement(
    db, subject: Subject, period: str, start: date, *, today: date | None = None
) -> EarningsStatement:
    first, end = validate_period(period, start, today or today_ist())
    low, high = utc_window(first, end)
    found = (
        await db.execute(
            select(Payout, Transaction.created_at)
            .join(Transaction, Transaction.id == Payout.ledger_transaction_id)
            .where(
                Payout.recipient_user_uuid == subject.user_id,
                Transaction.user_uuid == subject.user_id,
                Payout.business_line == subject.line,
                Payout.status == PayoutStatus.PAID,
                Payout.type.in_(PAYOUT_TYPES),
                Transaction.created_at >= low,
                Transaction.created_at < high,
            )
            .order_by(Transaction.created_at, Payout.id)
        )
    ).all()
    refs = await _references(
        db, [payout for payout, _ in found], include_leads=subject.role == "agent"
    )
    rows = [_row(payout, settled, refs.get(payout.id, [])) for payout, settled in found]
    return assemble(subject, period, first, end, rows)


# ---------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------


def csv_text(doc: EarningsStatement) -> str:
    """The statement as CSV. Every cell goes through ``csv_cell``, so a name,
    contest title or reference starting with = + - @ is kept as text."""
    out = io.StringIO()
    writer = csv.writer(out)

    def write(*cells: object) -> None:
        writer.writerow([csv_cell(cell) for cell in cells])

    write("Earnings statement")
    write("Name", doc.recipient)
    write("Role", ROLE_LABELS[doc.role])
    write("Code", doc.code)
    write("Department", LINE_LABELS[doc.business_line])
    write("Period", doc.label)
    write("From", doc.start.isoformat())
    write("To", doc.end.isoformat())
    write()
    write(
        "Date",
        "Earning",
        "Reference",
        "Payment reference",
        "Gross income (INR)",
        "TDS rate (%)",
        "TDS (INR)",
        "GST rate (%)",
        "GST (INR)",
        "Net paid (INR)",
    )
    rows = sorted(
        (row for group in doc.earnings for row in group.rows),
        key=lambda row: (row.paid_on, CATEGORIES.index(row.category), str(row.payout_id)),
    )
    for row in rows:
        write(
            row.paid_on.isoformat(),
            row.description,
            "; ".join(row.references),
            row.receipt_reference,
            rupees(row.gross_paise),
            rate_text(row.tds_bps),
            rupees(row.tds_paise),
            rate_text(row.gst_bps),
            rupees(row.gst_paise),
            rupees(row.net_paise),
        )
    write()
    write("Earnings", "Amount (INR)")
    for group in doc.earnings:
        write(group.label, rupees(group.subtotal_paise))
    write("Total earnings", rupees(doc.total_earnings_paise))
    write()
    write("Deductions", "Amount (INR)")
    for line in doc.deductions:
        write(line.label, rupees(line.paise))
    write("Total deductions", rupees(doc.total_deductions_paise))
    write()
    write("Net paid", rupees(doc.net_paid_paise))
    return "\ufeff" + out.getvalue()  # Excel needs the UTF-8 BOM for non-ASCII names


def csv_filename(doc: EarningsStatement) -> str:
    code = re.sub(r"[^A-Za-z0-9-]", "", doc.code)[:24]
    parts = ["earnings-statement", code, doc.business_line.replace("_", "-"), doc.period]
    return "-".join(part for part in parts if part) + f"-{doc.start.isoformat()}.csv"
