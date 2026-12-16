"""Field-work approval chain schemas (round 6 S8).

A Telecaller's field-work request goes to their Team Manager for approval,
then to an Officers' Team Manager who picks the officer, then to the officer.
Everyone in that chain reads the same timeline: who did each step and when.
No client name, mobile or document appears here; the lead is named by its
reference number only.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# Every task status, including the three the chain adds (migration
# f238a2b3c4e6). The Telecaller, Admin and manager reads use this list.
TaskStatusLiteral = Literal[
    "unassigned",
    "assigned",
    "in_progress",
    "completed",
    "cancelled",
    "blocked",
    "awaiting_manager_approval",
    "awaiting_officer_assignment",
    "rejected",
]
FieldWorkTaskTypeLiteral = Literal["document_collection", "property_visit", "background_check"]
# not_required: a task raised before the chain existed.
# skipped: the Telecaller had no Team Manager who could approve.
FieldWorkApprovalLiteral = Literal["not_required", "pending", "approved", "rejected", "skipped"]
REJECTION_REASON_MAX = 500


class FieldWorkPersonRead(BaseModel):
    """A person in the chain, by name and staff code only."""

    name: str | None = None
    staff_code: str | None = None


class FieldWorkTimelineRead(BaseModel):
    """Who did each step of a field-work request, and when.

    ``assigned_automatically`` is true when the round-robin assigned the
    officer (no Officers' Team Manager, or none within 24 hours).
    ``assignment_due_at`` is when an Officers' Team Manager's time to pick
    ends; it stays set afterwards as history.
    """

    status: TaskStatusLiteral
    requested_at: datetime
    requested_by: FieldWorkPersonRead | None = None
    approval: FieldWorkApprovalLiteral
    approval_decided_at: datetime | None = None
    approval_decided_by: FieldWorkPersonRead | None = None
    rejection_reason: str | None = None
    assignment_due_at: datetime | None = None
    assigned_at: datetime | None = None
    assigned_by: FieldWorkPersonRead | None = None
    assigned_automatically: bool = False
    assigned_to: FieldWorkPersonRead | None = None
    completed_at: datetime | None = None


class FieldWorkRow(BaseModel):
    """A field-work request as a Team Manager in its chain sees it."""

    id: UUID
    lead_uuid: UUID
    lead_ref: str | None = None
    business_line: Literal["loans", "real_estate"]
    product_id: UUID | None = None
    product_label: str | None = None
    task_type: FieldWorkTaskTypeLiteral
    status: TaskStatusLiteral
    notes: str | None = None
    due_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    timeline: FieldWorkTimelineRead
    # What the caller may do now (the server re-checks on every action).
    can_review: bool = False
    can_assign: bool = False


class FieldWorkOfficerChoice(BaseModel):
    """An active officer of the caller's own Officer team in one department."""

    staff_profile_uuid: UUID
    first_name: str
    last_name: str
    staff_code: str
    business_line: Literal["loans", "real_estate"]
    loan_specialty_id: UUID | None = None
    loan_specialty_label: str | None = None
    open_tasks: int = 0


class FieldWorkQueueResponse(BaseModel):
    """The caller's field-work queues.

    ``approvals``: requests from the caller's Telecallers waiting for approval.
    ``assignments``: approved requests waiting for an officer from the
    caller's Officer team. ``recent``: other requests in the caller's chain,
    newest change first (at most 50).
    """

    approvals: list[FieldWorkRow] = Field(default_factory=list)
    assignments: list[FieldWorkRow] = Field(default_factory=list)
    officers: list[FieldWorkOfficerChoice] = Field(default_factory=list)
    recent: list[FieldWorkRow] = Field(default_factory=list)


class FieldWorkRejectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # 3-500 characters without phone numbers or email addresses; checked by
    # the service so the 422 names this field with a readable message.
    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=REJECTION_REASON_MAX)
    ] = ""


class FieldWorkAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    officer_staff_profile_uuid: UUID
