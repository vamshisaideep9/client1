"""Claim, hand off and authorize a versioned payment run in one transaction."""

import json
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, func, select, text

from app.core import field_crypto
from app.core.config import settings
from app.models.attendance import ATTENDANCE_POLICY_LOCK
from app.models.audit_log import AuditAction
from app.models.commission import Commission, CommissionPayoutItem
from app.models.contest import Contest, ContestResult
from app.models.fee_cashback import FeeCashback
from app.models.loan import LoanType
from app.models.notification import Notification, NotificationType
from app.models.payment_run import PaymentDestination, PaymentRun, PaymentRunItem
from app.models.payout import Payout, PayoutDestination, PayoutStatus, PayoutType
from app.models.profile import StaffProfile
from app.models.referral import Referral
from app.schemas.payment_runs import (
    Candidate,
    RunAction,
    RunDetail,
    RunPeriod,
    RunSelection,
    RunSummary,
)
from app.services import payments
from app.services.attendance_breakdown import freeze_breakdown
from app.services.audit_log import record
from app.services.finance_access import finance_access, person_name
from app.services.pay_documents import freeze_totals
from app.services.payment_candidates import candidates, closed_revision, settle, staff_department
from app.services.payroll_calculation import (
    ADVANCE_KEY,
    ADVANCE_RECOVERY_KEY,
    ENTERED_DEDUCTIONS,
    ESI_KEY,
    GST_KEY,
    INCENTIVE_KINDS,
    RESERVED_KEYS,
    TDS_KEY,
    reserved_alias,
)
from app.services.salary_advances import settle_item as settle_advances
from app.services.tds import Withholding

GENERATED = "Generated"


def provider_mode():
    if not payments._is_live():
        return "mock"
    return "test" if settings.RAZORPAY_KEY_ID.startswith("rzp_test_") else "live"


def release_enabled():
    mode = provider_mode()
    if mode == "live":
        return settings.FINANCE_RUNS_LIVE_RELEASE
    if mode == "mock":
        # The rule standalone payouts follow too (payments.approve_payout).
        return payments.mock_settlement_allowed()
    # RazorpayX Test Mode moves no money, so it releases only in development.
    return settings.ENV == "development"


def conflict(message):
    return HTTPException(409, message)


async def transaction_lock(db, key):
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key})


def event(run, actor, action, note=""):
    now = datetime.now(UTC)
    run.history = [
        *(run.history or []),
        {
            "actor": str(actor) if actor else None,
            "action": action,
            "note": note,
            "at": now.isoformat(),
        },
    ]
    run.updated_at = now
    run.version = (run.version or 0) + 1


def preparers(run):
    return {
        UUID(e["actor"])
        for e in run.history
        if e["actor"] and e["action"] in {"Claimed", "Saved draft", "Submitted"}
    }


def generated(run):
    return any(e["action"] == GENERATED for e in run.history or [])


async def summary(db, run, actor):
    count, recipient_count, total = (
        await db.execute(
            select(
                func.count(),
                func.count(PaymentRunItem.user_id.distinct()),
                func.coalesce(func.sum(PaymentRunItem.amount_paise), 0),
            ).where(PaymentRunItem.run_id == run.id)
        )
    ).one()
    return RunSummary(
        id=run.id,
        supplemental=run.supplemental,
        month=run.month,
        business_line=run.business_line,
        category=run.category,
        owner_name=await person_name(db, run.owner_id) if run.owner_id else "Unassigned",
        owner_id=run.owner_id,
        generated=generated(run),
        mine=actor.id == run.owner_id,
        state=run.state,
        version=run.version,
        updated_at=run.updated_at,
        count=count,
        recipient_count=recipient_count,
        total_paise=total,
    )


async def locked(db, run_id, actor, *, prepare=False, admin_only=False):
    run = await db.get(PaymentRun, run_id, with_for_update=True)
    if not run:
        raise HTTPException(404, "Payment run unavailable.")
    await finance_access(
        db,
        actor,
        run.business_line,
        prepare=prepare,
        payroll=run.category == "salary",
        admin_only=admin_only,
    )
    return run


