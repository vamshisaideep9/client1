"""/api/v1/manager/payroll — a Team Manager's read-only team payroll and amount requests.

CS-033. Uses the owner-session finance connection (payroll tables are deny-all
for ``api_user``); the service re-checks the caller's live Team Manager grant
and team membership on every call. Requests never move money.
"""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.payment_runs import DB
from app.core.deps import CurrentUser, require_assignment
from app.schemas.payroll_requests import PayrollRequestInput, PayrollRequestRead, TeamPayrollStatus
from app.services import payroll_requests

router = APIRouter()
MANAGER = Depends(require_assignment("team_manager", "view"))


@router.get("", response_model=TeamPayrollStatus)
async def team_status(month: date, actor: CurrentUser = MANAGER, db: AsyncSession = DB):
    return await payroll_requests.team_status(db, actor, month)


@router.post("/requests", response_model=PayrollRequestRead, status_code=201)
async def create_request(
    data: PayrollRequestInput,
    tasks: BackgroundTasks,
    actor: CurrentUser = MANAGER,
    db: AsyncSession = DB,
):
    return await payroll_requests.create(db, actor, data, tasks)


@router.post("/requests/{request_id}/cancel", response_model=PayrollRequestRead)
async def cancel_request(request_id: UUID, actor: CurrentUser = MANAGER, db: AsyncSession = DB):
    return await payroll_requests.cancel(db, actor, request_id)
