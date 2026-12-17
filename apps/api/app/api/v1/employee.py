"""Employee router — assigned-task list/detail, status/outcome update, home.

Every route depends on require_employee (app-layer gate) on top of the
tasks_rls own-assignment RLS predicate (defense in depth, same posture as
every other role-gated router in this codebase).
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.redis_keys import RedisCache
from app.core.deps import CurrentUser, get_cache, require_employee
from app.db.session import get_db
from app.models.field_visibility import FieldTargetRole, FieldVisibilityMode
from app.models.lead import Lead
from app.models.task import Task, TaskDocument, TaskFeedbackMedia, TaskStatus
from app.schemas.employee import (
    EmployeeHomeResponse,
    EmployeeTaskRead,
    EmployeeTaskReopen,
    EmployeeTaskUpdate,
    TaskDocumentCreate,
    TaskDocumentPresignRequest,
    TaskDocumentPresignResponse,
    TaskDocumentRead,
    TaskFeedbackMediaCreate,
    TaskFeedbackMediaPresignRequest,
    TaskFeedbackMediaPresignResponse,
    TaskFeedbackMediaRead,
    TaskStatusLiteral,
    TaskTypeLiteral,
)
from app.schemas.field_visibility import ContactShareLinkRead
from app.schemas.field_work import FieldWorkTimelineRead
from app.schemas.profile_metadata import TaskStaffRead
from app.services import storage
from app.services.employee import (
    IllegalTransition,
    OutcomeNotApplicable,
    OutcomeRequired,
    TaskAlreadyTerminal,
    TaskDocumentContentTypeUnrecognized,
    TaskDocumentKeyMismatch,
    TaskDocumentLimitReached,
    TaskDocumentRateExceeded,
    TaskDocumentStorageUnavailable,
    TaskNotDocumentCollection,
    create_task_document,
    delete_task_document,
    get_home_summary,
    get_task_document_for_delete,
    get_task_for_employee,
    get_task_for_update,
    list_task_documents,
    list_tasks_for_employee,
    presign_task_document_upload,
    reopen_task,
    update_task,
)
from app.services.field_visibility import (
    ContactShareNotAllowed,
    contact_mode,
    effective_modes,
    project_values,
    revoke_contact_share_link,
)
from app.services.field_visibility import (
    create_contact_share_link as create_contact_share_link_record,
)
from app.services.field_work import notify_completed, timelines_for
from app.services.lead_products import (
    NO_PRODUCT,
    LeadProduct,
    lead_products,
    lead_products_for_ids,
)
from app.services.lead_signals import EMPTY_SIGNALS, LeadSignals, facets, lead_signals_for_ids
from app.services.profile_metadata import task_staff_for_ids
from app.services.specialist_home import officer_product_counts, staff_specialty
from app.services.task_feedback import (
    FeedbackLimitReached,
    FeedbackRateExceeded,
    FeedbackStorageUnavailable,
    FeedbackUploadInvalid,
    TaskFeedbackError,
    TaskNotWritable,
    WrongTaskPurpose,
    create_feedback_media,
    delete_feedback_media,
    list_feedback_media,
    presign_feedback_upload,
)
from app.services.team_manager import work_notes

router = APIRouter()


def _feedback_error(exc: Exception) -> HTTPException:
    if isinstance(exc, WrongTaskPurpose):
        return HTTPException(
            status.HTTP_409_CONFLICT, "Feedback is only available for property visits."
        )
    if isinstance(exc, TaskNotWritable):
        return HTTPException(status.HTTP_409_CONFLICT, "This task no longer accepts feedback.")
    if isinstance(exc, FeedbackLimitReached):
        return HTTPException(
            status.HTTP_409_CONFLICT, "This task already has the maximum feedback attachments."
        )
    if isinstance(exc, FeedbackRateExceeded):
        return HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many upload attempts. Try again later."
        )
    if isinstance(exc, FeedbackStorageUnavailable):
        return HTTPException(status.HTTP_502_BAD_GATEWAY, "Could not verify the upload. Try again.")
    if isinstance(exc, FeedbackUploadInvalid):
        return HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "The uploaded feedback file is invalid."
        )
    return HTTPException(status.HTTP_404_NOT_FOUND, "Feedback attachment not found.")


def _to_feedback_read(item: TaskFeedbackMedia) -> TaskFeedbackMediaRead:
    return TaskFeedbackMediaRead(
        id=item.id,
        kind=item.kind,
        content_type=item.content_type,
        size_bytes=item.size_bytes,
        created_at=item.created_at,
        preview_url=(storage.presign_preview(item.object_key) if item.kind == "image" else None),
        download_url=storage.presign_download(item.object_key),
    )


def _staff_profile_uuid(current_user: CurrentUser) -> UUID:
    if current_user.staff_profile_uuid is None:
        # pragma: no cover — every employee JWT carries one
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No staff profile on this account.")
    return current_user.staff_profile_uuid


def _to_read(
    task: Task,
    lead_name: str | None,
    lead_mobile: str,
    modes: dict[tuple[str, str], FieldVisibilityMode],
    signals: LeadSignals | None = None,
    staff: TaskStaffRead | None = None,
    product: LeadProduct = NO_PRODUCT,
    field_work: FieldWorkTimelineRead | None = None,
) -> EmployeeTaskRead:
    mode = contact_mode(modes)
    lead_values: dict[str, object] = {"name": lead_name, "mobile": lead_mobile}
    signal_fields: dict[str, object] = {}
    if signals is not None:
        lead_values["referrer"] = signals.referrer
        signal_fields = {
            "lead_last_disposition": signals.last_disposition,
            "lead_last_interest_level": signals.last_interest_level,
            "lead_loan_statuses": signals.loan_statuses,
            "lead_facets": facets(signals),
        }
    return EmployeeTaskRead(
        **(staff.model_dump() if staff else {}),
        **signal_fields,
        id=task.id,
        lead_uuid=task.lead_uuid,
        lead_contact_mode=mode,
        business_line=task.business_line,
        product_id=product.product_id,
        product_label=product.label,
        task_type=task.task_type,
        status=task.status,
        outcome=task.outcome,
        notes=task.notes,
        due_at=task.due_at,
        created_at=task.created_at,
        updated_at=task.updated_at,
        field_work=field_work,
        **{
            f"lead_{field_key}": value
            for field_key, value in project_values(
                modes,
                "lead",
                lead_values,
            ).items()
        },
    )


@router.get("/tasks", response_model=list[EmployeeTaskRead], response_model_exclude_unset=True)
async def list_tasks(
    status_filter: TaskStatusLiteral | None = None,
    task_type_filter: TaskTypeLiteral | None = None,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
) -> list[EmployeeTaskRead]:
    staff_profile_uuid = _staff_profile_uuid(current_user)
    rows = await list_tasks_for_employee(db, staff_profile_uuid, status_filter, task_type_filter)
    modes = await effective_modes(db, FieldTargetRole.EMPLOYEE)
    signals = await lead_signals_for_ids(db, (task.lead_uuid for task, _, _ in rows))
    staff = await task_staff_for_ids(db, (task.id for task, _, _ in rows))
    products = await lead_products_for_ids(db, (task.lead_uuid for task, _, _ in rows))
    timelines = await timelines_for(db, (task for task, _, _ in rows))
    return [
        _to_read(
            task,
            name,
            mobile,
            modes,
            signals.get(task.lead_uuid, EMPTY_SIGNALS),
            staff.get(task.id),
            products.get(task.lead_uuid, NO_PRODUCT),
            timelines.get(task.id),
        )
        for task, name, mobile in rows
    ]


@router.get("/tasks/{task_id}", response_model=EmployeeTaskRead, response_model_exclude_unset=True)
async def get_task(
    task_id: UUID,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
) -> EmployeeTaskRead:
    staff_profile_uuid = _staff_profile_uuid(current_user)
    row = await get_task_for_employee(db, task_id, staff_profile_uuid)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found.")
    modes = await effective_modes(db, FieldTargetRole.EMPLOYEE)
    signals = await lead_signals_for_ids(db, [row[0].lead_uuid])
    staff = await task_staff_for_ids(db, [task_id])
    products = await lead_products_for_ids(db, [row[0].lead_uuid])
    read = _to_read(
        *row,
        modes,
        signals.get(row[0].lead_uuid, EMPTY_SIGNALS),
        staff.get(task_id),
        products.get(row[0].lead_uuid, NO_PRODUCT),
        (await timelines_for(db, [row[0]])).get(task_id),
    )
    read.manager_notes = await work_notes(db, task_id=task_id)
    return read


@router.post(
    "/tasks/{task_id}/reopen", response_model=EmployeeTaskRead, response_model_exclude_unset=True
)
async def reopen_employee_task(
    task_id: UUID,
    payload: EmployeeTaskReopen,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
) -> EmployeeTaskRead:
    task = await get_task_for_update(db, task_id, _staff_profile_uuid(current_user))
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found.")
    try:
        task = await reopen_task(db, task=task, actor_uuid=current_user.id, reason=payload.reason)
    except IllegalTransition as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only a cancelled task can be reopened."
        ) from exc
    lead = await db.get(Lead, task.lead_uuid)
    modes = await effective_modes(db, FieldTargetRole.EMPLOYEE)
    signals = await lead_signals_for_ids(db, [task.lead_uuid])
    return _to_read(
        task,
        lead.name if lead else None,
        lead.mobile if lead else "",
        modes,
        signals.get(task.lead_uuid, EMPTY_SIGNALS),
        (await task_staff_for_ids(db, [task.id])).get(task.id),
        (await lead_products(db, [lead]))[lead.id] if lead else NO_PRODUCT,
        (await timelines_for(db, [task])).get(task.id),
    )


@router.patch(
    "/tasks/{task_id}", response_model=EmployeeTaskRead, response_model_exclude_unset=True
)
async def patch_task(
    task_id: UUID,
    payload: EmployeeTaskUpdate,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
) -> EmployeeTaskRead:
    staff_profile_uuid = _staff_profile_uuid(current_user)
    task = await get_task_for_update(db, task_id, staff_profile_uuid)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found.")
    was = task.status
    try:
        task = await update_task(db, task, payload, actor_uuid=current_user.id)
    except IllegalTransition as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This status change isn't allowed from the task's current state.",
        ) from exc
    except OutcomeNotApplicable as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Outcome can only be set for a background_check task being marked completed.",
        ) from exc
    except OutcomeRequired as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "An outcome is required to mark this background check completed.",
        ) from exc
    except TaskAlreadyTerminal as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This task is already closed; no further changes are allowed.",
        ) from exc
    newly_completed = was != TaskStatus.COMPLETED and task.status == TaskStatus.COMPLETED
    if newly_completed and task.in_field_work_chain:
        # Round 6 S8: the Telecaller and both Team Managers hear of it.
        await notify_completed(task, actor_user_uuid=current_user.id)
    lead = await db.get(Lead, task.lead_uuid)
    modes = await effective_modes(db, FieldTargetRole.EMPLOYEE)
    signals = await lead_signals_for_ids(db, [task.lead_uuid])
    return _to_read(
        task,
        lead.name if lead else None,
        lead.mobile if lead else "",
        modes,
        signals.get(task.lead_uuid, EMPTY_SIGNALS),
        (await task_staff_for_ids(db, [task.id])).get(task.id),
        (await lead_products(db, [lead]))[lead.id] if lead else NO_PRODUCT,
        (await timelines_for(db, [task])).get(task.id),
    )


def _to_document_read(document: TaskDocument) -> TaskDocumentRead:
    return TaskDocumentRead(
        id=document.id,
        doc_type=document.doc_type,
        verified=document.verified,
        review_note=document.review_note,
        uploaded_at=document.uploaded_at,
        download_url=storage.presign_download(document.object_key),
    )


async def _get_own_task(db: AsyncSession, task_id: UUID, staff_profile_uuid: UUID) -> Task:
    row = await get_task_for_employee(db, task_id, staff_profile_uuid)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found.")
    return row[0]


@router.post(
    "/tasks/{task_id}/contact-share-links",
    response_model=ContactShareLinkRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_contact_share_link(
    task_id: UUID,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
) -> ContactShareLinkRead:
    """Mint one provider-neutral invitation; the URL contains no lead PII."""
    staff_profile_uuid = _staff_profile_uuid(current_user)
    task = await _get_own_task(db, task_id, staff_profile_uuid)
    if task.status in (TaskStatus.COMPLETED, TaskStatus.CANCELLED):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Contact sharing is not available for a closed task.",
        )
    try:
        link, token = await create_contact_share_link_record(
            db,
            task_uuid=task.id,
            lead_uuid=task.lead_uuid,
            created_by_uuid=current_user.id,
        )
    except ContactShareNotAllowed as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Contact sharing is not enabled for Officers.",
        ) from exc
    return ContactShareLinkRead(
        id=link.id,
        share_path=f"/invite/{token}",
        expires_at=link.expires_at,
    )


@router.delete("/contact-share-links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_own_contact_share_link(
    link_id: UUID,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
) -> None:
    revoked = await revoke_contact_share_link(
        db, link_uuid=link_id, created_by_uuid=current_user.id
    )
    if not revoked:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Contact share link not found.")


@router.post("/tasks/{task_id}/documents/presign", response_model=TaskDocumentPresignResponse)
async def presign_document(
    task_id: UUID,
    payload: TaskDocumentPresignRequest,
    response: Response,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
    cache: RedisCache = Depends(get_cache),
) -> TaskDocumentPresignResponse:
    response.headers["Cache-Control"] = "private, no-store"
    staff_profile_uuid = _staff_profile_uuid(current_user)
    task = await _get_own_task(db, task_id, staff_profile_uuid)
    try:
        object_key, upload_url, fields, max_bytes = await presign_task_document_upload(
            cache,
            task,
            owner_uuid=current_user.id,
            doc_type=payload.doc_type,
            content_type=payload.content_type,
        )
    except TaskNotDocumentCollection as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Documents can only be uploaded for a document_collection task.",
        ) from exc
    except TaskAlreadyTerminal as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This task is already closed; no further changes are allowed.",
        ) from exc
    except TaskDocumentRateExceeded as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many upload attempts. Try again later.",
        ) from exc
    return TaskDocumentPresignResponse(
        object_key=object_key,
        upload_url=upload_url,
        fields=fields,
        max_bytes=max_bytes,
    )


@router.post("/tasks/{task_id}/documents", response_model=TaskDocumentRead)
async def confirm_document(
    task_id: UUID,
    payload: TaskDocumentCreate,
    response: Response,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
    cache: RedisCache = Depends(get_cache),
) -> TaskDocumentRead:
    response.headers["Cache-Control"] = "private, no-store"
    staff_profile_uuid = _staff_profile_uuid(current_user)
    task = await _get_own_task(db, task_id, staff_profile_uuid)
    try:
        document = await create_task_document(
            db,
            cache,
            task,
            owner_uuid=current_user.id,
            doc_type=payload.doc_type,
            object_key=payload.object_key,
        )
    except TaskNotDocumentCollection as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Documents can only be uploaded for a document_collection task.",
        ) from exc
    except TaskAlreadyTerminal as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This task is already closed; no further changes are allowed.",
        ) from exc
    except TaskDocumentKeyMismatch as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "This object_key wasn't issued for this task.",
        ) from exc
    except TaskDocumentContentTypeUnrecognized as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "This file isn't a supported document type.",
        ) from exc
    except TaskDocumentLimitReached as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This task already has the maximum number of documents.",
        ) from exc
    except TaskDocumentStorageUnavailable as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Could not verify the upload. Please try again in a moment.",
        ) from exc
    return _to_document_read(document)


@router.get("/tasks/{task_id}/documents", response_model=list[TaskDocumentRead])
async def list_documents(
    task_id: UUID,
    response: Response,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
) -> list[TaskDocumentRead]:
    response.headers["Cache-Control"] = "private, no-store"
    staff_profile_uuid = _staff_profile_uuid(current_user)
    await _get_own_task(db, task_id, staff_profile_uuid)
    documents = await list_task_documents(db, task_id, staff_profile_uuid)
    return [_to_document_read(document) for document in documents]


@router.delete("/tasks/{task_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    task_id: UUID,
    document_id: UUID,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
) -> None:
    staff_profile_uuid = _staff_profile_uuid(current_user)
    task = await _get_own_task(db, task_id, staff_profile_uuid)
    try:
        document = await get_task_document_for_delete(db, task, document_id)
    except TaskNotDocumentCollection as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Documents can only be uploaded for a document_collection task.",
        ) from exc
    except TaskAlreadyTerminal as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This task is already closed; no further changes are allowed.",
        ) from exc
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    await delete_task_document(db, document)


@router.post(
    "/tasks/{task_id}/feedback-media/presign",
    response_model=TaskFeedbackMediaPresignResponse,
)
async def presign_task_feedback_media(
    task_id: UUID,
    payload: TaskFeedbackMediaPresignRequest,
    response: Response,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
    cache: RedisCache = Depends(get_cache),
) -> TaskFeedbackMediaPresignResponse:
    response.headers["Cache-Control"] = "private, no-store"
    task = await _get_own_task(db, task_id, _staff_profile_uuid(current_user))
    try:
        object_key, upload_url, fields, max_bytes = await presign_feedback_upload(
            cache,
            task,
            owner_uuid=current_user.id,
            content_type=payload.content_type,
        )
    except TaskFeedbackError as exc:
        raise _feedback_error(exc) from exc
    return TaskFeedbackMediaPresignResponse(
        object_key=object_key,
        upload_url=upload_url,
        fields=fields,
        max_bytes=max_bytes,
    )


@router.post(
    "/tasks/{task_id}/feedback-media",
    response_model=TaskFeedbackMediaRead,
    status_code=status.HTTP_201_CREATED,
)
async def confirm_task_feedback_media(
    task_id: UUID,
    payload: TaskFeedbackMediaCreate,
    response: Response,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
) -> TaskFeedbackMediaRead:
    response.headers["Cache-Control"] = "private, no-store"
    task = await _get_own_task(db, task_id, _staff_profile_uuid(current_user))
    try:
        item = await create_feedback_media(
            db,
            task,
            owner_uuid=current_user.id,
            content_type=payload.content_type,
            object_key=payload.object_key,
        )
    except TaskFeedbackError as exc:
        raise _feedback_error(exc) from exc
    return _to_feedback_read(item)


@router.get(
    "/tasks/{task_id}/feedback-media",
    response_model=list[TaskFeedbackMediaRead],
)
async def list_task_feedback_media(
    task_id: UUID,
    response: Response,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
) -> list[TaskFeedbackMediaRead]:
    response.headers["Cache-Control"] = "private, no-store"
    await _get_own_task(db, task_id, _staff_profile_uuid(current_user))
    return [_to_feedback_read(item) for item in await list_feedback_media(db, task_id)]


@router.delete(
    "/tasks/{task_id}/feedback-media/{media_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_task_feedback_media(
    task_id: UUID,
    media_id: UUID,
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
) -> None:
    task = await _get_own_task(db, task_id, _staff_profile_uuid(current_user))
    try:
        await delete_feedback_media(db, task, media_id)
    except TaskFeedbackError as exc:
        raise _feedback_error(exc) from exc


@router.get("/home", response_model=EmployeeHomeResponse, response_model_exclude_unset=True)
async def home(
    current_user: CurrentUser = Depends(require_employee),
    db: AsyncSession = Depends(get_db),
) -> EmployeeHomeResponse:
    staff_profile_uuid = _staff_profile_uuid(current_user)
    tasks_today, overdue_count, counts_by_type, counts_by_status = await get_home_summary(
        db, staff_profile_uuid
    )
    staff = await task_staff_for_ids(db, (task.id for task, _, _ in tasks_today))
    products = await lead_products_for_ids(db, (task.lead_uuid for task, _, _ in tasks_today))
    specialty = await staff_specialty(db, staff_profile_uuid)
    modes = await effective_modes(db, FieldTargetRole.EMPLOYEE)
    return EmployeeHomeResponse(
        tasks_today=[
            _to_read(
                task,
                name,
                mobile,
                modes,
                staff=staff.get(task.id),
                product=products.get(task.lead_uuid, NO_PRODUCT),
            )
            for task, name, mobile in tasks_today
        ],
        overdue_count=overdue_count,
        counts_by_type=counts_by_type,
        counts_by_status=counts_by_status,
        specialty=specialty,
        product_counts=await officer_product_counts(
            db, staff_profile_uuid, datetime.now(UTC), specialty
        ),
    )
