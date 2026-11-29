"""Recipient-only settled receipts and approved payslips."""

from calendar import monthrange
from datetime import date, datetime

from sqlalchemy import select, text

from app.models.payment_run import PaymentRun, PaymentRunItem, PayrollOpeningBalance
from app.models.payout import Payout
from app.models.profile import StaffProfile
from app.models.transaction import Transaction
from app.schemas.pay_documents import PayDocument
from app.services.finance_access import person_name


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
        result.append(
            PayDocument(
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
        result.append(
            PayDocument(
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