async def detail(db, run, actor):
    stmt = (
        select(PaymentRunItem, Payout)
        .outerjoin(Payout, Payout.id == PaymentRunItem.payout_id)
        .where(PaymentRunItem.run_id == run.id)
        .order_by(PaymentRunItem.source_key)
    )
    if run.category == "salary":
        # Round 6: a salary item keeps the department and product it was saved
        # with. An item saved before round 6 has neither, so read them from the
        # staff profile it was paid as (staff codes are unique) in this query.
        stmt = (
            stmt.add_columns(StaffProfile.business_line, LoanType.label)
            .outerjoin(
                StaffProfile,
                StaffProfile.staff_code == PaymentRunItem.snapshot["staff_code"].astext,
            )
            .outerjoin(LoanType, LoanType.id == StaffProfile.loan_specialty_id)
        )
    rows = [
        (
            item,
            payout,
            {"department": staff_department(profile[0]), "product": profile[1]} if profile else {},
        )
        for item, payout, *profile in (await db.execute(stmt)).all()
    ]
    names = {e["actor"] for e in run.history if e["actor"]}
    from app.models.user import User

    display = {
        str(uid): f"{first} {last}".strip()
        for uid, first, last in (
            await db.execute(
                select(User.id, User.first_name, User.last_name).where(
                    User.id.in_([UUID(x) for x in names])
                )
            )
        ).all()
    }
    history = [
        {
            **e,
            "actor_name": display.get(e["actor"], "Former account") if e["actor"] else "System",
        }
        for e in run.history
    ]
    decision_reason = ""
    if actor.role != "admin":
        decision_reason = "A platform Admin must release this run."
    elif actor.id in preparers(run) | {run.owner_id}:
        decision_reason = "Another Admin must release this run because you helped prepare it."
    elif any(item.user_id == actor.id for item, _, _ in rows):
        decision_reason = "Another Admin must release this run because it includes your payment."
    elif not release_enabled():
        decision_reason = "Release is disabled in this payment environment."
    return RunDetail(
        approval_blocked_reason=decision_reason,
        run=await summary(db, run, actor),
        history=history,
        items=[
            Candidate.model_validate(
                {
                    # The saved values win; the profile only fills what an
                    # older item lacks.
                    **profile,
                    **item.snapshot,
                    "payout_id": item.payout_id,
                    "transfer_status": payout.status if payout else None,
                    "retryable": bool(payout and confirmed_failure(payout)),
                }
            )
            for item, payout, profile in rows
        ],
    )


async def claim(db, actor, period: RunPeriod):
    await finance_access(
        db, actor, period.business_line, prepare=True, payroll=period.category == "salary"
    )
    await transaction_lock(db, f"finance:{period.business_line}:{period.category}:{period.month}")
    stmt = select(PaymentRun).where(
        PaymentRun.business_line == period.business_line,
        PaymentRun.category == period.category,
        PaymentRun.month == period.month,
    )
    if period.supplemental and (
        period.category != "salary"
        or not await db.scalar(
            stmt.where(PaymentRun.state == "approved", PaymentRun.supplemental.is_(False)).limit(1)
        )
    ):
        raise conflict("Approve the regular payroll before opening a supplemental run.")
    stmt = stmt.where(PaymentRun.supplemental == period.supplemental)
    if period.category != "salary" or period.supplemental:
        stmt = stmt.where(PaymentRun.state == "draft")
    run = await db.scalar(
        stmt.order_by(PaymentRun.updated_at.desc()).limit(1).with_for_update(of=PaymentRun)
    )
    if not run:
        run = PaymentRun(**period.model_dump(), owner_id=actor.id, state="draft")
        if period.category == "salary":
            run.attendance_revision = await closed_revision(db, period.month)
        event(run, actor.id, "Claimed")
        db.add(run)
        await db.flush()
    elif run.owner_id is None and run.state == "draft":
        # A generated draft belongs to the first manager who claims it. Their own
        # pay leaves this run: a preparer's payment always needs another preparer.
        own = (
            await db.scalars(
                select(PaymentRunItem).where(
                    PaymentRunItem.run_id == run.id, PaymentRunItem.user_id == actor.id
                )
            )
        ).all()
        for item in own:
            await db.delete(item)
        run.owner_id = actor.id
        event(
            run,
            actor.id,
            "Claimed",
            "Your own payment was removed for another preparer." if own else "",
        )
        await db.flush()
    return await detail(db, run, actor)


def confirmed_failure(payout):
    return (
        payout.status == PayoutStatus.FAILED
        and payout.gateway_payout_id is not None
        and payout.gateway_status in {"failed", "rejected"}
    )


