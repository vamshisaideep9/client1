from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentUser, require_platform_admin
from app.db.session import get_db
from app.schemas.admin_hierarchy import (
    GrantUpdate,
    HierarchyRead,
    ReturnRoster,
    StaffStatus,
    Transfer,
)
from app.schemas.staff_invites import StaffInviteLinkRead
from app.services import admin_hierarchy as service

router = APIRouter(prefix="/hierarchy")
Admin = Annotated[CurrentUser, Depends(require_platform_admin)]
Database = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=HierarchyRead)
async def hierarchy(response: Response, user: Admin, db: Database):
    response.headers["Cache-Control"] = "private, no-store"
    return await service.overview(db, user)


@router.put("/admins/{target}/grants", status_code=204)
async def grant_admin_powers(target: UUID, body: GrantUpdate, user: Admin, db: Database):
    await service.save_grants(db, user, target, body)


@router.put("/sub-admins/{target}/supervisor", status_code=204)
async def transfer_sub_admin(target: UUID, body: Transfer, user: Admin, db: Database):
    await service.transfer(db, user, target, body)


@router.post("/sub-admins/{target}/status", status_code=204)
async def set_sub_admin_status(target: UUID, body: StaffStatus, user: Admin, db: Database):
    await service.change_status(db, user, target, body)


@router.post("/sub-admins/{target}/invite", response_model=StaffInviteLinkRead, status_code=201)
async def invite_sub_admin(target: UUID, response: Response, user: Admin, db: Database):
    response.headers["Cache-Control"] = "private, no-store"
    return await service.invite(db, user, target)


@router.post("/enforce", status_code=204)
async def enforce_permissions(user: Admin, db: Database):
    await service.enforce(db, user)


@router.post("/admins/{target}/return-roster", status_code=204)
async def return_direct_reports(target: UUID, body: ReturnRoster, user: Admin, db: Database):
    await service.return_roster(db, user, target, body)
