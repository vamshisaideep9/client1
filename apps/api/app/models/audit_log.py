"""Audit log — business-action activity monitoring (Admin design §5.6, FR-11.3,
NFR-2.3).

Deliberately separate from `auth_events` (models/auth.py, Auth §7.3): that table
records *authentication* events (login attempts, OTP sends, password resets) and
is keyed on a mobile number as much as an identity. This one records *business*
actions — who approved an agent, who executed a payout, who removed an account —
and is the durable record for actions that are otherwise irreversible or
externally visible.

Append-only, enforced at the privilege layer rather than in Python: the migration
grants `api_user` only `SELECT, INSERT`, never `UPDATE`/`DELETE`. There is no
service function that edits or removes a row and no grant that would let one, so
an audit trail cannot be quietly rewritten by application code (or by a bug in
it). Correcting a mistaken entry means appending a new one.

`actor_uuid` is nullable, which the spec table does not mark: scheduler jobs act
with no human actor (`jobs/retention_purge.py`'s hard DELETE is the motivating
case — before this table existed it logged purged row ids to stdout and nothing
else). NULL actor means "the platform did this on a schedule", and the
`AuditActor.SYSTEM` convention in services/audit_log.py names it explicitly.
`ondelete="SET NULL"` matches `auth_events.auth_user_uuid`: account deletion
tombstones `auth_users` rather than deleting rows, so this is a backstop, not a
routine path — and an audit row must outlive its actor either way.

`business_line` is nullable because plenty of audited actions are line-agnostic
(account removal, support-ticket resolution, a retention purge sweep). It carries
no immutability trigger and no RLS line predicate: this table is Admin-only
oversight, and Admin bypasses the line filter everywhere else too, so a line
predicate here would only be decoration.
"""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import ENUM, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.user import business_line_enum


