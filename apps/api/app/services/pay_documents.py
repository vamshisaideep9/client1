"""Recipient-only settled receipts and approved payslips."""

from calendar import monthrange
from datetime import date, datetime

from sqlalchemy import select, text

from app.models.payment_run import PaymentRun, PaymentRunItem, PayrollOpeningBalance
from app.models.payout import Payout
from app.models.profile import StaffProfile
from app.models.transaction import Transaction
from app.schemas.pay_documents import PayDocument, PayLine
from app.services.finance_access import person_name
from app.services.payroll_calculation import (
    ADVANCE_KEY,
    ADVANCE_RECOVERY_KEY,
    CONTEST_PRIZE_KEY,
    DEDUCTION_LABELS,
    ESI_KEY,
    GST_KEY,
    INCENTIVE_KINDS,
    INCOME_TAX_KEY,
    SPECIAL_ALLOWANCES,
    STATUTORY_DEDUCTIONS,
    TDS_KEY,
)
from app.services.statutory_profiles import payslip_details


async def freeze_totals(db, item, run):
    year = run.month.year - (run.month.month < 4)
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": f"payroll-ytd:{item.user_id}:{year}"},
    )
    opening = await db.scalar(
        select(PayrollOpeningBalance)
        .join(StaffProfile)
        .where(
            StaffProfile.auth_user_uuid == item.user_id,
            PayrollOpeningBalance.fiscal_year == year,
            PayrollOpeningBalance.effective_from
            <= run.month.replace(day=monthrange(run.month.year, run.month.month)[1]),
        )
    )
    start = date(year, 4, 1)
    prior = (
        await db.execute(
            select(PaymentRunItem.snapshot, PaymentRun.month)
            .join(PaymentRun)
            .where(
                PaymentRunItem.user_id == item.user_id,
                PaymentRun.category == "salary",
                PaymentRun.state == "approved",
                PaymentRun.month.between(start, run.month),
            )
        )
    ).all()
    snapshots = [s for s, _ in prior] + [item.snapshot]
    item.snapshot = {
        **item.snapshot,
        # Every payslip earning line, the round 4 advance included (its recovery is
        # a deduction line, so both totals stay consistent with the payslips).
        "ytd_earnings": (opening.earnings if opening else 0)
        + sum(
            sum((s.get(k) or {}).values())
            for s in snapshots
            for k in ("fixed", "earned_awards", "incentives", "advances")
        ),
        "ytd_deductions": (opening.deductions if opening else 0)
        + sum(sum(s["deductions"].values()) for s in snapshots),
        "ytd_from": (start if opening else min([m for _, m in prior] + [run.month])).isoformat(),
    }


SPECIAL_ALLOWANCE_GROUP = "special_allowance"
# Deduction lines in payslip order; rate-based lines show their rate.
DEDUCTION_ORDER = (
    *STATUTORY_DEDUCTIONS,
    ESI_KEY,
    TDS_KEY,
    GST_KEY,
    INCOME_TAX_KEY,
    ADVANCE_RECOVERY_KEY,
)
RATE_FIELDS = {TDS_KEY: "tds_bps", ESI_KEY: "esi_bps", GST_KEY: "gst_bps"}