async def retry(db, run, actor, payout_id, version):
    current_version(run, version)
    if run.state != "approved" or actor.id in preparers(run) | {run.owner_id}:
        raise conflict("An independent Admin must authorize the retry.")
    if not release_enabled():
        raise conflict("Live batch release is disabled.")
    item = await db.scalar(
        select(PaymentRunItem)
        .where(PaymentRunItem.run_id == run.id, PaymentRunItem.payout_id == payout_id)
        .with_for_update()
    )
    previous = await db.get(Payout, payout_id, with_for_update=True)
    if not item or not previous or not confirmed_failure(previous) or item.user_id == actor.id:
        raise conflict("Only confirmed failed transfers to another recipient can be retried.")
    if item.snapshot.get("provider_mode") != provider_mode():
        raise conflict("Retry in the same payment environment used for approval.")
    await authorize_item(db, run, item, actor, retry_key=f"rty-{previous.id.hex}")
    event(run, actor.id, "Retry authorized", f"{previous.id} → {item.payout_id}")
    await db.flush()
    return await detail(db, run, actor)


def current_version(run, version):
    if run.version != version:
        raise conflict("This run changed. Refresh before continuing.")


def require_owner(run, actor):
    if run.owner_id != actor.id or run.state != "draft":
        raise conflict("Only the current owner can edit this draft.")


def apply_selection(run, candidate: Candidate, row) -> bool:
    """Apply a reviewed row to its candidate; return whether it departs from the defaults."""
    if run.category != "salary":
        if row.incentives or row.deductions or row.tds_bps or row.esi_bps or row.gst_bps:
            raise conflict("Payroll adjustments must include a reason.")
        return False
    incentives = candidate.incentives if row.incentives is None else row.incentives
    deductions = candidate.standard_deductions if row.deductions is None else row.deductions
    tds_bps = candidate.standard_tds_bps if row.tds_bps is None else row.tds_bps
    esi_bps = candidate.standard_esi_bps if row.esi_bps is None else row.esi_bps
    gst_bps = candidate.standard_gst_bps if row.gst_bps is None else row.gst_bps
    if TDS_KEY in deductions:
        raise conflict("TDS is calculated from the TDS rate. Change the rate instead.")
    if GST_KEY in deductions:
        raise conflict("GST is calculated from the GST rate. Change the rate instead.")
    if ADVANCE_RECOVERY_KEY in deductions or ADVANCE_KEY in incentives:
        raise conflict(
            "Advances and their recovery follow the advance schedule. "
            "Change or cancel the advance instead."
        )
    if esi_bps and deductions.get(ESI_KEY):
        raise conflict("Enter ESI as a rate or an amount, not both.")
    misplaced = (set(incentives) - set(INCENTIVE_KINDS)) | (
        set(deductions) - set(ENTERED_DEDUCTIONS)
    )
    if misplaced & RESERVED_KEYS:
        raise conflict("Enter each named pay field in its own section.")
    for label in [*incentives, *deductions]:
        if alias := reserved_alias(label):
            raise conflict(f"Use the named {alias.replace('_', ' ')} field instead of a label.")
    # Round 4: petrol allowance is a special allowance for every payroll role.
    defaults = (
        candidate.incentives,
        candidate.standard_deductions,
        (candidate.standard_tds_bps, candidate.standard_esi_bps, candidate.standard_gst_bps),
    )
    settle(candidate, incentives, deductions, tds_bps, esi_bps, gst_bps)
    return (
        {k: v for k, v in incentives.items() if v},
        {k: v for k, v in deductions.items() if v},
        (tds_bps, esi_bps, gst_bps),
    ) != (
        {k: v for k, v in defaults[0].items() if v},
        {k: v for k, v in defaults[1].items() if v},
        defaults[2],
    )


