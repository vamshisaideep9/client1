"""Admin supervision and authority contracts."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    action: str
    scope: Literal["platform", "loans", "real_estate"]


class Capability(BaseModel):
    action: str
    label: str
    scopes: list[str]


class AdminSummary(BaseModel):
    id: UUID
    name: str
    active: bool
    legacy: bool
    version: int
    reviewed: bool
    grants: list[Grant]


class RosterEntry(BaseModel):
    id: UUID
    name: str
    staff_code: str
    supervisor_id: UUID
    status: str
    access_status: str
    version: int


class HierarchyRead(BaseModel):
    managed: bool
    is_main: bool
    main_id: UUID
    admins: list[AdminSummary]
    roster: list[RosterEntry]
    catalogue: list[Capability]
    powers: list[Grant]
    enforced: bool


class VersionedChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)


class GrantUpdate(VersionedChange):
    grants: list[Grant] = Field(max_length=1000)


class Transfer(VersionedChange):
    supervisor_id: UUID


class StaffStatus(VersionedChange):
    status: Literal["active", "suspended"]
    reason: str = Field(min_length=1, max_length=240)


class ReturnRoster(BaseModel):
    versions: dict[UUID, int]
