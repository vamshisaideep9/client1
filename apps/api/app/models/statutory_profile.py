"""Payroll statutory details for a staff member (round 4). Payroll service only.

PAN is stored encrypted with the payment-destination key (``app.core.field_crypto``,
``PAYOUT_DETAILS_ENCRYPTION_KEY``), bound to this row and its version, plus a
masked form (``ABCDE****F``) for display. The full PAN is write-only through the
API. Gender is not stored here: payslips reuse ``auth_users.gender``.
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StaffStatutoryProfile(Base):
    __tablename__ = "staff_statutory_profiles"

    staff_profile_uuid: Mapped[UUID] = mapped_column(
        ForeignKey("staff_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    pan_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    pan_masked: Mapped[str | None] = mapped_column(String(10))
    pan_version: Mapped[UUID | None]
    aadhaar_last_four: Mapped[str | None] = mapped_column(String(4))
    uan: Mapped[str | None] = mapped_column(String(12))
    pf_number: Mapped[str | None] = mapped_column(String(30))
    date_of_birth: Mapped[date | None]
    work_location: Mapped[str | None] = mapped_column(String(120))
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
