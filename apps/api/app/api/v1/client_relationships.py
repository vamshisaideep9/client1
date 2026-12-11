"""The Client's own Relationship Managers (client feedback round 4, slice 11).

A Client sees the name and staff code of the Relationship Manager on each of
their departments, never a phone number or email. Read through the
``my_client_relationship_managers()`` SECURITY DEFINER function, which answers
only for the calling Client's own profiles.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentUser, get_active_user
from app.db.session import get_db
from app.schemas.client_relationships import MyRelationshipManager
from app.services.client_relationships import my_relationship_managers

router = APIRouter()


@router.get("", response_model=list[MyRelationshipManager])
async def list_my_relationship_managers(
    response: Response,
    current_user: CurrentUser = Depends(get_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[MyRelationshipManager]:
    if current_user.role != "client":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Client access required.")
    response.headers["Cache-Control"] = "private, no-store"
    return await my_relationship_managers(db)
