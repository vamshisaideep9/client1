from datetime import date
from uuid import UUID

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StaffPersonalRecord(Base):
    __tablename__ = "staff_personal_details"

    staff_profile_uuid: Mapped[UUID] = mapped_column(
        ForeignKey("staff_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(default=0)
    personal_email: Mapped[str | None] = mapped_column(String(254))
    mobile: Mapped[str | None] = mapped_column(String(16))
    alternative_number: Mapped[str | None] = mapped_column(String(16))
    marital_status: Mapped[str | None] = mapped_column(String(10))
    marriage_date: Mapped[date | None]
    nominee: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
