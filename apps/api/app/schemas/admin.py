"""Admin provisioning schemas — staff create + agent-application approval queue."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.core.lead_reference import LeadRef
from app.core.record_reference import ApplicationRef, DealRef
from app.schemas.client_relationships import ClientRelationshipManagerName
from app.schemas.field_issues import FieldIssue, located_errors
from app.schemas.field_work import TaskStatusLiteral
from app.schemas.financial_products import FormAnswers, ProductFormDefinition
from app.schemas.lead_progress import LeadProgressLiteral
from app.schemas.loan_information import LoanDetailsRead
from app.schemas.profile_metadata import RoleProfileRead
from app.schemas.sub_admin_access import (
    GrantList,
    RelationshipManagerRead,
    SubAdminAccess,
    SubAdminTeamLink,
    validate_grants,
)
from app.schemas.telecaller import LeadOfficerRead

# ---------------------------------------------------------------------------
# Staff provisioning
# ---------------------------------------------------------------------------

StaffRoleLiteral = Literal["admin", "sub_admin", "telecaller", "employee"]
StaffFeatureLiteral = Literal["payout_requests"]


class StaffCreateRequest(BaseModel):
    first_name: Annotated[str, Field(min_length=1, max_length=100)]
    last_name: Annotated[str, Field(min_length=1, max_length=100)]
    mobile: Annotated[str, Field(pattern=r"^\+[1-9]\d{6,14}$")]
    email: EmailStr
    role: StaffRoleLiteral
    # admin/sub_admin are platform-scoped (business_line omitted); telecaller
    # and employee are line-scoped (loans, real_estate, or both is required).
    business_line: Literal["loans", "real_estate", "both"] | None = None
    loan_specialty_id: UUID | None = None
    sub_admin_grants: Annotated[GrantList, AfterValidator(validate_grants)] | None = None

    @field_validator("email")
    @classmethod
    def email_normalize(cls, v: str) -> str:
        return v.strip().lower()

    @model_validator(mode="after")
    def check_business_line_matches_role(self) -> StaffCreateRequest:
        if self.sub_admin_grants is not None and self.role != "sub_admin":
            raise located_errors(
                [FieldIssue(("sub_admin_grants",), "Only Sub Admins may receive dashboard grants.")]
            )
        if self.loan_specialty_id is not None and (
            self.role not in ("telecaller", "employee")
            or self.business_line not in ("loans", "both")
        ):
            raise located_errors(
                [
                    FieldIssue(
                        ("loan_specialty_id",),
                        "Only Loans or dual-line Telecallers and Officers may have a product "
                        "specialty.",
                    )
                ]
            )
        if self.role in ("admin", "sub_admin"):
            if self.business_line is not None:
                raise located_errors(
                    [
                        FieldIssue(
                            ("business_line",),
                            "Platform Admin staff must not provide a business_line.",
                        )
                    ]
                )
        else:
            if self.business_line is None:
                raise located_errors([FieldIssue(("business_line",), "Choose a department.")])
        return self


class StaffCreateResponse(BaseModel):
    loan_specialty_id: UUID | None = None
    first_name: str
    last_name: str
    mobile: str
    role: StaffRoleLiteral
    business_line: Literal["loans", "real_estate", "both"] | None
    staff_code: str
    # The provisioned identity, so the console can immediately mint a first-login
    # invite link for it. An account UUID an Admin can already read from the
    # directory, not new exposure.
    auth_user_uuid: UUID
    # Shown once, never persisted/logged. None when attaching a staff role to an
    # account that already had a working password (their credentials are unchanged).
    temp_password: str | None


class StaffAccessEntry(BaseModel):
    staff_profile_uuid: UUID
    first_name: str
    last_name: str
    staff_code: str
    role: Literal["admin", "sub_admin"]
    is_primary_admin: bool
    features: list[StaffFeatureLiteral]
    sub_admin_access: SubAdminAccess | None = None
    suspended: bool = False
    live_teams: list[SubAdminTeamLink] = Field(default_factory=list)


class StaffAccessListResponse(BaseModel):
    entries: list[StaffAccessEntry]
    additional_admin_limit: int = 3
    additional_admin_count: int


class StaffFeatureUpdateRequest(BaseModel):
    feature: StaffFeatureLiteral
    enabled: bool


class StaffSpecialtyUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    loan_specialty_id: UUID | None


# ---------------------------------------------------------------------------
# Agent application approval queue
# ---------------------------------------------------------------------------


class AgentApplicationRead(BaseModel):
    id: UUID
    first_name: str | None
    last_name: str | None
    mobile: str | None
    email: str | None  # additive: rows predating migration c1d2e3f4a5b6 have none
    business_line: Literal["loans", "real_estate"]
    rera_code: str | None
    status: Literal["pending", "approved", "rejected"]
    created_at: datetime
    # Approved applications: the Agent profile and its Relationship Manager.
    agent_profile_id: UUID | None = None
    relationship_manager: RelationshipManagerRead | None = None


class AgentApplicationListResponse(BaseModel):
    applications: list[AgentApplicationRead]


AgentDocumentTypeLiteral = Literal["aadhaar_front", "aadhaar_back", "pan", "photo"]


class AgentApplicationDocument(BaseModel):
    doc_type: AgentDocumentTypeLiteral
    # 5-minute presigned GET, minted fresh per request — never persisted, so a
    # stale copy of this response can't leak a working download link later.
    download_url: str


class AgentApplicationDetailRead(AgentApplicationRead):
    documents: list[AgentApplicationDocument]
    # Staff-only reviewer context, only ever set on reject — never surfaced
    # on the applicant-facing side of this table.
    review_note: str | None = None


class AgentApproveResponse(BaseModel):
    agent_code: str
    business_line: Literal["loans", "real_estate"]
    temp_password: str | None  # None when reusing an already-credentialed account


class AgentRejectRequest(BaseModel):
    note: Annotated[str, Field(min_length=1, max_length=1000)]


class AdminAccountDeleteRequest(BaseModel):
    """FR-17.4 — Admin removal of a suspicious account. Unlike AgentRejectRequest.note
    above, this reason IS persisted (AuthEvent.detail.reason)."""

    reason: Annotated[str, Field(min_length=1, max_length=1000)]


class AdminClientProfileRead(BaseModel):
    id: UUID
    business_line: Literal["loans", "real_estate"]
    customer_code: str
    status: Literal["active", "inactive", "pending", "suspended"]
    created_at: datetime
    updated_at: datetime
    # Round 4 slice 11: the profile's Relationship Manager (name and staff
    # code), if any.
    relationship_manager: ClientRelationshipManagerName | None = None


class AdminUserRead(BaseModel):
    role_profiles: list[RoleProfileRead] = Field(default_factory=list)
    id: UUID
    first_name: str
    last_name: str
    mobile: str | None
    email: EmailStr | None
    status: Literal["active", "suspended", "pending_password_reset", "soft_deleted"]
    roles: list[Literal["admin", "sub_admin", "agent", "telecaller", "employee", "client"]]
    client_profiles: list[AdminClientProfileRead]
    created_at: datetime
    last_login_at: datetime | None


class AdminUserListResponse(BaseModel):
    users: list[AdminUserRead]
    total: int
    # True when this Admin's delegated access leaves staff accounts out of the
    # directory, so a staff-only view can say why it is empty.
    staff_excluded: bool = False


class AdminUserStatusUpdateRequest(BaseModel):
    status: Literal["active", "suspended"]
    reason: Annotated[str, Field(min_length=1, max_length=1000)]


# ---------------------------------------------------------------------------
# Lead assignment (Telecaller Dashboard slice 1 — minimal, no admin queue UI yet)
# ---------------------------------------------------------------------------


class AdminLeadRead(BaseModel):
    id: UUID
    lead_ref: LeadRef
    name: str | None
    mobile: str
    business_line: Literal["loans", "real_estate"]
    origin: Literal["direct", "agent"]
    created_at: datetime
    # CS-028: Agent resubmissions after the window ended (0 / null when never).
    resubmit_count: int = 0
    last_resubmitted_at: datetime | None = None
    # Round 4 lead list filters (see AdminAssignedLeadRead).
    product_id: UUID | None = None
    product_label: str | None = None
    agent_expired_at: datetime | None = None
    reassign_count: int = 0
    last_reassigned_at: datetime | None = None
    officer: LeadOfficerRead | None = None
    # Round 6 S10b: the progress people see, derived from the lead's loan
    # applications, latest decisive call and hand-overs (services/lead_progress.py).
    lead_progress: LeadProgressLiteral
    # A negative call after the loan was disbursed or closed (or the lead
    # converted): the progress stays and the lead needs a look.
    needs_review: bool = False


class AdminAssignedLeadRead(BaseModel):
    id: UUID
    lead_ref: LeadRef
    name: str | None
    mobile: str
    business_line: Literal["loans", "real_estate"]
    origin: Literal["direct", "agent"]
    status: Literal["assigned", "working"]
    assigned_telecaller_staff_profile_uuid: UUID | None
    assigned_telecaller_name: str | None
    assigned_telecaller_staff_code: str | None
    created_at: datetime
    updated_at: datetime
    # CS-028: Agent resubmissions after the window ended (0 / null when never).
    resubmit_count: int = 0
    last_resubmitted_at: datetime | None = None
    # Round 4 lead list filters: the lead's stored product, when the Agent's
    # window ended (null while it runs, or for a direct lead), how often and
    # when the lead moved to a Telecaller after a hand-over, and the Officer
    # of its latest non-cancelled task (name and staff code only).
    product_id: UUID | None = None
    product_label: str | None = None
    agent_expired_at: datetime | None = None
    reassign_count: int = 0
    last_reassigned_at: datetime | None = None
    officer: LeadOfficerRead | None = None
    # Round 6 S10b (see AdminLeadRead).
    lead_progress: LeadProgressLiteral
    needs_review: bool = False


# ---------------------------------------------------------------------------
# Field tasks (Telecaller Dashboard slice 2 — unassigned pool, minimal admin
# endpoints only, no queue UI yet)
# ---------------------------------------------------------------------------


class AdminTaskRead(BaseModel):
    id: UUID
    lead_uuid: UUID
    raised_by_staff_profile_uuid: UUID
    assigned_employee_profile_uuid: UUID | None
    lead_name: str | None
    lead_mobile: str
    raised_by_telecaller_name: str | None
    assigned_employee_name: str | None
    business_line: Literal["loans", "real_estate"]
    task_type: Literal["document_collection", "property_visit", "background_check"]
    status: TaskStatusLiteral
    outcome: Literal["clear", "flagged", "inconclusive"] | None
    notes: str | None
    due_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AdminEmployeeRead(BaseModel):
    id: UUID
    staff_code: str
    business_line: Literal["loans", "real_estate", "both"]
    first_name: str
    last_name: str


# ---------------------------------------------------------------------------
# Loan applications (Loan Lifecycle Progression slice — platform-wide list +
# override, on top of the same shared progress-update endpoint telecallers use)
# ---------------------------------------------------------------------------

LoanStatusLiteral = Literal[
    "new",
    "assigned",
    "contacted",
    "docs_collected",
    "submitted_to_bank",
    "under_review",
    "sanctioned",
    "agreement_collected",
    "agreement_submitted_to_bank",
    "disbursed",
    "closed",
    "rejected",
    "on_hold",
]


class AdminLoanApplicationRead(BaseModel):
    details: LoanDetailsRead | None = None
    id: UUID
    application_ref: ApplicationRef
    lead_uuid: UUID
    customer_code: str
    loan_type_id: UUID
    loan_type_label: str
    bank_id: UUID | None
    bank_name: str | None
    business_line: Literal["loans", "real_estate"]
    status: LoanStatusLiteral
    status_reason: str | None
    amount_requested: Decimal | None
    amount_sanctioned: Decimal | None
    interest_rate: Decimal | None
    processing_fee: Decimal | None
    fee_outcome: Literal["waived", "cashback", "none"] | None
    opened_at: datetime
    closed_at: datetime | None
    form_version: int | None
    form_schema_snapshot: ProductFormDefinition | None
    form_answers: FormAnswers | None


class AdminLoanApplicationListResponse(BaseModel):
    applications: list[AdminLoanApplicationRead]


# ---------------------------------------------------------------------------
# Property deals (Real Estate Deal Lifecycle Progression)
# ---------------------------------------------------------------------------

PropertyDealStatusLiteral = Literal[
    "new",
    "contacted",
    "site_visit_done",
    "negotiation",
    "booked",
    "agreement_signed",
    "closed",
    "rejected",
    "on_hold",
]


class AdminPropertyDealRead(BaseModel):
    id: UUID
    deal_ref: DealRef
    lead_uuid: UUID
    customer_code: str
    property_title: str
    business_line: Literal["loans", "real_estate"]
    status: PropertyDealStatusLiteral
    status_reason: str | None
    price_quoted: Decimal | None
    booking_amount: Decimal | None
    site_visit_uuid: UUID | None
    opened_at: datetime
    closed_at: datetime | None


class AdminPropertyDealListResponse(BaseModel):
    deals: list[AdminPropertyDealRead]


# ---------------------------------------------------------------------------
# Composed home (Admin Dashboard slice 1) — aggregates the cross-domain
# approval queue plus pipeline/queue counts into one payload, following the
# SubAdminHomeResponse convention. Not a shared schema with sub_admin's
# PendingApprovalItem: the two field shapes match today by coincidence, but
# sharing one OpenAPI component across two role contracts would let a Sub
# Admin rename silently break the Admin client.
# ---------------------------------------------------------------------------


class AdminPendingItem(BaseModel):
    """An agent application, banner, or property listing awaiting Admin review."""

    id: UUID
    kind: Literal["agent_application", "banner", "property_submission"]
    title: str
    business_line: str
    submitted_at: datetime


class AdminHomeResponse(BaseModel):
    # Merged, newest-first, capped at _PENDING_QUEUE_LIMIT. The three counts
    # below are UNCAPPED so the UI can render "showing N of total".
    pending_review: list[AdminPendingItem]

    pending_agent_applications_count: int
    pending_banners_count: int
    pending_property_submissions_count: int

    open_loan_applications_count: int
    open_property_deals_count: int

    unassigned_leads_count: int
    unassigned_tasks_count: int
    payouts_awaiting_approval_count: int
    referrals_awaiting_payout_count: int
