"""User-entered TDS and GST rates for Agent and Client payouts (CS-034, round 4).

Finance service only.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TdsRate(Base):
    __tablename__ = "tds_rates"

    business_line: Mapped[str] = mapped_column(String(12), primary_key=True)
    category: Mapped[str] = mapped_column(String(20), primary_key=True)
    rate_bps: Mapped[int]
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TdsOverride(Base):
    __tablename__ = "tds_overrides"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("auth_users.id", ondelete="CASCADE"), primary_key=True
    )
    business_line: Mapped[str] = mapped_column(String(12), primary_key=True)
    rate_bps: Mapped[int]
    note: Mapped[str] = mapped_column(String(240))
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PersonGstRate(Base):
    """A person's GST rate for one department (client feedback round 4, slice 10).

    No row means 0 %. The rate is applied with TDS when a payout is authorized and
    the amount is recorded on the payout, so changing it never alters history.
    """

    __tablename__ = "person_gst_rates"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("auth_users.id", ondelete="CASCADE"), primary_key=True
    )
    business_line: Mapped[str] = mapped_column(String(12), primary_key=True)
    rate_bps: Mapped[int]
    note: Mapped[str] = mapped_column(String(240))
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
