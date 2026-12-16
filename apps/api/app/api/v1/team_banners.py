"""Team banners (round 5, items 2 and 3). Authorization lives in the service,
which re-reads the caller's live hierarchy on an owner session; the feed reads
through ``team_banner_feed`` on the request's RLS session."""

from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.redis_keys import RedisCache
from app.core.deps import CurrentUser, get_cache, get_personal_user
from app.db import session as database
from app.db.session import get_db
from app.schemas.team_banners import (
    TeamBannerCreate,
    TeamBannerDecision,
    TeamBannerFeed,
    TeamBannerMediaConfirm,
    TeamBannerMediaRead,
    TeamBannerOptions,
    TeamBannerRead,
    TeamBannerReviewItem,
    TeamBannerUpdate,
    TeamBannerUploadRequest,
    TeamBannerUploadResponse,
    TeamBannerVersion,
)
from app.services import team_banners as service

router = APIRouter()
NO_STORE = "private, no-store"


async def session(response: Response) -> AsyncIterator[AsyncSession]:
    """Owner session for the deny-all team banner tables. Services commit."""
    response.headers["Cache-Control"] = NO_STORE
    async with database.AsyncSessionLocal() as db:
        try:
            yield db
        except IntegrityError:
            await db.rollback()
            raise HTTPException(409, "A concurrent change affected this banner. Refresh.") from None
        except DBAPIError as exc:
            await db.rollback()
            if getattr(exc.orig, "sqlstate", None) in {"40001", "40P01"}:
                raise HTTPException(409, "Concurrent update. Refresh and try again.") from None
            raise


DB = Depends(session, scope="function")
USER = Depends(get_personal_user)


@router.get("/options", response_model=TeamBannerOptions)
async def team_banner_options(actor: CurrentUser = USER, db: AsyncSession = DB):
    """The kinds of banner the caller may create and whether they review."""
    return await service.options(db, actor)


@router.post("/media/upload-url", response_model=TeamBannerUploadResponse)
async def team_banner_upload_url(
    data: TeamBannerUploadRequest,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
    cache: RedisCache = Depends(get_cache),
):
    return await service.presign_upload(db, cache, actor, data)


@router.post("/media", response_model=TeamBannerMediaRead, status_code=201)
async def confirm_team_banner_media(
    data: TeamBannerMediaConfirm, actor: CurrentUser = USER, db: AsyncSession = DB
):
    return await service.confirm_upload(db, actor, data)


@router.get("/mine", response_model=list[TeamBannerRead])
async def my_team_banners(actor: CurrentUser = USER, db: AsyncSession = DB):
    return await service.mine(db, actor)


@router.post("", response_model=TeamBannerRead, status_code=201)
async def create_team_banner(
    data: TeamBannerCreate,
    tasks: BackgroundTasks,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    return await service.create(db, actor, data, tasks)


@router.patch("/{banner_id}", response_model=TeamBannerRead)
async def update_team_banner(
    banner_id: UUID, data: TeamBannerUpdate, actor: CurrentUser = USER, db: AsyncSession = DB
):
    return await service.update(db, actor, banner_id, data)


@router.post("/{banner_id}/withdraw", response_model=TeamBannerRead)
async def withdraw_team_banner(
    banner_id: UUID, data: TeamBannerVersion, actor: CurrentUser = USER, db: AsyncSession = DB
):
    return await service.withdraw(db, actor, banner_id, data)


@router.get("/review", response_model=list[TeamBannerReviewItem])
async def team_banner_review_queue(actor: CurrentUser = USER, db: AsyncSession = DB):
    return await service.review_queue(db, actor)


@router.post("/{banner_id}/approve", response_model=TeamBannerRead)
async def approve_team_banner(
    banner_id: UUID,
    data: TeamBannerDecision,
    tasks: BackgroundTasks,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    return await service.decide(db, actor, banner_id, data, approve=True, tasks=tasks)


@router.post("/{banner_id}/reject", response_model=TeamBannerRead)
async def reject_team_banner(
    banner_id: UUID,
    data: TeamBannerDecision,
    tasks: BackgroundTasks,
    actor: CurrentUser = USER,
    db: AsyncSession = DB,
):
    return await service.decide(db, actor, banner_id, data, approve=False, tasks=tasks)


@router.get("/feed", response_model=TeamBannerFeed)
async def team_banner_feed(
    response: Response, actor: CurrentUser = USER, db: AsyncSession = Depends(get_db)
):
    """The caller's live team banners: display fields and 300-second media links."""
    response.headers["Cache-Control"] = NO_STORE
    return await service.feed(db, actor)
