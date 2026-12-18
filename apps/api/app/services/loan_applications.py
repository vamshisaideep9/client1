"""Loan application lifecycle progression — status + deal-terms writes.

Shared by the Telecaller (own assigned-lead applications) and Admin (any
application, platform bypass) progress endpoints. Runs entirely on the
request-scoped `db` session — no AsyncSessionLocal import here, so no
conftest _patch_db_null_pool entry is needed (emit_notification owns its
own bypass session internally).

State machine: forward-only along _ORDER (multi-step jumps allowed), with
on_hold/rejected reachable as a side-branch from any non-terminal status and
on_hold resumable to any _ORDER status or rejected. Admin obeys the exact
same machine as Telecaller in this slice (platform override means "acts on
any application", not "may skip the rules") — moving a terminal application
backward would collide with the one-active-application-per-loan-type partial
unique index (f227a2b3c4db), so that's deferred rather than solved here. That
index treats DISBURSED as finished, so the one remaining way back into the
active set (disbursed -> on hold) is refused with ActiveApplicationOfSameType
when the Client already has a newer active application of the same type.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.audit_log import AuditAction
from app.models.lead import Lead
from app.models.loan import Bank, LoanApplication, LoanStatus
from app.models.notification import NotificationType
from app.models.profile import ClientProfile
from app.schemas.loans import LoanApplicationProgressUpdate
from app.services import referrals
from app.services.audit_log import record as record_audit
from app.services.financial_products import is_active_per_type_violation
from app.services.loan_config import is_bank_available
from app.services.loan_information import apply_details
from app.services.notification_links import loan_application_href
from app.services.notifications import emit_notification

_ORDER = [
    LoanStatus.NEW,
    LoanStatus.ASSIGNED,
    LoanStatus.CONTACTED,
    LoanStatus.DOCS_COLLECTED,
    LoanStatus.SUBMITTED_TO_BANK,
    LoanStatus.UNDER_REVIEW,
    LoanStatus.SANCTIONED,  # labelled "Approved"
    LoanStatus.AGREEMENT_COLLECTED,
    LoanStatus.AGREEMENT_SUBMITTED_TO_BANK,
    LoanStatus.DISBURSED,
    LoanStatus.CLOSED,
]
_ORDER_INDEX = {status: i for i, status in enumerate(_ORDER)}
TERMINAL_STATUSES = {LoanStatus.CLOSED, LoanStatus.REJECTED}
_SIDE_BRANCH = {LoanStatus.ON_HOLD, LoanStatus.REJECTED}
_SUBMITTED_INDEX = _ORDER_INDEX[LoanStatus.SUBMITTED_TO_BANK]
_SANCTIONED_INDEX = _ORDER_INDEX[LoanStatus.SANCTIONED]
# Disbursal stamps disbursed_at, which opens commission, fee-cashback and
# referral-conversion eligibility, so no status from approval onwards may be
# reached without the sanctioned amount and lending bank on record (the two
# agreement stages sit between approval and disbursal). CLOSED is deliberately
# not listed: it does not stamp disbursed_at, so a never-disbursed close
# creates no money obligation.
_TERMS_REQUIRED_STATUSES = {
    LoanStatus.SANCTIONED,
    LoanStatus.AGREEMENT_COLLECTED,
    LoanStatus.AGREEMENT_SUBMITTED_TO_BANK,
    LoanStatus.DISBURSED,
}

_STATUS_LABEL = {
    LoanStatus.NEW: "new",
    LoanStatus.ASSIGNED: "assigned",
    LoanStatus.CONTACTED: "contacted",
    LoanStatus.DOCS_COLLECTED: "in document collection",
    LoanStatus.SUBMITTED_TO_BANK: "submitted to the bank",
    LoanStatus.UNDER_REVIEW: "under review at the bank",
    LoanStatus.SANCTIONED: "approved",
    # Read in "Your loan application is now {label}."
    LoanStatus.AGREEMENT_COLLECTED: "at the stage where your loan agreement has been collected",
    LoanStatus.AGREEMENT_SUBMITTED_TO_BANK: (
        "at the stage where your loan agreement has been submitted to the bank"
    ),
    LoanStatus.DISBURSED: "disbursed",
    LoanStatus.CLOSED: "closed",
    LoanStatus.REJECTED: "rejected",
    LoanStatus.ON_HOLD: "on hold",
}


class TerminalApplication(Exception):
    """Raised when the application is already closed/rejected (frozen)."""


class InvalidStatusTransition(Exception):
    """Raised on a backward move or any move out of a terminal status."""


class ActiveApplicationOfSameType(Exception):
    """Raised when a disbursed application would become active again (on hold)
    while the Client already has another active application of its loan type,
    which the per-loan-type partial unique index (f227a2b3c4db) forbids."""


class StatusReasonRequired(Exception):
    """Raised when moving to rejected/on_hold without a status_reason."""


class TermsNotAllowedAtStage(Exception):
    """Raised when a deal-terms field is set before its stage gate opens."""


class SanctionTermsRequired(Exception):
    """Raised when moving to approved (sanctioned) or later without a sanctioned amount
    and a bank, either already saved or supplied in the same update."""


class UnknownBank(Exception):
    """Raised when bank_id doesn't reference an existing active bank."""


