"""Private intake, immutable disbursal terms and closure checks under the loan lock."""

from collections.abc import Iterable
from decimal import Decimal
from typing import NoReturn
from uuid import UUID

from sqlalchemy import ColumnElement, and_, case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import session as db_session
from app.models.field_visibility import FieldTargetRole, FieldVisibilityMode
from app.models.lead import Lead, LeadStatus
from app.models.loan import LoanApplication, LoanApplicationDetails, LoanStatus
from app.schemas.field_issues import FieldIssue, field_issues_error
from app.schemas.loan_information import (
    Disbursement,
    LoanDetailsRead,
    LoanInformation,
    completed_years,
)
from app.schemas.loans import LoanApplicationProgressUpdate
from app.services.field_visibility import effective_modes
from app.services.lead_progress import OPEN_LOAN_STATUSES, progress_for


def _fail(key: str, message: str) -> NoReturn:
    raise field_issues_error([FieldIssue((key,), message)])


def _visible(modes, *fields: str) -> bool:
    return modes is None or all(
        modes.get(("loan_application", k)) == FieldVisibilityMode.ALLOW for k in fields
    )


def confirmed_final_amount() -> ColumnElement[Decimal | None]:
    """The final loan amount a referrer (introducing Agent or referring Client)
    may see: set only while the loan is Closed and the amount was confirmed.

    The one rule for both referrer surfaces. It never falls back to the
    sanctioned or requested amount, so a loan closed without a confirmed
    amount reads as null.
    """
    return case(
        (
            and_(
                LoanApplication.status == LoanStatus.CLOSED,
                LoanApplication.final_amount_pending.is_(False),
            ),
            LoanApplication.final_loan_amount,
        ),
        else_=None,
    )


async def confirmed_final_amounts(
    lead_id: UUID, application_ids: Iterable[UUID]
) -> dict[UUID, Decimal]:
    """``confirmed_final_amount`` of the given applications on one lead.

    Owner session, like ``lead_progress.progress_facts``: the referrer has no
    RLS reach into ``loan_applications``. Callers pass only a lead and
    applications already authorized for the requester; the lead predicate keeps
    any other application out. Nothing but the amount is read.
    """
    ids = list(dict.fromkeys(application_ids))
    if not ids:
        return {}
    amount = confirmed_final_amount()
    async with db_session.AsyncSessionLocal() as session:
        rows = await session.execute(
            select(LoanApplication.id, amount).where(
                LoanApplication.lead_uuid == lead_id,
                LoanApplication.id.in_(ids),
                amount.is_not(None),
            )
        )
        return dict(rows.tuples().all())


def read_details(
    application: LoanApplication, modes=None, *, include_intake: bool = True
) -> LoanDetailsRead | None:
    """Keep intake off the broad Admin list and progress-only responses."""
    row = application.details
    if row is None:
        return None
    result = LoanDetailsRead(pending_confirmation=application.final_amount_pending)
    if include_intake and row.information and _visible(modes, "amount_requested"):
        info = LoanInformation.model_validate(row.information)
        result.information = info
        result.age = completed_years(info.dob)
        result.outstanding_total = sum((item.outstanding for item in info.debts), Decimal(0))
        result.monthly_emi_total = sum((item.emi for item in info.debts), Decimal(0))
    if row.disbursements and _visible(modes, "amount_sanctioned", "interest_rate"):
        result.disbursements = [Disbursement.model_validate(item) for item in row.disbursements]
        result.final_loan_amount = application.final_loan_amount
    return result


def _allow_replacements_only(previous: list[dict], updated: list[dict]) -> None:
    # A returned cheque can be replaced, never removed, reassigned or counted again.
    if len(previous) != len(updated):
        _fail("disbursements", "Only returned cheques can be replaced.")
    for old, new in zip(previous, updated, strict=True):
        before = Disbursement.model_validate(old)
        after = Disbursement.model_validate(new)
        for field in Disbursement.model_fields:
            left, right = getattr(before, field), getattr(after, field)
            if left != right and not (
                field in ("bt_cheque", "direct_cheque")
                and left == "returned"
                and right == "deposited"
            ):
                _fail(
                    "disbursements",
                    "Only mark a returned cheque deposited after receiving its replacement.",
                )


