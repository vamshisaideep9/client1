"""Staff salary advance requests (client feedback round 5, item 1).

A payroll staff member asks for an advance of at most one month's gross pay,
repaid over 1-12 months. The department's Account Manager (or a platform Admin)
approves or rejects it with a note; nobody decides their own request. Approval
records a ``salary_advances`` row (``advance_id``) that the existing payroll
path pays and recovers. Written only by ``services/salary_advance_requests.py``
on the owner-session finance connection.
"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, SmallInteger, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

REQUEST_STATUSES = ("pending", "approved", "rejected", "cancelled")


class SalaryAdvanceRequest(Base):
    __tablename__ = "salary_advance_requests"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    staff_profile_uuid: Mapped[UUID] = mapped_column(ForeignKey("staff_profiles.id"), index=True)
    # The department of the salary structure in effect when the request was made.
    business_line: Mapped[str] = mapped_column(String(12))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    months: Mapped[int] = mapped_column(SmallInteger)
    # One month's gross pay when the request was made (the limit it was checked against).
    limit_paise: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(12), default="pending")
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("auth_users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey("auth_users.id"))
    decision_note: Mapped[str | None] = mapped_column(String(240))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    advance_id: Mapped[UUID | None] = mapped_column(ForeignKey("salary_advances.id"))