def payslip_lines(snap: dict) -> tuple[list[PayLine], list[PayLine]]:
    """Ordered payslip rows from a frozen payroll snapshot (legacy snapshots included).

    Earnings: structure components (base salary first as entered), the special
    allowances (structure part prorated plus any monthly entry, one line each),
    the named incentives, the contest prize, other earnings, then the advance.
    """
    actual = snap.get("actual") or {}
    fixed = snap["fixed"]
    incentives = snap["incentives"]
    earnings = [
        PayLine(key=f"salary:{label}", label=label, paid=paid, actual=actual.get(label))
        for label, paid in fixed.items()
        if label not in SPECIAL_ALLOWANCES
    ]
    for key, label in SPECIAL_ALLOWANCES.items():
        paid = fixed.get(key, 0) + incentives.get(key, 0)
        if paid or actual.get(key):
            earnings.append(
                PayLine(
                    key=key,
                    label=label,
                    paid=paid,
                    actual=actual.get(key),
                    group=SPECIAL_ALLOWANCE_GROUP,
                )
            )
    for key, label in INCENTIVE_KINDS.items():
        if key not in SPECIAL_ALLOWANCES and incentives.get(key):
            earnings.append(PayLine(key=key, label=label, paid=incentives[key]))
    if prize := sum(snap["earned_awards"].values()):
        earnings.append(PayLine(key=CONTEST_PRIZE_KEY, label="Contest Prize", paid=prize))
    earnings += [
        PayLine(key=f"other:{label}", label=label, paid=paid)
        for label, paid in incentives.items()
        if label not in INCENTIVE_KINDS and paid
    ]
    if advance := sum((snap.get("advances") or {}).values()):
        earnings.append(PayLine(key=ADVANCE_KEY, label="Advance", paid=advance))
    deductions_map = snap["deductions"]
    deductions = []
    for key in DEDUCTION_ORDER:
        if not deductions_map.get(key):
            continue
        label = DEDUCTION_LABELS[key]
        # TDS always shows its rate; ESI and GST only when they were rate-based.
        if key in RATE_FIELDS and (key == TDS_KEY or snap.get(RATE_FIELDS[key])):
            label = f"{label} ({snap.get(RATE_FIELDS[key], 0) / 100:g}%)"
        deductions.append(PayLine(key=key, label=label, paid=deductions_map[key]))
    deductions += [
        PayLine(key=f"other:{label}", label=label, paid=paid)
        for label, paid in deductions_map.items()
        if label not in DEDUCTION_ORDER and paid
    ]
    return earnings, deductions


def destination_parts(method: str, hint: str) -> tuple[str, str, str]:
    """Payment mode, bank and masked account from the stored destination hint."""
    if method == "cheque" or hint.startswith("Cheque"):
        return "Cheque", "", ""
    if method == "vpa" or "@" in hint:
        return "UPI", "", hint
    if method == "bank_account" or "****" in hint:
        bank, _, tail = hint.partition(" ")
        return "Bank Transfer", bank, "XXXX" + tail.lstrip("*") if tail else ""
    return "", "", ""


def income_lines(payout) -> dict:
    """Gross Income, TDS, GST and Net Income for an Agent or Client receipt.

    CS-034 and round 4 slice 10. Legacy payouts without a recorded split read as
    gross = amount and no TDS; payouts recorded before GST read as no GST.
    """
    if str(getattr(payout.type, "value", payout.type)) == "salary":
        return {}
    gross = payout.amount_paise if payout.gross_amount_paise is None else payout.gross_amount_paise
    tax = payout.tds_paise or 0
    gst = getattr(payout, "gst_paise", None) or 0
    lines = []
    if tax:
        lines.append(
            PayLine(key=TDS_KEY, label=f"TDS ({(payout.tds_bps or 0) / 100:g}%)", paid=tax)
        )
    if gst:
        rate = (getattr(payout, "gst_bps", None) or 0) / 100
        lines.append(PayLine(key=GST_KEY, label=f"GST ({rate:g}%)", paid=gst))
    return {
        "gross_paise": gross,
        "deductions_paise": tax + gst,
        "tds_bps": payout.tds_bps or 0,
        "earning_lines": [PayLine(key="gross", label="Gross Income", paid=gross)],
        "deduction_lines": lines,
    }


def issued_payslips(user_id):
    """The payslips of ``user_id``: items of approved salary runs, with the
    status of their transfer (none for a zero net). Callers add the order."""
    return (
        select(PaymentRunItem, PaymentRun, Payout.status)
        .join(PaymentRun, PaymentRun.id == PaymentRunItem.run_id)
        .outerjoin(Payout, Payout.id == PaymentRunItem.payout_id)
        .where(
            PaymentRunItem.user_id == user_id,
            PaymentRun.category == "salary",
            PaymentRun.state == "approved",
        )
    )


def issued_at(run) -> datetime:
    """When a salary run was approved for release: its payslips' issue time."""
    return datetime.fromisoformat(
        next(e["at"] for e in run.history if e["action"] == "Approved for release")
    )


