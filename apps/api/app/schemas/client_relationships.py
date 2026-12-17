"""Relationship Managers for Clients (client feedback round 4, slice 11).

What each audience sees:

- the Main Admin: a client profile's RM (name, staff code) and the eligible
  RMs on its department with their client counts;
- the assigned RM: their clients' name, customer code, mobile and department,
  record counts and statuses, read-only record rows (references, statuses,
  products, dates) and follow-up notes. Never KYC, documents, PAN, bank
  details, form answers or third-party contacts;
- the Client: their own RM's name and staff code per department, never a
  phone number or email.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.sub_admin_access import AccessLine

ClientRelationshipSourceLiteral = Literal["auto", "agent", "admin"]
ClientRecordKind = Literal[
    "lead",
    "loan_application",
    "property_deal",
    "service_enquiry",
    "property_enquiry",
    "referral",
]
# The record kinds counted as a Client's activity (referrals are listed in the
# detail but do not count towards the latest status).
ClientActivityKind = Literal[
    "lead", "loan_application", "property_deal", "service_enquiry", "property_enquiry"
]


class ClientRelationshipManagerName(BaseModel):
    """A Relationship Manager as Admins see them: profile id, name, code."""

    staff_profile_id: UUID
    name: str | None
    staff_code: str


class ClientRelationshipManagerRead(BaseModel):
    client_profile_id: UUID
    business_line: AccessLine
    relationship_manager: ClientRelationshipManagerName | None
    source: ClientRelationshipSourceLiteral | None = None
    assigned_at: datetime | None = None


class ClientRelationshipManagerOption(BaseModel):
    """An active Sub Admin with a Relationship Manager grant on the client's
    department, with how many clients they already have there."""

    staff_profile_id: UUID
    name: str | None
    staff_code: str
    client_count: int
    current: bool


class ClientRelationshipManagerOptions(ClientRelationshipManagerRead):
    options: list[ClientRelationshipManagerOption]


class ClientRelationshipManagerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # A Sub Admin with an active Relationship Manager grant on the client
    # profile's department; null removes the client's Relationship Manager.
    sub_admin_profile_id: UUID | None


class MyRelationshipManager(BaseModel):
    """The Client's own Relationship Manager on one department: display name
    and staff code only (no phone number or email)."""

    business_line: AccessLine
    name: str | None
    staff_code: str


class RelationshipClient(BaseModel):
    """A client assigned to the calling Relationship Manager."""

    id: UUID
    name: str | None
    customer_code: str
    mobile: str
    business_line: AccessLine
    lead_count: int
    application_count: int
    deal_count: int
    enquiry_count: int
    latest_kind: ClientActivityKind | None
    latest_status: str | None
    latest_at: datetime | None
    assigned_at: datetime


class RelationshipClientList(BaseModel):
    clients: list[RelationshipClient]
    total: int


class RelationshipClientRecord(BaseModel):
    """One read-only record of an assigned client: a lead (``LD-``), loan
    application (``LN-``), property deal (``RE-``), credit-card or insurance
    enquiry (``CC-``/``IN-``), property enquiry or referral (no reference)."""

    kind: ClientRecordKind
    id: UUID
    ref: Annotated[str | None, Field(examples=["LN-00000123"])]
    business_line: AccessLine
    status: str
    product_label: str | None
    created_at: datetime
    updated_at: datetime | None


class RelationshipClientRecords(BaseModel):
    client: RelationshipClient
    records: list[RelationshipClientRecord]
