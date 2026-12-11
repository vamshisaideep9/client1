"""Finance runs, immutable salary schedules and versioned beneficiary instructions."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SalaryStructure(Base):
    __tablename__ = "salary_structures"

    staff_id: Mapped[UUID] = mapped_column(ForeignKey("staff_profiles.id"), primary_key=True)
    effective_from: Mapped[date] = mapped_column(primary_key=True)
    business_line: Mapped[str] = mapped_column(String(12))
    components: Mapped[dict[str, int]] = mapped_column(JSONB)
    entered_by: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))
    # Standing monthly deductions (CS-031): fixed paise plus a TDS rate in basis points.
    provident_fund_paise: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    gratuity_paise: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    professional_tax_paise: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    tds_bps: Mapped[int] = mapped_column(default=0, server_default="0")
    # Round 4: the employee's ESI share as a fixed amount or a rate (never both),
    # and a GST rate. All default to zero; the Account Manager enters them.
    esi_paise: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    esi_bps: Mapped[int] = mapped_column(default=0, server_default="0")
    gst_bps: Mapped[int] = mapped_column(default=0, server_default="0")

    def statutory(self) -> dict[str, int]:
        return {
            "provident_fund": self.provident_fund_paise or 0,
            "gratuity": self.gratuity_paise or 0,
            "professional_tax": self.professional_tax_paise or 0,
            "esi": self.esi_paise or 0,
        }


class PayrollOpeningBalance(Base):
    __tablename__ = "payroll_opening_balances"

    staff_id: Mapped[UUID] = mapped_column(ForeignKey("staff_profiles.id"), primary_key=True)
    fiscal_year: Mapped[int] = mapped_column(primary_key=True)
    effective_from: Mapped[date]
    earnings: Mapped[int] = mapped_column(BigInteger)
    deductions: Mapped[int] = mapped_column(BigInteger)
    entered_by: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))


class PaymentDestination(Base):
    __tablename__ = "payment_destinations"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("auth_users.id", ondelete="CASCADE"), primary_key=True
    )
    business_line: Mapped[str] = mapped_column(String(12), primary_key=True)
    version: Mapped[UUID] = mapped_column(default=uuid4)
    method: Mapped[str] = mapped_column(String(20))
    encrypted: Mapped[bytes]
    hint: Mapped[str] = mapped_column(String(80))
    verified_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PaymentRun(Base):
    __tablename__ = "payment_runs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    category: Mapped[str] = mapped_column(String(20))
    business_line: Mapped[str] = mapped_column(String(12))
    supplemental: Mapped[bool] = mapped_column(default=False)
    month: Mapped[date]
    # Null only for a generated regular payroll draft awaiting its first claim (CS-032).
    owner_id: Mapped[UUID | None] = mapped_column(ForeignKey("auth_users.id"))
    state: Mapped[str] = mapped_column(String(16), default="draft")
    version: Mapped[int] = mapped_column(default=1)
    attendance_revision: Mapped[int | None]
    history: Mapped[list[dict]] = mapped_column(JSONB, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PaymentRunItem(Base):
    __tablename__ = "payment_run_items"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("payment_runs.id"), index=True)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("auth_users.id", ondelete="SET NULL"))
    source_key: Mapped[str] = mapped_column(String(100), unique=True)
    destination_version: Mapped[UUID | None]
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    snapshot: Mapped[dict] = mapped_column(JSONB)
    payout_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("payouts.id", ondelete="SET NULL"), unique=True
    )