async def personal_documents(db, actor):
    name = await person_name(db, actor.id)
    rows = (
        await db.execute(
            issued_payslips(actor.id).order_by(
                PaymentRun.month, PaymentRun.updated_at, PaymentRunItem.id
            )
        )
    ).all()
    result = []
    # Round 4: the payslip owner's statutory details (masked PAN only), read once.
    statutory = await payslip_details(db, actor) if rows else {}
    for item, run, status in rows:
        snap = item.snapshot
        earnings = {**snap["fixed"]}
        for label, amount in snap["incentives"].items():
            earnings[label] = earnings.get(label, 0) + amount
        if snap["earned_awards"]:
            earnings["Staff contest awards"] = earnings.get("Staff contest awards", 0) + sum(
                snap["earned_awards"].values()
            )
        if advance := sum((snap.get("advances") or {}).values()):
            earnings["Advance"] = earnings.get("Advance", 0) + advance
        lop_days = snap["loss_units"] / 4
        payable = snap.get("payable_days", 0)
        earning_lines, deduction_lines = payslip_lines(snap)
        gross = sum(line.paid for line in earning_lines)
        mode, bank, account = destination_parts(
            snap.get("destination_method", ""), snap["destination"]
        )
        result.append(
            PayDocument(
                employee_code=snap.get("staff_code", ""),
                designation=snap.get("designation", ""),
                date_joined=snap.get("joined_on"),
                payment_mode=mode,
                bank=bank,
                ifsc=snap.get("ifsc", ""),
                bank_account=account,
                working_days=snap.get("working_days", 0),
                payable_days=payable,
                lop_days=lop_days,
                paid_days=max(0.0, payable - lop_days),
                tds_bps=snap.get("tds_bps", 0),
                **statutory,
                gross_paise=gross,
                deductions_paise=sum(line.paid for line in deduction_lines),
                earning_lines=earning_lines,
                deduction_lines=deduction_lines,
                id=item.id,
                kind="payslip",
                title="Monthly payslip",
                recipient=snap["name"],
                department=run.business_line,
                category=run.category,
                month=run.month,
                amount_paise=item.amount_paise,
                status=status or "zero_net",
                issued_at=issued_at(run),
                receipt_number=f"PAY-{item.id}",
                reference=str(item.id),
                calendar_days=snap["calendar_days"],
                employment_days=snap["employment_days"],
                loss_units=snap["loss_units"],
                earnings=earnings,
                deductions=snap["deductions"],
                ytd_earnings=snap["ytd_earnings"],
                ytd_deductions=snap["ytd_deductions"],
                ytd_from=snap["ytd_from"],
                related_payslip=snap.get("corrects_payslip"),
                destination=snap["destination"],
            )
        )
    receipts = (
        await db.execute(
            select(Payout, Transaction.created_at, PaymentRunItem)
            .join(Transaction, Transaction.id == Payout.ledger_transaction_id)
            .outerjoin(PaymentRunItem, PaymentRunItem.payout_id == Payout.id)
            .where(
                Payout.recipient_user_uuid == actor.id,
                Transaction.user_uuid == actor.id,
                Payout.status.in_(("paid", "reversed")),
            )
        )
    ).all()
    for payout, settled, item in receipts:
        income = income_lines(payout)
        mode, bank, account = destination_parts(
            str(getattr(payout.destination_type, "value", payout.destination_type)),
            payout.destination_hint or "",
        )
        result.append(
            PayDocument(
                **income,
                payment_mode=mode,
                bank=bank,
                bank_account=account,
                id=payout.id,
                related_payslip=item.id if item and payout.type == "salary" else None,
                kind="receipt",
                title="Payment receipt",
                recipient=name,
                department=payout.business_line,
                category=payout.type,
                amount_paise=payout.amount_paise,
                status=payout.status,
                issued_at=settled,
                receipt_number=f"TXN-{payout.ledger_transaction_id}",
                reference=payout.gateway_payout_id or str(payout.id),
                method=payout.destination_type,
                destination=payout.destination_hint,
            )
        )
    return sorted(result, key=lambda x: x.issued_at, reverse=True)