async def save(db, run, actor, body: RunSelection):
    current_version(run, body.version)
    require_owner(run, actor)
    if len(set(row.key for row in body.rows)) != len(body.rows):
        raise conflict("Select each earning once.")
    available = {row.key: row for row in await candidates(db, run)}
    await db.execute(delete(PaymentRunItem).where(PaymentRunItem.run_id == run.id))
    for row in sorted(body.rows, key=lambda row: row.key):
        candidate = available.get(row.key)
        if candidate is None:
            raise conflict("A selected earning is no longer eligible.")
        if candidate.issue:
            raise conflict(candidate.issue)
        if candidate.recipient_id in preparers(run) | {actor.id}:
            raise conflict("A preparer's payment needs a separate run.")
        adjusted = apply_selection(run, candidate, row)
        if candidate.corrects_payslip and not (
            row.reason.strip()
            and (candidate.incentives or candidate.deductions or candidate.earned_awards)
        ):
            raise conflict("Enter the correction and a reason for this supplemental payslip.")
        if adjusted and not row.reason.strip():
            raise conflict("Payroll adjustments must include a reason.")
        if candidate.amount_paise < 0:
            raise conflict(
                f"Net salary for {candidate.name} is below zero. Reduce deductions with a reason."
            )
        if candidate.amount_paise and not candidate.destination_version:
            raise conflict("Resolve the net amount and payment destination before saving.")
        await reserve(db, run, candidate, row.reason)
    if run.category == "salary":
        run.attendance_revision = await closed_revision(db, run.month)
    event(run, actor.id, "Saved draft")
    await db.flush()
    return await detail(db, run, actor)


async def reserve(db, run, candidate: Candidate, reason: str = "") -> None:
    """Lock the earning and its awards, refuse a second reservation, and add the item."""
    for key in [candidate.key, *sorted(f"award:{aid}" for aid in candidate.earned_awards)]:
        await transaction_lock(db, key)
        if key.startswith("award:"):
            taken = await db.scalar(
                select(PaymentRunItem.run_id)
                .where(PaymentRunItem.snapshot["earned_awards"].has_key(key[6:]))
                .limit(1)
            )  # noqa: W601
        else:
            taken = await db.scalar(
                select(PaymentRunItem.run_id).where(PaymentRunItem.source_key == key)
            )
        if taken:
            raise conflict(f"This earning is already reserved by run {taken}.")
    db.add(
        PaymentRunItem(
            run_id=run.id,
            user_id=candidate.recipient_id,
            source_key=candidate.key,
            amount_paise=candidate.amount_paise,
            destination_version=candidate.destination_version,
            snapshot={**candidate.model_dump(mode="json"), "adjustment_reason": reason},
        )
    )


async def validate_items(db, run, items):
    if not items:
        raise conflict("Select at least one recipient.")
    if run.category == "salary":
        await db.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": ATTENDANCE_POLICY_LOCK}
        )
        if run.attendance_revision != await closed_revision(db, run.month):
            raise conflict("Attendance changed. Return the run to draft and recalculate.")
    available = {x.key: x for x in await candidates(db, run)}
    for item in items:
        current = available.get(item.source_key)
        saved = Candidate.model_validate(item.snapshot)
        if current and current.requested != saved.requested:
            raise conflict(
                f"An accepted Team Manager request changed {current.name}'s payslip. "
                "Open the draft and save it again."
            )
        if current and run.category == "salary":
            # Bulk earnings carry no payroll adjustments; their amount is the source amount.
            settle(
                current,
                saved.incentives,
                saved.deductions,
                saved.tds_bps,
                saved.esi_bps,
                saved.gst_bps,
            )
        if (
            not current
            or current.issue
            or saved.corrects_payslip != current.corrects_payslip
            or saved.destination_version != current.destination_version
            or current.fixed != saved.fixed
            or current.loss_units != saved.loss_units
            or current.earned_awards != saved.earned_awards
            # Round 4: an advance recorded, cancelled, paid or recovered since the
            # draft was saved changes the payslip.
            or current.advances != saved.advances
            or current.recoveries != saved.recoveries
            or current.recipient_id != item.user_id
            or current.deductions != saved.deductions
            or current.amount_paise != item.amount_paise
            or current.amount_paise < 0
        ):
            raise conflict(
                "An earning, attendance figure or verified destination changed. Refresh the draft."
            )


