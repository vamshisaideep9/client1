"""Salary advances and their recoveries (round 4). Written only by the payroll service.

An Account Manager records an advance for a payroll staff member. It is paid as
an "Advance" earning in ``paid_month``'s regular payroll and recovered by a fixed
monthly ``installment_paise`` from ``recovery_start_month``. ``outstanding_paise``
falls only when a payroll that recovers it is approved for release, and each
recovery is recorded once per advance and month.
"""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

ADVANCE_STATUSES = ("scheduled", "recovering", "recovered", "cancelled")


class SalaryAdvance(Base):
    __tablename__ = "salary_advances"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    staff_profile_uuid: Mapped[UUID] = mapped_column(ForeignKey("staff_profiles.id"), index=True)
    business_line: Mapped[str] = mapped_column(String(12))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    paid_month: Mapped[date]
    recovery_start_month: Mapped[date]
    installment_paise: Mapped[int] = mapped_column(BigInteger)
    outstanding_paise: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(12), default="scheduled")
    note: Mapped[str] = mapped_column(String(240))
    # The approved payroll item that paid the advance (set at release).
    paid_item_id: Mapped[UUID | None] = mapped_column(ForeignKey("payment_run_items.id"))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    cancelled_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_users.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_note: Mapped[str | None] = mapped_column(String(240))


class SalaryAdvanceRecovery(Base):
    __tablename__ = "salary_advance_recoveries"

    advance_id: Mapped[UUID] = mapped_column(ForeignKey("salary_advances.id"), primary_key=True)
    month: Mapped[date] = mapped_column(primary_key=True)
    payment_run_item_id: Mapped[UUID] = mapped_column(ForeignKey("payment_run_items.id"))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
