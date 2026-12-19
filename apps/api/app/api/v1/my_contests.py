"""Participant contest pages (CS-027): Agents, Telecallers, Employees and the
Sub Admins who manage teams.

Every route installs the RLS context through ``get_personal_user``; which
contests a caller sees is decided by ``contests_select`` and narrowed in
``services/contest_views.py`` to the teams they belong to or manage. A scoped
Sub Admin takes part only through an active Team Manager assignment, and only
for teams on its lines (round 6); any other scoped Sub Admin stays closed, as
under ``get_active_user``.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentUser, get_personal_user
from app.db.session import get_db
from app.schemas.contests import MyContestDetail, MyContestListResponse
from app.services import contest_views
from app.services.contests import ContestNotFound, team_manager_lines

router = APIRouter()

_PARTICIPANT_ROLES = frozenset({"agent", "telecaller", "employee", "sub_admin"})


async def require_participant(
    user: CurrentUser = Depends(get_personal_user),
) -> CurrentUser:
    if user.sub_admin_access is not None and not team_manager_lines(user):
        raise HTTPException(403, detail="This operation requires a dashboard grant.")
    if user.role not in _PARTICIPANT_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Contests are for Agents, Telecallers, Officers and team managers.",
        )
    return user


@router.get("", response_model=MyContestListResponse)
async def list_my_contests(
    current_user: CurrentUser = Depends(require_participant),
    db: AsyncSession = Depends(get_db),
) -> MyContestListResponse:
    return MyContestListResponse(contests=await contest_views.list_my_contests(db, current_user))


@router.get("/{contest_id}", response_model=MyContestDetail)
async def get_my_contest(
    contest_id: UUID,
    current_user: CurrentUser = Depends(require_participant),
    db: AsyncSession = Depends(get_db),
) -> MyContestDetail:
    try:
        return await contest_views.get_my_contest(db, current_user, contest_id)
    except ContestNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