async def change(db, run, actor, action, body: RunAction):
    current_version(run, body.version)
    if action == "handoff":
        if run.state != "draft" or not body.reason.strip() or not body.owner_id:
            raise conflict("Choose a manager and give a reason for the draft handoff.")
        from app.services.payment_setup import managers

        eligible = await managers(db, run.business_line, run.category == "salary")
        if body.owner_id not in {m.id for m in eligible}:
            raise conflict("The selected manager cannot prepare this category and department.")
        if await db.scalar(
            select(PaymentRunItem.id)
            .where(PaymentRunItem.run_id == run.id, PaymentRunItem.user_id == body.owner_id)
            .limit(1)
        ):
            raise conflict("A beneficiary cannot own this draft.")
        run.owner_id = body.owner_id
        event(
            run, actor.id, "Reassigned", f"{await person_name(db, body.owner_id)} · {body.reason}"
        )
    elif action == "return":
        if run.state != "submitted" or not body.reason.strip():
            raise conflict("Enter a reason to return a submitted run.")
        run.state = "draft"
        event(run, actor.id, "Returned", body.reason)
    else:
        items = (
            await db.scalars(
                select(PaymentRunItem)
                .where(PaymentRunItem.run_id == run.id)
                .order_by(PaymentRunItem.source_key)
                .with_for_update()
            )
        ).all()
        if action == "submit":
            require_owner(run, actor)
            await validate_items(db, run, items)
            run.state = "submitted"
            event(run, actor.id, "Submitted")
        else:
            if not payments.online_payouts_enabled():
                raise conflict("A configured payout provider is required outside development.")
            if not release_enabled():
                raise conflict("Live payment runs require Finance sign-off after shadow payroll.")
            if run.state != "submitted" or actor.id in preparers(run) | {run.owner_id}:
                raise conflict("A different platform Admin must approve the submitted version.")
            if any(i.user_id == actor.id for i in items):
                raise conflict("An approver cannot authorize their own payment.")
            await validate_items(db, run, items)
            for item in items:
                if run.category == "salary":
                    await freeze_totals(db, item, run)
                    await freeze_breakdown(db, actor, run, item)
                    db.add(
                        Notification(
                            user_uuid=item.user_id,
                            type=NotificationType.PAYROLL_UPDATED,
                            title="Your payslip is ready",
                            body=(
                                f"Salary for {run.month:%B %Y} was approved for release. "
                                f"Payslip PAY-{item.id}."
                            ),
                            href=f"/dashboard/my-pay?payslip={item.id}",
                        )
                    )
                    # Round 4: the advances this payslip pays and recovers settle
                    # with the approval, under each advance's row lock.
                    await settle_advances(db, run, item, actor)
                await authorize_item(db, run, item, actor)
            run.state = "approved"
            event(run, actor.id, "Approved for release")
    await db.flush()
    return await detail(db, run, actor)


SOURCE_MODELS = {
    "commission": Commission,
    "cashback": FeeCashback,
    "referral_bonus": Referral,
    "contest_reward": ContestResult,
}
PREFIX = {"commission": "com", "cashback": "fcb", "referral_bonus": "ref", "contest_reward": "ctr"}