class BankNotAvailableForLoanType(Exception):
    """Raised when bank_id is a real, active bank but has been explicitly
    excluded (bank_loan_type_availability) from this application's loan type."""


def _effective_index(status: LoanStatus) -> int:
    """_ORDER index for gating purposes; on_hold/rejected have no position of
    their own, so terms gates fall back to NEW (most restrictive) for them."""
    return _ORDER_INDEX.get(status, _ORDER_INDEX[LoanStatus.NEW])


_DISBURSED_INDEX = _ORDER_INDEX[LoanStatus.DISBURSED]


def _stamp_stages(application: LoanApplication) -> None:
    """CS-027: record when the application first reached submission and
    approval. A forward jump stamps every stage it passed; CLOSED (which can
    end a never-disbursed application) and the side branches stamp nothing,
    matching `disbursed_at`. Set once, never moved."""
    index = _ORDER_INDEX.get(application.status)
    if index is None or index > _DISBURSED_INDEX:
        return
    now = datetime.now(UTC)
    if index >= _SUBMITTED_INDEX and application.submitted_at is None:
        application.submitted_at = now
    if index >= _SANCTIONED_INDEX and application.sanctioned_at is None:
        application.sanctioned_at = now


def validate_transition(current: LoanStatus, target: LoanStatus) -> None:
    if current in TERMINAL_STATUSES:
        raise TerminalApplication
    if target in _SIDE_BRANCH:
        return
    if current == LoanStatus.ON_HOLD:
        return  # resume to any _ORDER status
    if target not in _ORDER_INDEX:
        raise InvalidStatusTransition
    if _ORDER_INDEX[target] <= _ORDER_INDEX.get(current, -1):
        raise InvalidStatusTransition


