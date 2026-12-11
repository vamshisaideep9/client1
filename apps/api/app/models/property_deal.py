"""Real estate line — the property_deals purchase-pipeline journey.

property_deals is the real-estate analogue of loan_applications (models/loan.py):
a staff-driven, trackable record distinct from the existing client-initiated
request forms enquiries/site_visits, which stay untouched. status is the
client-visible deal-progression axis, separate from leads.status (internal
lead-ownership, never shown to the client). Terms are informational-only
(price_quoted/booking_amount) — the platform never collects property payment
(SRS: mediator positioning), so there is no sanctioned-amount/disbursement
concept here the way loans has one.
"""

import builtins
import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric, Text, text
from sqlalchemy.dialects.postgresql import ENUM, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.record_reference import format_deal_ref
from app.db.base import Base
from app.models.profile import ClientProfile
from app.models.property import Property
from app.models.site_visit import SiteVisit
from app.models.user import business_line_enum


class PropertyDealStatus(enum.StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    SITE_VISIT_DONE = "site_visit_done"
    NEGOTIATION = "negotiation"
    BOOKED = "booked"
    AGREEMENT_SIGNED = "agreement_signed"
    CLOSED = "closed"
    REJECTED = "rejected"
    ON_HOLD = "on_hold"


_ev = lambda x: [e.value for e in x]  # noqa: E731
property_deal_status_enum = ENUM(
    PropertyDealStatus, name="property_deal_status", create_type=False, values_callable=_ev
)


class PropertyDeal(Base):
    __tablename__ = "property_deals"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Human-readable reference number (``deal_ref`` below), assigned by the
    # property_deals_deal_number_seq default and immutable (trigger).
    deal_number: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        unique=True,
        server_default=text("nextval('property_deals_deal_number_seq'::regclass)"),
    )
    lead_uuid: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("leads.id"), nullable=False
    )
    client_profile_uuid: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("client_profiles.id"), nullable=False
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("properties.id"), nullable=False
    )
    business_line: Mapped[str] = mapped_column(business_line_enum, nullable=False)
    site_visit_uuid: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("site_visits.id", ondelete="SET NULL"), nullable=True
    )
    # Explicit precision/scale (not bare Numeric): an unconstrained NUMERIC round-trips
    # through asyncpg as a Decimal in scientific notation for whole-rupee values
    # (e.g. "5E+5" instead of "500000.00"), which is wrong to hand a client verbatim.
    price_quoted: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    booking_amount: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    status: Mapped[PropertyDealStatus] = mapped_column(
        property_deal_status_enum, nullable=False, default=PropertyDealStatus.NEW
    )
    status_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # CS-027 stage markers, set once when `status` first reaches the stage or a
    # later one, CLOSED included (a closed deal went through every stage; the
    # side branches never stamp). The closed stage itself is `closed_at` with
    # status CLOSED. Contest scoring counts a deal by the moment it reached its
    # counted stage.
    site_visit_done_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    booked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    agreement_signed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    property: Mapped["Property"] = relationship("Property")
    client_profile: Mapped["ClientProfile"] = relationship("ClientProfile")
    site_visit: Mapped[Optional["SiteVisit"]] = relationship("SiteVisit")

    # ``builtins.property``: the ``property`` relationship above shadows the name.
    @builtins.property
    def deal_ref(self) -> str:
        """``RE-00000123``: for the owning client and staff who can read it."""
        return format_deal_ref(self.deal_number)


class PropertyDealStatusHistory(Base):
    """One stage change of a property deal (migration f231a2b3c4df).

    Written only by the ``trg_property_deal_status_history`` database trigger
    (``source='live'``) or the migration's milestone backfill
    (``source='backfill'``). The API role can only read it; no service inserts
    or edits rows. ``actor_role`` is the session role at the change, ``None``
    for bypass-session writes and backfilled rows.
    """

    __tablename__ = "property_deal_status_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    deal_uuid: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("property_deals.id", ondelete="CASCADE"), nullable=False
    )
    business_line: Mapped[str] = mapped_column(business_line_enum, nullable=False)
    from_status: Mapped[PropertyDealStatus | None] = mapped_column(
        property_deal_status_enum, nullable=True
    )
    to_status: Mapped[PropertyDealStatus] = mapped_column(property_deal_status_enum, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_user_uuid: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    source: Mapped[str] = mapped_column(Text, nullable=False)
