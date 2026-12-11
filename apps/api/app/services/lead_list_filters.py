"""Lead list extras for client feedback round 4, slice 3 (lead list filters).

* ``lead_officers``: the Officer working each lead (display name and staff
  code), read through the confined ``lead_list_officers`` function (migration
  b3d5f7a9c1e4). The function re-checks the caller on every call: platform
  Admin, the lead's assigned Telecaller on their line, or a Team Manager who
  reaches the lead's Telecaller. A lead outside that reach yields no row, so
  this never widens which leads a role reads.
* ``LeadListFilters`` / ``lead_list_predicates``: the Admin lead lists'
  server-side filters (they are paginated with limit/offset, so a filter has
  to apply before the page is cut). Values of one filter are alternatives,
  different filters must all match, and each repeatable filter takes at most
  ``MAX_FILTER_VALUES`` values. The predicates only ever narrow a query that
  the caller's role and RLS already scope.

The Officer of a lead is the same everywhere: the assignee of the lead's latest
non-cancelled task on the lead's line that has an Officer assigned (the rule
the Agent lead list already uses, ``agent_lead_assignees``).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import bindparam, case, or_, select, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.lead import Lead
from app.models.loan import LoanApplication
from app.models.profile import StaffProfile, StaffRole
from app.models.task import Task, TaskStatus
from app.models.user import User, UserStatus
from app.schemas.telecaller import LeadOfficerRead

# The confined function's own bound; larger pages are read in chunks.
_CHUNK = 1000

_OFFICERS_SQL = text(
    "SELECT lead_uuid, officer_name, officer_staff_code FROM lead_list_officers(:lead_uuids)"
).bindparams(bindparam("lead_uuids", type_=ARRAY(PG_UUID(as_uuid=True))))

# Staff codes look like ``TC-LN7K9TARA``; anything else in a filter is refused.
STAFF_CODE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,39}$")


async def lead_officers(db: AsyncSession, lead_ids: Iterable[UUID]) -> dict[UUID, LeadOfficerRead]:
    """The Officer of each lead the caller reaches; leads without one are absent."""
    ids = list(dict.fromkeys(lead_ids))
    officers: dict[UUID, LeadOfficerRead] = {}
    for start in range(0, len(ids), _CHUNK):
        rows = await db.execute(_OFFICERS_SQL, {"lead_uuids": ids[start : start + _CHUNK]})
        for row in rows:
            if row.officer_staff_code:
                officers[row.lead_uuid] = LeadOfficerRead(
                    name=row.officer_name, staff_code=row.officer_staff_code
                )
    return officers


@dataclass(frozen=True)
class LeadListFilters:
    """Admin lead list filters. ``None`` / an empty tuple does not filter."""

    resubmitted: bool | None = None
    expired: bool | None = None
    reassigned: bool | None = None
    product_ids: tuple[UUID, ...] = ()
    telecaller_codes: tuple[str, ...] = ()
    officer_codes: tuple[str, ...] = ()


def _flag(column: Any, wanted: bool | None) -> tuple[Any, ...]:
    if wanted is None:
        return ()
    return (column > 0,) if wanted else (column == 0,)


def latest_officer_code():  # noqa: ANN201
    """Correlated scalar: the staff code of the lead's current Officer, null
    when that Officer's account is soft-deleted (as ``lead_list_officers``)."""
    officer = aliased(StaffProfile)
    account = aliased(User)
    return (
        select(case((account.status != UserStatus.SOFT_DELETED, officer.staff_code)))
        .select_from(Task)
        .join(officer, officer.id == Task.assigned_employee_profile_uuid)
        .join(account, account.id == officer.auth_user_uuid)
        .where(
            Task.lead_uuid == Lead.id,
            Task.business_line == Lead.business_line,
            Task.status != TaskStatus.CANCELLED,
            officer.role == StaffRole.EMPLOYEE,
        )
        .order_by(Task.created_at.desc(), Task.id.desc())
        .limit(1)
        .correlate(Lead)
        .scalar_subquery()
    )


def lead_list_predicates(filters: LeadListFilters | None) -> Sequence[Any]:
    """WHERE clauses for ``filters`` over ``Lead``; they only narrow."""
    if filters is None:
        return ()
    predicates: list[Any] = [
        *_flag(Lead.resubmit_count, filters.resubmitted),
        *_flag(Lead.reassign_count, filters.reassigned),
    ]
    if filters.expired is not None:
        ended = Lead.agent_expired_at
        predicates.append(ended.is_not(None) if filters.expired else ended.is_(None))
    if filters.product_ids:
        # The lead's stored product, or one of its loan applications of that
        # product: the same rule as the lists' client-side product filter.
        predicates.append(
            or_(
                Lead.product_id.in_(filters.product_ids),
                select(LoanApplication.id)
                .where(
                    LoanApplication.lead_uuid == Lead.id,
                    LoanApplication.loan_type_id.in_(filters.product_ids),
                )
                .correlate(Lead)
                .exists(),
            )
        )
    if filters.telecaller_codes:
        telecaller = aliased(StaffProfile)
        predicates.append(
            Lead.assigned_telecaller_profile_uuid.in_(
                select(telecaller.id).where(
                    telecaller.staff_code.in_(filters.telecaller_codes),
                    telecaller.role == StaffRole.TELECALLER,
                )
            )
        )
    if filters.officer_codes:
        predicates.append(latest_officer_code().in_(filters.officer_codes))
    return tuple(predicates)