class AuditAction(enum.StrEnum):
    """Every value here has a real writer in `app/services/`.

    The five LOAN_TYPE_*/BANK_* values (migration 1dd0bc6bed88) are written by
    `services/loan_config.py`. No `*_deleted` siblings exist — that module never
    deletes a row, only toggles `active`, which is just another `*_updated`.

    The two FEE_CASHBACK_* values (migration d3e4f5a6b7c8) are written by
    `services/fee_cashbacks.py` (FR-6.6 processing-fee cashback).
    """

    AGENT_APPROVED = "agent_approved"
    AGENT_REJECTED = "agent_rejected"
    ADMIN_SUPERVISION_CHANGED = "admin_supervision_changed"
    STAFF_CREATED = "staff_created"
    STAFF_SPECIALTY_UPDATED = "staff_specialty_updated"
    STAFF_FEATURE_GRANTED = "staff_feature_granted"
    STAFF_FEATURE_REVOKED = "staff_feature_revoked"
    SUB_ADMIN_ACCESS_UPDATED = "sub_admin_access_updated"
    STAFF_INVITE_CREATED = "staff_invite_created"
    STAFF_INVITE_REVOKED = "staff_invite_revoked"
    ACCOUNT_REMOVED = "account_removed"
    ACCOUNT_STATUS_UPDATED = "account_status_updated"
    PAYOUT_APPROVED = "payout_approved"
    PAYOUT_REJECTED = "payout_rejected"
    PAYOUT_MANUAL_ISSUED = "payout_manual_issued"
    PAYOUT_MANUAL_CLEARED = "payout_manual_cleared"
    PAYOUT_MANUAL_FAILED = "payout_manual_failed"
    PAYOUT_MANUAL_REVERSED = "payout_manual_reversed"
    PROPERTY_SUBMISSION_APPROVED = "property_submission_approved"
    PROPERTY_SUBMISSION_REJECTED = "property_submission_rejected"
    PROPERTY_LISTING_UPDATED = "property_listing_updated"
    PROPERTY_LISTING_CORRECTED = "property_listing_corrected"
    SUPPORT_TICKET_ADVANCED = "support_ticket_advanced"
    RETENTION_PURGED = "retention_purged"
    LOAN_TYPE_CREATED = "loan_type_created"
    LOAN_TYPE_UPDATED = "loan_type_updated"
    LOAN_TYPE_DELETED = "loan_type_deleted"
    BANK_CREATED = "bank_created"
    BANK_UPDATED = "bank_updated"
    BANK_DELETED = "bank_deleted"
    BANK_AVAILABILITY_UPDATED = "bank_availability_updated"
    AGENT_INVITE_CREATED = "agent_invite_created"
    AGENT_INVITE_REVOKED = "agent_invite_revoked"
    FINANCIAL_PRODUCT_OFFER_CREATED = "financial_product_offer_created"
    FINANCIAL_PRODUCT_OFFER_UPDATED = "financial_product_offer_updated"
    COMMISSION_ENTERED = "commission_entered"
    COMMISSION_CANCELLED = "commission_cancelled"
    FEE_CASHBACK_ENTERED = "fee_cashback_entered"
    FEE_CASHBACK_CANCELLED = "fee_cashback_cancelled"
    DOCUMENT_VERIFIED = "document_verified"
    DOCUMENT_UNVERIFIED = "document_unverified"
    PAYOUT_LINK_RECONCILED = "payout_link_reconciled"
    NOTIFICATION_BROADCAST = "notification_broadcast"
    AGENT_LEAD_EXPIRED = "agent_lead_expired"
    LEAD_ASSIGNED = "lead_assigned"
    EMPLOYEE_WORK_ASSIGNED = "employee_work_assigned"
    EMPLOYEE_TASK_REOPENED = "employee_task_reopened"
    LEAD_DETAILS_UPDATED = "lead_details_updated"
    FIELD_VISIBILITY_UPDATED = "field_visibility_updated"
    MOBILE_CHANGE_VERIFIED = "mobile_change_verified"
    MOBILE_CHANGED = "mobile_changed"
    MOBILE_CHANGE_REJECTED = "mobile_change_rejected"
    # CS-025 contact changes: ids, field and method only, never the values.
    CONTACT_CHANGED = "contact_changed"
    CONTACT_CHANGE_REQUESTED = "contact_change_requested"
    CONTACT_CHANGE_REJECTED = "contact_change_rejected"
    CONTACT_HISTORY_VIEWED = "contact_history_viewed"
    VEHICLE_ARRANGEMENT_UPDATED = "vehicle_arrangement_updated"
    BANNER_CREATED = "banner_created"
    BANNER_UPDATED = "banner_updated"
    BANNER_SUBMITTED = "banner_submitted"
    BANNER_APPROVED = "banner_approved"
    BANNER_REJECTED = "banner_rejected"
    BANNER_ARCHIVED = "banner_archived"
    BANNER_ACTIVATED = "banner_activated"
    BANNER_DELETED = "banner_deleted"
    BANNER_TEMPLATE_VERSIONED = "banner_template_versioned"
    REFERRAL_RULE_CREATED = "referral_rule_created"
    REFERRAL_RULE_UPDATED = "referral_rule_updated"
    REFERRAL_RULE_DELETED = "referral_rule_deleted"
    OFFER_CREATED = "offer_created"
    OFFER_UPDATED = "offer_updated"
    OFFER_SUBMITTED = "offer_submitted"
    OFFER_APPROVED = "offer_approved"
    OFFER_REJECTED = "offer_rejected"
    OFFER_SCHEDULED = "offer_scheduled"
    OFFER_ACTIVATED = "offer_activated"
    OFFER_EXPIRED = "offer_expired"
    OFFER_ARCHIVED = "offer_archived"
    OFFER_DELETED = "offer_deleted"
    CAMPAIGN_MEDIA_CREATED = "campaign_media_created"
    CAMPAIGN_MEDIA_UPDATED = "campaign_media_updated"
    CAMPAIGN_MEDIA_ARCHIVED = "campaign_media_archived"
    CAMPAIGN_MEDIA_DELETED = "campaign_media_deleted"
    CONTENT_BLOCK_CREATED = "content_block_created"
    CONTENT_BLOCK_UPDATED = "content_block_updated"
    CONTENT_BLOCK_PUBLISHED = "content_block_published"
    CONTENT_BLOCK_ARCHIVED = "content_block_archived"
    WEBSITE_CONTENT_CHANGED = "website_content_changed"
    LOAN_APPLICATION_UPDATED = "loan_application_updated"
    PROPERTY_DEAL_UPDATED = "property_deal_updated"
    AGENT_LEAD_RESUBMITTED = "agent_lead_resubmitted"
    AGENT_PAYOUT_DETAILS_UPDATED = "agent_payout_details_updated"
    AGENT_PAYOUT_DETAILS_DELETED = "agent_payout_details_deleted"
    AGENT_PAYOUT_DETAILS_VIEWED = "agent_payout_details_viewed"
    STAFF_TEAM_CREATED = "staff_team_created"
    STAFF_TEAM_UPDATED = "staff_team_updated"
    STAFF_TEAM_ARCHIVED = "staff_team_archived"
    STAFF_TEAM_MEMBER_ADDED = "staff_team_member_added"
    STAFF_TEAM_MEMBER_REMOVED = "staff_team_member_removed"
    TEAM_LEAD_VIEWED = "team_lead_viewed"
    TEAM_LEAD_REASSIGNED = "team_lead_reassigned"
    TEAM_TASK_REASSIGNED = "team_task_reassigned"
    TEAM_LEAD_STATUS_UPDATED = "team_lead_status_updated"
    TEAM_TASK_UPDATED = "team_task_updated"
    TEAM_NOTE_ADDED = "team_note_added"
    TEAM_TASK_VIEWED = "team_task_viewed"
    # Bulk client PII extraction (name + mobile for every client account across
    # both lines). Unlike the aggregate leads/loans/deals/agents report exports
    # -- which are counts, never row-level contact data, and intentionally
    # unaudited -- a client-roster download is a row-level PII export and is
    # recorded. Written by services/reporting.py::export_client_rows. The enum
    # label is added by migration a7c9e1b3d5f6 (ALTER TYPE audit_action), which
    # must land and the api/scheduler restart (ADR-0004) BEFORE this code ships.
    CLIENT_EXPORT_DOWNLOADED = "client_export_downloaded"
    # CS-027 contests (migration a8d0f2b4c6e9), written by services/contests.py
    # and jobs/contest_lifecycle.py: ids, statuses, counts and paise only.
    CONTEST_CREATED = "contest_created"
    CONTEST_UPDATED = "contest_updated"
    ATTENDANCE_UPDATED = "attendance_updated"
    ATTENDANCE_EXPORTED = "attendance_exported"
    CONTEST_SUBMITTED = "contest_submitted"
    CONTEST_DELETED = "contest_deleted"
    CONTEST_APPROVED = "contest_approved"
    CONTEST_REJECTED = "contest_rejected"
    CONTEST_CANCELLED = "contest_cancelled"
    CONTEST_WENT_LIVE = "contest_went_live"
    CONTEST_ENDED = "contest_ended"
    CONTEST_RECALCULATED = "contest_recalculated"
    CONTEST_FINALIZED = "contest_finalized"
    CONTEST_PRIZE_PAYOUT_REQUESTED = "contest_prize_payout_requested"
    CONTEST_PRIZE_MARKED_PAID = "contest_prize_marked_paid"
    # CS-028 Agent bulk lead submit (migration d3f5b7c9e1a2), written by
    # api/v1/agent.py once per non-dry-run upload: row counts per outcome
    # only, never a mobile, name or email.
    AGENT_LEADS_BULK_SUBMITTED = "agent_leads_bulk_submitted"
    # CS-028 per-product commission rates (migration e4a6c8d0f2b3), written by
    # services/commission_rates.py: rate / product ids, kind, bps or paise.
    COMMISSION_RATE_PROPOSED = "commission_rate_proposed"
    COMMISSION_RATE_SET = "commission_rate_set"
    COMMISSION_RATE_APPROVED = "commission_rate_approved"
    COMMISSION_RATE_REJECTED = "commission_rate_rejected"
    COMMISSION_RATE_WITHDRAWN = "commission_rate_withdrawn"
    # CS-031 payslip designation (migration f215d9e3a6b1), written by
    # services/payment_setup.py: the previous and new job title only.
    STAFF_DESIGNATION_UPDATED = "staff_designation_updated"
    # CS-033 Team Manager payroll requests (migration f217b6d0c4e9), written by
    # services/payroll_requests.py: request id, member profile id, kind, paise, status.
    PAYROLL_REQUEST_CREATED = "payroll_request_created"
    PAYROLL_REQUEST_DECIDED = "payroll_request_decided"
    # CS-034 TDS rates (migration f218c8e2a6b3), written by services/tds.py:
    # category or recipient id and the previous and new basis points.
    TDS_RATE_UPDATED = "tds_rate_updated"
    # Round 4 payroll components (migration e5c7a9b1d3f4). services/salary_advances.py
    # writes the advance id, staff profile id, amounts in paise, months and status;
    # services/statutory_profiles.py writes only the names of the changed fields,
    # never a PAN, UAN, PF number, date of birth or location value.
    SALARY_ADVANCE_CREATED = "salary_advance_created"
    SALARY_ADVANCE_CANCELLED = "salary_advance_cancelled"
    SALARY_ADVANCE_SETTLED = "salary_advance_settled"
    STAFF_STATUTORY_UPDATED = "staff_statutory_updated"
    STAFF_PERSONAL_UPDATED = "staff_personal_updated"
    # Round 4 slice 10 per-person GST (migration f219d4b6a8c1), written by
    # services/tds.py: the recipient id and the previous and new basis points.
    GST_RATE_UPDATED = "gst_rate_updated"
    # Round 4 slice 11 client Relationship Managers (migration c4e8a2d6f0b3),
    # written by services/client_relationships.py against the client profile:
    # the reason, the row source and the previous and new RM staff profile ids.
    # No actor when the system chose (first record, backfill, repair).
    CLIENT_RELATIONSHIP_MANAGER_SET = "client_relationship_manager_set"
    # Round 5 item 1 staff advance requests (migration f232a2b3c4e0), written by
    # services/salary_advance_requests.py: the staff profile id, paise, months,
    # the limit and, on approval, the advance id and months. The reason and the
    # decision note stay on the request row.
    SALARY_ADVANCE_REQUESTED = "salary_advance_requested"
    SALARY_ADVANCE_REQUEST_APPROVED = "salary_advance_request_approved"
    SALARY_ADVANCE_REQUEST_REJECTED = "salary_advance_request_rejected"
    SALARY_ADVANCE_REQUEST_CANCELLED = "salary_advance_request_cancelled"
    # Round 5 item 2 team banners (migration f234a2b3c4e2), written by
    # services/team_banners.py against the banner: the creator kind, status and
    # version; creation by a Main or Additional Admin records auto_approved.
    TEAM_BANNER_CREATED = "team_banner_created"
    TEAM_BANNER_UPDATED = "team_banner_updated"
    TEAM_BANNER_WITHDRAWN = "team_banner_withdrawn"
    TEAM_BANNER_APPROVED = "team_banner_approved"
    TEAM_BANNER_REJECTED = "team_banner_rejected"
    # Round 6 S5 Admin staff overview (migration f236a2b3c4e4), written by
    # services/staff_overview.py on every read: the target staff profile id and
    # the names of the sections returned, never a value from them.
    STAFF_OVERVIEW_VIEWED = "staff_overview_viewed"
    # Round 6 S8 field-work chain (migration f238a2b3c4e6), written by
    # services/field_work.py against the task: the request (and whether its
    # approval was skipped), the Telecaller's Team Manager's decision, a later
    # skip by the scheduler, the Officers' Team Manager's pick and completion.
    # The rejection reason stays on the task row, never in the audit detail.
    FIELD_WORK_REQUESTED = "field_work_requested"
    FIELD_WORK_APPROVED = "field_work_approved"
    FIELD_WORK_REJECTED = "field_work_rejected"
    FIELD_WORK_APPROVAL_SKIPPED = "field_work_approval_skipped"
    FIELD_WORK_ASSIGNED = "field_work_assigned"
    FIELD_WORK_COMPLETED = "field_work_completed"


_ev = lambda x: [e.value for e in x]  # noqa: E731
audit_action_enum = ENUM(AuditAction, name="audit_action", create_type=False, values_callable=_ev)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # NULL = acted by a scheduler job, not a person. See module docstring.
    actor_uuid: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True
    )
    # Denormalized on purpose: the actor's role at the moment they acted. Reading
    # it back off the profile tables would show today's role, not the one they
    # held then, and a demoted or deleted actor would silently rewrite history.
    actor_role: Mapped[str | None] = mapped_column(Text, nullable=True)
    action: Mapped[AuditAction] = mapped_column(audit_action_enum, nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_uuid: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    business_line: Mapped[str | None] = mapped_column(business_line_enum, nullable=True)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )
