"""Team Manager payroll amount requests (CS-033). Written only by the payroll service."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PayrollRequest(Base):
    __tablename__ = "payroll_requests"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    staff_profile_uuid: Mapped[UUID] = mapped_column(
        ForeignKey("staff_profiles.id", ondelete="CASCADE")
    )
    business_line: Mapped[str] = mapped_column(String(12))
    month: Mapped[date]
    kind: Mapped[str] = mapped_column(String(20))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    note: Mapped[str] = mapped_column(String(240))
    team_uuid: Mapped[UUID | None] = mapped_column(
        ForeignKey("staff_teams.id", ondelete="SET NULL")
    )
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))
    status: Mapped[str] = mapped_column(String(12), default="pending")
    approved_paise: Mapped[int | None] = mapped_column(BigInteger)
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_users.id"))
    decision_note: Mapped[str | None] = mapped_column(String(240))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
