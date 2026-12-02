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
from app.services.payroll_calculation import INCENTIVE_KINDS, STATUTORY_DEDUCTIONS, TDS_KEY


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
        "ytd_earnings": (opening.earnings if opening else 0)
        + sum(
            sum(s[k].values()) for s in snapshots for k in ("fixed", "earned_awards", "incentives")
        ),
        "ytd_deductions": (opening.deductions if opening else 0)
        + sum(sum(s["deductions"].values()) for s in snapshots),
        "ytd_from": (start if opening else min([m for _, m in prior] + [run.month])).isoformat(),
    }


def payslip_lines(snap: dict) -> tuple[list[PayLine], list[PayLine]]:
    """Ordered payslip rows from a frozen payroll snapshot (legacy snapshots included)."""
    actual = snap.get("actual") or {}
    earnings = [
        PayLine(key=f"salary:{label}", label=label, paid=paid, actual=actual.get(label))
        for label, paid in snap["fixed"].items()
    ]
    if prize := sum(snap["earned_awards"].values()):
        earnings.append(PayLine(key="contest_prize", label="Contest Prize", paid=prize))
    incentives = snap["incentives"]
    for key, label in INCENTIVE_KINDS.items():
        if incentives.get(key):
            earnings.append(PayLine(key=key, label=label, paid=incentives[key]))
    earnings += [
        PayLine(key=f"other:{label}", label=label, paid=paid)
        for label, paid in incentives.items()
        if label not in INCENTIVE_KINDS and paid
    ]
    deductions_map = snap["deductions"]
    deductions = [
        PayLine(key=key, label=label, paid=deductions_map[key])
        for key, label in STATUTORY_DEDUCTIONS.items()
        if deductions_map.get(key)
    ]
    if deductions_map.get(TDS_KEY):
        rate = snap.get("tds_bps", 0) / 100
        deductions.append(
            PayLine(key=TDS_KEY, label=f"TDS ({rate:g}%)", paid=deductions_map[TDS_KEY])
        )
    deductions += [
        PayLine(key=f"other:{label}", label=label, paid=paid)
        for label, paid in deductions_map.items()
        if label not in STATUTORY_DEDUCTIONS and label != TDS_KEY and paid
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
    """Gross Income, TDS and Net Income for an Agent or Client receipt (CS-034).

    Legacy payouts without a recorded split read as gross = amount and no TDS.
    """
    if str(getattr(payout.type, "value", payout.type)) == "salary":
        return {}
    gross = payout.amount_paise if payout.gross_amount_paise is None else payout.gross_amount_paise
    tax = payout.tds_paise or 0
    rate = (payout.tds_bps or 0) / 100
    return {
        "gross_paise": gross,
        "deductions_paise": tax,
        "tds_bps": payout.tds_bps or 0,
        "earning_lines": [PayLine(key="gross", label="Gross Income", paid=gross)],
        "deduction_lines": (
            [PayLine(key=TDS_KEY, label=f"TDS ({rate:g}%)", paid=tax)] if tax else []
        ),
    }


async def personal_documents(db, actor):
    name = await person_name(db, actor.id)
    rows = (
        await db.execute(
            select(PaymentRunItem, PaymentRun, Payout.status)
            .join(PaymentRun, PaymentRun.id == PaymentRunItem.run_id)
            .outerjoin(Payout, Payout.id == PaymentRunItem.payout_id)
            .where(
                PaymentRunItem.user_id == actor.id,
                PaymentRun.category == "salary",
                PaymentRun.state == "approved",
            )
            .order_by(PaymentRun.month, PaymentRun.updated_at, PaymentRunItem.id)
        )
    ).all()
    result = []
    for item, run, status in rows:
        snap = item.snapshot
        earnings = {**snap["fixed"]}
        for label, amount in snap["incentives"].items():
            earnings[label] = earnings.get(label, 0) + amount
        if snap["earned_awards"]:
            earnings["Staff contest awards"] = earnings.get("Staff contest awards", 0) + sum(
                snap["earned_awards"].values()
            )
        issued = next(e["at"] for e in run.history if e["action"] == "Approved for release")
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
                payable_days=snap.get("payable_days", 0),
                tds_bps=snap.get("tds_bps", 0),
                gross_paise=gross,
                deductions_paise=sum(line.paid for line in deduction_lines),
                earning_lines=earning_lines,
                deduction_lines=deduction_lines,
                id=item.id,
                demo=snap.get("demo", False),
                kind="payslip",
                title="Monthly payslip",
                recipient=snap["name"],
                department=run.business_line,
                category=run.category,
                month=run.month,
                amount_paise=item.amount_paise,
                status=status or "zero_net",
                issued_at=datetime.fromisoformat(issued),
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
                demo=item.snapshot.get("demo", False)
                if item
                else (payout.gateway_payout_id or "").startswith(("pout_sim_", "pout_mock_")),
                related_payslip=item.id if item and payout.type == "salary" else None,
                kind="receipt",
                title="Payment receipt",
                recipient=name,
                department=payout.business_line,
                category=payout.type,
                amount_paise=payout.amount_paise,
                status=payout.status,
                issued_at=settled,
                reference=payout.gateway_payout_id or str(payout.id),
                method=payout.destination_type,
                destination=payout.destination_hint,
            )
        )
    return sorted(result, key=lambda x: x.issued_at, reverse=True)
