"""Employee field-task schemas (list/detail, status+outcome update, home summary)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.field_work import FieldWorkTimelineRead
from app.schemas.product_dashboards import ProductRef, ProductTaskCount
from app.schemas.profile_metadata import TaskStaffRead
from app.schemas.telecaller import (
    STAFF_NOTE_MAX_CHARS,
    CallDispositionLiteral,
    InterestLevelLiteral,
    LeadFacets,
    LeadReferrerRead,
    LoanStatusLiteral,
    ManagerNoteRead,
)

TaskTypeLiteral = Literal["document_collection", "property_visit", "background_check"]
# 'unassigned' intentionally excluded: tasks_rls never surfaces an unassigned
# task to an Employee before the automatic assignment service selects them.
TaskStatusLiteral = Literal["assigned", "in_progress", "completed", "cancelled", "blocked"]
BgCheckOutcomeLiteral = Literal["clear", "flagged", "inconclusive"]

# Fixed vocabulary enforced at the API layer; the DB column stays free TEXT
# per the ERD. Matches the labels already used in the public apply-form KYC tiles.
DocTypeLiteral = Literal[
    "aadhaar_front",
    "aadhaar_back",
    "pan",
    "salary_slip",
    "bank_statement",
    "sale_deed",
    "photo",
    "other",
]
DocContentTypeLiteral = Literal["image/jpeg", "image/png", "image/webp", "application/pdf"]
FeedbackContentTypeLiteral = Literal["image/jpeg", "image/png", "image/webp", "application/pdf"]


class EmployeeTaskRead(TaskStaffRead):
    id: UUID
    lead_uuid: UUID
    lead_name: str | None = None
    lead_mobile: str | None = None
    lead_contact_mode: Literal["allow", "deny", "share_link"]
    business_line: Literal["loans", "real_estate"]
    # The task's product, from its lead's stored product; null when unknown
    # and always on real estate.
    product_id: UUID | None = None
    product_label: str | None = None
    task_type: TaskTypeLiteral
    status: TaskStatusLiteral
    outcome: BgCheckOutcomeLiteral | None
    notes: str | None
    due_at: datetime | None
    created_at: datetime
    updated_at: datetime
    # Lead context for filtering the task list: the lead's latest call outcome
    # and interest, its loan application statuses, and who referred it.
    lead_last_disposition: CallDispositionLiteral | None = None
    lead_last_interest_level: InterestLevelLiteral | None = None
    lead_loan_statuses: list[LoanStatusLiteral] = Field(default_factory=list)
    # Products, banks and property facts of the lead (CS-023 list filters).
    lead_facets: LeadFacets = Field(default_factory=LeadFacets)
    # Absent when Admin hides the "Referred by" field; null when nobody referred.
    lead_referrer: LeadReferrerRead | None = None
    # Detail only: notes from the Employee's Sub Admin manager (CS-020).
    manager_notes: list[ManagerNoteRead] = Field(default_factory=list)
    # Round 6 S8: the field-work chain timeline (who requested, approved and
    # assigned the task, and when).
    field_work: FieldWorkTimelineRead | None = None


class EmployeeTaskUpdate(BaseModel):
    status: TaskStatusLiteral | None = None
    notes: Annotated[str | None, Field(default=None, max_length=STAFF_NOTE_MAX_CHARS)] = None
    outcome: BgCheckOutcomeLiteral | None = None

    @model_validator(mode="after")
    def _at_least_one_field(self) -> EmployeeTaskUpdate:
        if self.status is None and self.notes is None and self.outcome is None:
            raise ValueError("Provide at least one of status, notes, or outcome.")
        return self


class EmployeeTaskReopen(BaseModel):
    reason: Annotated[str, Field(min_length=3, max_length=500)]

    @model_validator(mode="after")
    def validate_reason(self) -> EmployeeTaskReopen:
        from app.schemas.mobile_change import _normalize_pii_free

        self.reason = _normalize_pii_free(self.reason)
        if len(self.reason) < 3:
            raise ValueError("Explain why this task should be reopened.")
        return self


class EmployeeHomeResponse(BaseModel):
    tasks_today: list[EmployeeTaskRead]
    overdue_count: int
    counts_by_type: dict[str, int]
    counts_by_status: dict[str, int]
    # The caller's own product specialty (null when unspecialised).
    specialty: ProductRef | None = None
    # The caller's own Loans field tasks by product, specialty first.
    product_counts: list[ProductTaskCount] = Field(default_factory=list)


class TaskDocumentPresignRequest(BaseModel):
    doc_type: DocTypeLiteral
    content_type: DocContentTypeLiteral


class TaskDocumentPresignResponse(BaseModel):
    object_key: str
    upload_url: str
    fields: dict[str, str]
    max_bytes: int


class TaskDocumentCreate(BaseModel):
    doc_type: DocTypeLiteral
    object_key: Annotated[str, Field(max_length=600)]


class TaskDocumentRead(BaseModel):
    id: UUID
    doc_type: str
    verified: bool
    review_note: str | None
    uploaded_at: datetime
    download_url: str


class TaskFeedbackMediaPresignRequest(BaseModel):
    content_type: FeedbackContentTypeLiteral


class TaskFeedbackMediaPresignResponse(BaseModel):
    object_key: str
    upload_url: str
    fields: dict[str, str]
    max_bytes: int


class TaskFeedbackMediaCreate(BaseModel):
    object_key: Annotated[str, Field(max_length=600)]
    content_type: FeedbackContentTypeLiteral


class TaskFeedbackMediaRead(BaseModel):
    id: UUID
    kind: Literal["image", "document"]
    content_type: FeedbackContentTypeLiteral
    size_bytes: int
    created_at: datetime
    preview_url: str | None
    download_url: str