async def authorize_item(db, run, item, actor, *, retry_key=None):
    category = run.category
    # The payment environment at authorization, kept with the item as an audit
    # record. The dispatcher and a retry only act in the same provider_mode.
    item.snapshot = {
        **item.snapshot,
        "demo": provider_mode() != "live",
        "provider_mode": provider_mode(),
    }
    source = None
    key = f"sal-{item.id.hex}"
    if category != "salary":
        sid = UUID(item.source_key.split(":")[1])
        source = await db.get(
            SOURCE_MODELS[category], sid, with_for_update=True, populate_existing=True
        )
        link = "reward_payout_uuid" if category == "referral_bonus" else "payout_uuid"
        state = (
            (
                source.conversion_status
                if category == "referral_bonus"
                else source.payment_status
                if category == "contest_reward"
                else source.status
            )
            if source
            else None
        )
        expected = {"referral_bonus": "accrued", "contest_reward": "unpaid"}.get(
            category, "pending"
        )
        if not source or state != expected or getattr(source, link) is not None:
            raise conflict("An earning was already claimed.")
        key = f"{PREFIX[category]}-{sid.hex}"
        if not retry_key:
            prior = select(Payout).where(Payout.idempotency_key == key)
            if category == "commission":
                membership = select(CommissionPayoutItem.payout_uuid).where(
                    CommissionPayoutItem.commission_uuid == sid
                )
                prior = select(Payout).where(
                    (Payout.idempotency_key == key) | Payout.id.in_(membership)
                )
            previous = (await db.scalars(prior)).all()
            if any(
                p.status != PayoutStatus.REJECTED and not confirmed_failure(p) for p in previous
            ):
                raise conflict("Reconcile the previous transfer for this earning before release.")
    awards = []
    reward_ids = ([source.id] if category == "contest_reward" else []) + [
        UUID(x) for x in item.snapshot["earned_awards"]
    ]
    for aid in sorted(reward_ids):
        reward = await db.get(ContestResult, aid, with_for_update=True, populate_existing=True)
        contest = await db.get(Contest, reward.contest_uuid, with_for_update=True)
        if reward.payroll_item_id == item.id and reward.payment_status == "payout_pending":
            continue
        if contest.budget_cap_paise is not None:
            committed = await db.scalar(
                select(func.coalesce(func.sum(ContestResult.prize_paise), 0)).where(
                    ContestResult.contest_uuid == contest.id,
                    ContestResult.payment_status.in_(("paid", "payout_pending")),
                )
            )
            if committed + reward.prize_paise > contest.budget_cap_paise:
                raise conflict("This prize exceeds the finalized contest budget.")
        if (
            reward.payment_status != "unpaid"
            or reward.payout_uuid
            or contest.status != "finalized"
            # Round 6: a self-funded contest is never paid by the company.
            or contest.funding != "company"
            or contest.created_by_uuid in preparers(run) | {actor.id}
        ):
            raise conflict(
                "A contest prize is unavailable or requires an independent preparer and approver."
            )
        awards.append(reward)
    if item.amount_paise == 0:
        for reward in awards:
            reward.payment_status = "paid"
            reward.paid_marked_at = datetime.now(UTC)
            reward.paid_marked_by_uuid = actor.id
            reward.paid_reference = f"Payroll {run.id}"
        return
    dest = await db.get(
        PaymentDestination, (item.user_id, run.business_line), with_for_update={"read": True}
    )
    if not dest or not dest.verified_by or dest.version != item.destination_version:
        raise conflict("The recipient's verified destination changed.")
    associated = f"finance:{item.user_id}:{run.business_line}:{dest.version}".encode()
    data = json.loads(field_crypto.decrypt(dest.encrypted, associated_data=associated))
    if category == "salary" and dest.method == "bank_account" and data.get("ifsc"):
        # The branch code is public; the account number stays encrypted and masked.
        item.snapshot = {**item.snapshot, "ifsc": str(data["ifsc"]).upper()}
    withholding = None
    if category != "salary" and item.snapshot.get("gross_paise"):
        # CS-034 and round 4: the reviewed split; validate_items already re-derived
        # it from current rates. A draft saved before GST has no GST line.
        gross = item.snapshot["gross_paise"]
        gst = (item.snapshot.get("deductions") or {}).get(GST_KEY, 0)
        withholding = Withholding(
            gross=gross,
            bps=item.snapshot.get("tds_bps", 0),
            tds=gross - item.amount_paise - gst,
            gst_bps=item.snapshot.get("gst_bps", 0),
            gst=gst,
        )
    payout = await payments.prepare_payout(
        db,
        recipient_user_uuid=item.user_id,
        payout_type=PayoutType(category),
        business_line=run.business_line,
        amount_paise=item.amount_paise,
        withholding=withholding,
        destination_type=PayoutDestination(dest.method),
        destination=data,
        idempotency_key=retry_key or key,
        maker_user_uuid=run.owner_id,
        allow_standalone=False,
        run_item_id=item.id,
    )
    item.payout_id = payout.id
    payout.status = PayoutStatus.APPROVED
    payout.checker_user_uuid = actor.id
    if source:
        setattr(source, link, payout.id)
        if category == "commission":
            db.add(
                CommissionPayoutItem(
                    # The commission is settled in full: net paid plus TDS withheld.
                    payout_uuid=payout.id,
                    commission_uuid=source.id,
                    amount_paise=source.agreed_amount_paise,
                )
            )
    for reward in awards:
        if category == "contest_reward":
            reward.payout_uuid = payout.id
        else:
            reward.payroll_item_id = item.id
        reward.payment_status = "payout_pending"
        await db.flush()
    await record(
        db,
        action=AuditAction.PAYOUT_APPROVED,
        entity_type="payout",
        entity_uuid=payout.id,
        actor_uuid=actor.id,
        actor_role=actor.role,
        business_line=run.business_line,
        detail={"run_id": str(run.id), "amount_paise": item.amount_paise},
    )