async def apply_progress_update(
    db: AsyncSession,
    application: LoanApplication,
    payload: LoanApplicationProgressUpdate,
    *,
    actor_uuid: UUID,
    actor_role: str,
) -> LoanApplication:
    # Serialize assignment, intake and closure. Recheck scope after waiting and
    # replace any stale attributes loaded by the route before the lock.
    lead = await db.scalar(
        select(Lead)
        .where(Lead.id == application.lead_uuid)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    locked = await db.scalar(
        select(LoanApplication)
        .where(LoanApplication.id == application.id)
        .with_for_update()
        .execution_options(populate_existing=True)
        .options(
            selectinload(LoanApplication.details),
            selectinload(LoanApplication.bank),
            selectinload(LoanApplication.loan_type),
            selectinload(LoanApplication.client_profile),
        )
    )
    if locked is None or lead is None:
        raise InvalidStatusTransition
    application = locked
    if actor_role == "telecaller":
        from app.services.lead_lifecycle import require_open

        require_open(lead)

    if application.status in TERMINAL_STATUSES:
        raise TerminalApplication

    tracked_fields = (
        "status",
        "status_reason",
        "bank_id",
        "amount_sanctioned",
        "interest_rate",
        "processing_fee",
        "fee_outcome",
    )
    previous_values = {field: getattr(application, field) for field in tracked_fields}
    status_changed = False
    current_status = application.status

    if payload.status is not None and payload.status != current_status:
        validate_transition(current_status, payload.status)
        if payload.status in _SIDE_BRANCH and not payload.status_reason:
            raise StatusReasonRequired
        application.status = payload.status
        application.status_reason = payload.status_reason
        if payload.status in TERMINAL_STATUSES:
            application.closed_at = datetime.now(UTC)
        _stamp_stages(application)
        status_changed = True
    elif payload.status_reason is not None:
        application.status_reason = payload.status_reason

    effective_index = _effective_index(application.status)

    if (
        any(
            v is not None
            for v in (
                payload.amount_sanctioned,
                payload.bank_id,
                payload.interest_rate,
                payload.processing_fee,
            )
        )
        and effective_index < _SUBMITTED_INDEX
    ):
        raise TermsNotAllowedAtStage

    if payload.fee_outcome is not None and effective_index < _SANCTIONED_INDEX:
        raise TermsNotAllowedAtStage

    if payload.bank_id is not None and payload.bank_id != application.bank_id:
        # Only re-validate on an actual change. Before Admin could deactivate a
        # bank or exclude it for a loan type (this slice's own new
        # capability), bank_id was immutable seed data, so this distinction
        # didn't matter. Now: the shared progress form always resends the
        # application's current bank_id on every submit (status moves, terms
        # edits, fee outcome — see loan-progress-form.tsx), not just when the
        # bank field itself changes. Re-running UnknownBank/availability on an
        # unchanged value would let a bank that was fine at assignment time,
        # then later deactivated or excluded, permanently block ALL further
        # progress on every application that already has it — including
        # edits that have nothing to do with the bank.
        bank = await db.get(Bank, payload.bank_id)
        if bank is None or not bank.active:
            raise UnknownBank
        if not await is_bank_available(db, payload.bank_id, application.loan_type_id):
            raise BankNotAvailableForLoanType
        # Assign the relationship (not just bank_id): keeps application.bank in
        # sync in memory without a relationship reload below, which async
        # SQLAlchemy can't do via an implicit lazy access.
        application.bank = bank

    if payload.amount_sanctioned is not None:
        application.amount_sanctioned = payload.amount_sanctioned
    if payload.interest_rate is not None:
        application.interest_rate = payload.interest_rate
    if payload.processing_fee is not None:
        application.processing_fee = payload.processing_fee
    if payload.fee_outcome is not None:
        application.fee_outcome = payload.fee_outcome

    if status_changed and application.status in _TERMS_REQUIRED_STATUSES:
        # bank_id is synchronized from the relationship only on flush, so a
        # bank supplied in this payload is checked from the payload itself.
        has_bank = payload.bank_id is not None or application.bank_id is not None
        if application.amount_sanctioned is None or not has_bank:
            raise SanctionTermsRequired

    sections = await apply_details(db, application, lead, current_status, payload, actor_role)
    if (
        status_changed
        and application.status == LoanStatus.DISBURSED
        and application.disbursed_at is None
    ):
        application.disbursed_at = datetime.now(UTC)
    # Relationship assignment (bank) synchronizes its foreign key on flush;
    # compare after that synchronization so a bank-only command cannot evade audit.
    try:
        await db.flush()
    except IntegrityError as exc:
        # A disbursed loan no longer counts as active, so putting it on hold
        # can collide with a newer active application of the same loan type.
        # Nothing has been committed yet; any other integrity error propagates.
        await db.rollback()
        if not is_active_per_type_violation(exc):
            raise
        raise ActiveApplicationOfSameType from exc
    changed_fields = sorted(
        field for field in tracked_fields if getattr(application, field) != previous_values[field]
    )
    changed_fields.extend(sections)
    if changed_fields:
        await record_audit(
            db,
            action=AuditAction.LOAN_APPLICATION_UPDATED,
            entity_type="loan_application",
            entity_uuid=application.id,
            actor_uuid=actor_uuid,
            actor_role=actor_role,
            business_line=application.business_line,
            detail={
                "previous_status": current_status.value,
                "status": application.status.value,
                "fields": changed_fields,
                "status_reason_recorded": "status_reason" in changed_fields,
            },
        )
    await db.commit()
    # Named attribute_names refreshes ONLY these scalar columns (re-reading
    # DB-normalized NUMERIC values, same reason as api/v1/loans.py's create
    # path) without touching loan_type/bank — a bare refresh() would expire
    # those relationships, and a later synchronous attribute access would
    # trigger an implicit lazy load, which async SQLAlchemy cannot do.
    await db.refresh(
        application,
        attribute_names=[
            "status",
            "status_reason",
            "closed_at",
            "bank_id",
            "amount_sanctioned",
            "interest_rate",
            "processing_fee",
            "fee_outcome",
        ],
    )

    if status_changed:
        client_auth_user_uuid = await db.scalar(
            select(ClientProfile.auth_user_uuid).where(
                ClientProfile.id == application.client_profile_uuid
            )
        )
        if client_auth_user_uuid is not None:
            label = _STATUS_LABEL.get(application.status, application.status.value)
            await emit_notification(
                user_uuid=client_auth_user_uuid,
                notification_type=NotificationType.LOAN_STATUS_UPDATED,
                title="Loan application update",
                body=f"Your loan application is now {label}.",
                href=loan_application_href(application.id),
            )
            # The confirmed closure is the first payable event for new
            # disbursements. Historical referrals were already considered.
            if application.status == LoanStatus.CLOSED and "final_loan_amount" in sections:
                await referrals.record_conversion(
                    referred_auth_user_uuid=client_auth_user_uuid,
                    business_line="loans",
                    ref_type="loan_application",
                    ref_uuid=application.id,
                )

    return application


async def list_applications_for_admin(
    db: AsyncSession,
    status_filter: str | None = None,
    application_number: int | None = None,
) -> list[LoanApplication]:
    stmt = (
        select(LoanApplication)
        .options(
            joinedload(LoanApplication.loan_type),
            joinedload(LoanApplication.bank),
            joinedload(LoanApplication.client_profile),
            selectinload(LoanApplication.details),
        )
        .order_by(LoanApplication.opened_at.desc())
    )
    if status_filter is not None:
        stmt = stmt.where(LoanApplication.status == LoanStatus(status_filter))
    if application_number is not None:
        stmt = stmt.where(LoanApplication.application_number == application_number)
    result = await db.scalars(stmt)
    return list(result.unique().all())


async def get_application_for_admin(
    db: AsyncSession, application_id: UUID
) -> LoanApplication | None:
    return await db.scalar(
        select(LoanApplication)
        .options(
            joinedload(LoanApplication.loan_type),
            joinedload(LoanApplication.bank),
            joinedload(LoanApplication.client_profile),
            selectinload(LoanApplication.details),
        )
        .where(LoanApplication.id == application_id)
    )