async def apply_details(
    db: AsyncSession,
    application: LoanApplication,
    lead: Lead,
    previous: LoanStatus,
    payload: LoanApplicationProgressUpdate,
    role: str,
) -> list[str]:
    changed = []
    row = application.details
    target = application.status
    intake = payload.information
    entries = payload.disbursements
    confirmation = payload.final_loan_amount
    moving = target != previous
    if intake is not None:
        if not 18 <= completed_years(intake.dob) <= 100:
            raise field_issues_error(
                [
                    FieldIssue(
                        ("information", "dob"),
                        "The applicant must be between 18 and 100 years old.",
                    )
                ]
            )
        if (
            role != "telecaller"
            or previous not in OPEN_LOAN_STATUSES
            or moving
            or lead.status not in (LeadStatus.ASSIGNED, LeadStatus.WORKING)
        ):
            _fail(
                "information",
                "Only the assigned Telecaller can save information on an open case.",
            )
        if not _visible(await effective_modes(db, FieldTargetRole.TELECALLER), "amount_requested"):
            _fail("information", "The requested amount is restricted.")
        if (await progress_for([lead]))[lead.id].progress != "open":
            _fail("information", "Lead and loan must both be Open.")
        if row is None:
            row = application.details = LoanApplicationDetails()
        row.information = intake.model_dump(mode="json")
        application.amount_requested = intake.amount_requested
        changed.append("information")
    if (
        moving
        and previous in OPEN_LOAN_STATUSES
        and target not in (*OPEN_LOAN_STATUSES, LoanStatus.REJECTED, LoanStatus.CLOSED)
        and (row is None or not row.information)
        and (await progress_for([lead]))[lead.id].progress == "open"
    ):
        _fail(
            "information",
            "Ask the assigned Telecaller to complete Loan information before advancing.",
        )
    first_disbursal = moving and target == LoanStatus.DISBURSED and not application.disbursed_at
    if first_disbursal and not entries:
        _fail("disbursements", "Enter each disbursed loan and its cheque status.")
    if entries is not None:
        if role == "telecaller" and not _visible(
            await effective_modes(db, FieldTargetRole.TELECALLER),
            "amount_sanctioned",
            "interest_rate",
        ):
            _fail("disbursements", "The disbursement terms are restricted.")
        if row is None:
            row = application.details = LoanApplicationDetails()
        updated = [entry.model_dump(mode="json") for entry in entries]
        if not first_disbursal:
            if not application.final_amount_pending or not row.disbursements:
                _fail("disbursements", "Enter loan disbursements when moving to Disbursed.")
            _allow_replacements_only(row.disbursements, updated)
        if sum(item.bt_amount + item.direct_amount for item in entries) >= 10**12:
            _fail("disbursements", "The total exceeds the supported loan amount.")
        row.disbursements = updated
        application.final_amount_pending = True
        changed.append("disbursements")
    if moving and target == LoanStatus.CLOSED and application.final_amount_pending:
        if not row or not row.disbursements:
            _fail("disbursements", "Missing disbursement records.")
        total = Decimal(0)
        for item in row.disbursements:
            if "returned" in (item["bt_cheque"], item["direct_cheque"]):
                _fail(
                    "disbursements",
                    "Record a deposited replacement for each returned cheque before closing.",
                )
            total += Decimal(item["bt_amount"]) + Decimal(item["direct_amount"])
        if confirmation != total:
            _fail(
                "final_loan_amount", "Confirm the sum of all balance transfers and direct amounts."
            )
        application.final_loan_amount = total
        application.final_amount_pending = False
        changed.append("final_loan_amount")
    elif confirmation is not None:
        _fail("final_loan_amount", "Confirm the final amount only when closing a disbursed loan.")
    return changed
