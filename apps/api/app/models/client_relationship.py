"""A client profile's one Relationship Manager (client feedback round 4, slice 11).

One row per assigned client profile (the primary key), so a Client has at
most one Relationship Manager per department. ``business_line`` copies the
client profile's department for RLS; a trigger keeps it equal to the profile
and immutable, and checks that the manager is a Sub Admin (migration
``c4e8a2d6f0b3``). No row means no Relationship Manager.

Writes: the Main Admin (RLS) and the owner-session assignment service
(``services/client_relationships.py``). A Sub Admin reads only their own rows
while they hold an active Relationship Manager grant on the department; a
Client reads their card through ``my_client_relationship_managers()``.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.user import business_line_enum


class ClientRelationshipSource(enum.StrEnum):
    # The system picked the least-loaded Relationship Manager.
    AUTO = "auto"
    # The Agent who introduced the Client: the Client gets that Agent's RM.
    AGENT = "agent"
    # The Main Admin chose (``assigned_by`` is required).
    ADMIN = "admin"


class ClientRelationshipManager(Base):
    __tablename__ = "client_relationship_managers"
    __table_args__ = (
        CheckConstraint(
            "business_line::text IN ('loans', 'real_estate')", name="business_line_operational"
        ),
        CheckConstraint("source IN ('auto', 'agent', 'admin')", name="valid_source"),
        CheckConstraint("source <> 'admin' OR assigned_by IS NOT NULL", name="admin_actor"),
        Index(
            "ix_client_relationship_managers_staff_line",
            "staff_profile_uuid",
            "business_line",
            "assigned_at",
        ),
    )

    client_profile_uuid: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("client_profiles.id", ondelete="CASCADE"),
        primary_key=True,
    )
    staff_profile_uuid: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("staff_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    business_line: Mapped[str] = mapped_column(business_line_enum, nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(10), nullable=False)
