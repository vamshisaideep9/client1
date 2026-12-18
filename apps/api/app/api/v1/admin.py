"""Admin router — staff provisioning + agent-application approval queue.

Every write runs on the request session under RLS; require_platform_admin is
the access gate (see app/services/admin.py module docstring for why RLS
alone isn't enough). Tightened from the role-only `require_admin` across all
29 routes in this router (feature-status.md §2-20): every RLS admin-bypass
predicate in this codebase independently requires
`role='admin' AND platform_scope='true'` already, so this closes a gap
where a line-scoped admin got either a silent RLS-empty result or an
inconsistent 403 further down, rather than a clean 403 at the boundary —
concretely, `reject_agent_application` applies no line predicate of its
own, so a line-scoped admin could reject an application on the other
business line before this change.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.redis_keys import RedisCache
from app.core.client_ip import get_client_ip
from app.core.deps import CurrentUser, get_cache, require_platform_admin
from app.core.lead_reference import lead_number_filter
from app.core.record_reference import application_number_filter, deal_number_filter
from app.db import session as database
from app.db.session import get_db
from app.models.audit_log import AuditAction
from app.models.profile import (
    AgentApplication,
    AgentProfile,
    ClientProfile,
    StaffRole,
    SubmissionStatus,
)
from app.models.support_ticket import SupportStatus
from app.models.task import Task, TaskStatus, TaskType
from app.models.user import UserStatus
from app.schemas.admin import (
    AdminAccountDeleteRequest,
    AdminAssignedLeadRead,
    AdminClientProfileRead,
    AdminEmployeeRead,
    AdminHomeResponse,
    AdminLeadRead,
    AdminLoanApplicationListResponse,
    AdminLoanApplicationRead,
    AdminPropertyDealListResponse,
    AdminPropertyDealRead,
    AdminTaskRead,
    AdminUserListResponse,
    AdminUserRead,
    AdminUserStatusUpdateRequest,
    AgentApplicationDetailRead,
    AgentApplicationDocument,
    AgentApplicationListResponse,
    AgentApplicationRead,
    AgentApproveResponse,
    AgentRejectRequest,
    StaffAccessEntry,
    StaffAccessListResponse,
    StaffCreateRequest,
    StaffCreateResponse,
    StaffFeatureUpdateRequest,
    StaffSpecialtyUpdateRequest,
)
from app.schemas.agent_invites import (
    AgentInviteCandidateListResponse,
    AgentInviteCandidateRead,
    AgentInviteLinkRead,
)
from app.schemas.audit_log import AuditLogListResponse, AuditLogRead
from app.schemas.auth import MessageResponse
from app.schemas.client_relationships import (
    ClientRelationshipManagerName,
    ClientRelationshipManagerOptions,
    ClientRelationshipManagerRead,
    ClientRelationshipManagerUpdate,
)
from app.schemas.contact_change import ContactHistoryResponse
from app.schemas.employee import TaskFeedbackMediaRead
from app.schemas.field_issues import FieldIssue, field_issues_error
from app.schemas.financial_catalog import (
    AdminProviderOfferListResponse,
    AdminProviderOfferRead,
    ProviderLogoConfirmRequest,
    ProviderLogoUploadRequest,
    ProviderLogoUploadResponse,
    ProviderOfferCreate,
    ProviderOfferUpdate,
)
from app.schemas.lead_details import AdminLeadDetailsPatch, AdminLeadDetailsRead, LeadDetailsRead
from app.schemas.loan_config import (
    AdminBankListResponse,
    AdminBankRead,
    AdminLoanTypeListResponse,
    AdminLoanTypeRead,
    BankAvailabilityEntry,
    BankAvailabilityMatrixResponse,
    BankAvailabilitySet,
    BankCreate,
    BankUpdate,
    LoanTypeCreate,
    LoanTypeUpdate,
)
from app.schemas.loans import LoanApplicationProgressUpdate
from app.schemas.product_dashboards import ProductStaffingResponse
from app.schemas.profile_metadata import RoleProfileRead
from app.schemas.property_deals import PropertyDealProgressUpdate
from app.schemas.staff_invites import StaffInviteLinkRead
from app.schemas.staff_overview import StaffOverview
from app.schemas.sub_admin_access import (
    AgentRelationshipManagerRead,
    AgentRelationshipManagerUpdate,
    RelationshipManagerOption,
    SubAdminAccessHistory,
    SubAdminAccessUpdate,
)
from app.schemas.support_tickets import (
    SupportTicketAdminListResponse,
    SupportTicketAdminRead,
    SupportTicketAdvanceRequest,
)
from app.services import agent_invites, client_relationships, contact_change, staff_invites, storage
from app.services import staff_overview as staff_overview_service
from app.services.account_deletion import (
    AccountAlreadyDeleted,
    AccountNotFound,
    AdminHasDirectReports,
    PrimaryAdminDeletionForbidden,
    delete_account,
)
from app.services.admin import (
    ADDITIONAL_ADMIN_LIMIT,
    AdditionalAdminLimitReached,
    AdminUserNotFound,
    AdminUserUpdateForbidden,
    AgentApplicationAccountConflict,
    AgentApplicationAlreadyReviewed,
    AgentApplicationEmailConflict,
    InvalidLoanSpecialty,
    InvalidStaffFeatureTarget,
    PrimaryAdminRequired,
    StaffAlreadyExists,
    approve_agent_application,
    create_staff,
    is_primary_admin,
    list_operational_users,
    list_staff_access,
    operational_client_profiles_for,
    operational_email_for,
    operational_mobile_for,
    operational_roles_for,
    reject_agent_application,
    require_nonstaff_account,
    set_operational_user_status,
    set_staff_feature,
    set_staff_specialty,
)
from app.services.admin_home import get_admin_home
from app.services.admin_powers import limit_line
from app.services.audit_log import AuditEntryView
from app.services.audit_log import list_for_admin as list_audit_log
from app.services.chat_inquiries import list_chat_inquiries
from app.services.financial_catalog import (
    PROVIDER_LOGO_MAX_BYTES,
    ProductOrProviderNotFound,
    ProviderLogoInvalid,
    ProviderLogoStorageUnavailable,
    ProviderOfferInvalid,
    ProviderOfferNotFound,
    ProviderOfferTermsInvalid,
    confirm_provider_logo,
    create_provider_offer,
    list_admin_provider_offers,
    presign_provider_logo,
    provider_logo_metadata,
    update_provider_offer,
)
from app.services.financial_products import form_for_product
from app.services.lead_details import (
    DetailActor,
    LeadDetailsClosed,
    LeadDetailsLocked,
    LeadDetailsNotFound,
)
from app.services.lead_details import (
    get_for_actor as get_lead_details_for_actor,
)
from app.services.lead_details import (
    patch_details as patch_owned_lead_details,
)
from app.services.lead_details import (
    to_read as to_lead_details_read,
)
from app.services.lead_lifecycle import CLOSED_MESSAGE as CLOSED_LEAD_MESSAGE
from app.services.lead_list_filters import STAFF_CODE_PATTERN, LeadListFilters, lead_officers
from app.services.lead_products import product_labels
from app.services.lead_progress import progress_for
from app.services.leads import list_assigned_leads, list_unassigned_leads
from app.services.loan_applications import (
    ActiveApplicationOfSameType,
    BankNotAvailableForLoanType,
    SanctionTermsRequired,
    StatusReasonRequired,
    TerminalApplication,
    TermsNotAllowedAtStage,
    UnknownBank,
    apply_progress_update,
    get_application_for_admin,
    list_applications_for_admin,
)
from app.services.loan_applications import InvalidStatusTransition as InvalidLoanStatusTransition
from app.services.loan_config import (
    BankInUse,
    BankNotFound,
    DuplicateBankName,
    DuplicateLoanTypeName,
    InvalidProductForm,
    LoanTypeInUse,
    LoanTypeNotFound,
    bank_application_counts,
    bank_offer_counts,
    create_bank,
    create_loan_type,
    delete_bank,
    delete_loan_type,
    list_availability_entries,
    list_banks,
    list_loan_types,
    loan_type_application_counts,
    loan_type_enquiry_counts,
    set_bank_availability,
    update_bank,
    update_loan_type,
)
from app.services.loan_information import read_details
from app.services.product_staffing import product_staffing
from app.services.profile_metadata import role_profiles_for_users
from app.services.property_deals import InvalidStatusTransition as InvalidDealStatusTransition
from app.services.property_deals import (
    StatusReasonRequired as DealStatusReasonRequired,
)
from app.services.property_deals import (
    TerminalDeal,
    UnknownSiteVisit,
    get_deal_for_admin,
    list_deals_for_admin,
)
from app.services.property_deals import (
    TermsNotAllowedAtStage as DealTermsNotAllowedAtStage,
)
from app.services.property_deals import (
    apply_progress_update as apply_deal_progress_update,
)
from app.services.staff_analytics import MAX_FILTER_VALUES, filter_values
from app.services.sub_admin_access import (
    InvalidSubAdminAgents,
    RelationshipAgentInactive,
    RelationshipAgentMissing,
    RelationshipManagerFull,
    RelationshipManagerUnavailable,
    SubAdminAccessConflict,
    SubAdminAccessTargetMissing,
    SubAdminTeamsNeedReassignment,
    access_history,
    assign_relationship_manager,
    relationship_manager_options,
    relationship_managers_for,
    update_access,
)
from app.services.support_tickets import (
    AdminTicketView,
    TicketIllegalTransition,
    TicketManagedWorkflow,
    TicketNotFound,
    advance_ticket,
)
from app.services.support_tickets import (
    list_for_admin as list_support_tickets_for_admin,
)
from app.services.support_tickets import (
    view_for_admin as view_support_ticket_for_admin,
)
from app.services.task_feedback import list_feedback_media
from app.services.tasks import list_active_employees, list_tasks_for_admin
from app.services.telecaller import request_summaries_for_leads

router = APIRouter()


@router.get("/home", response_model=AdminHomeResponse)
async def home(
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminHomeResponse:
    del current_user  # gate only; every query below is platform-wide, not own-scoped
    return await get_admin_home(db)


def _to_admin_loan_application_read(
    application, *, include_intake: bool = False
) -> AdminLoanApplicationRead:  # noqa: ANN001
    return AdminLoanApplicationRead(
        details=read_details(application, include_intake=include_intake),
        id=application.id,
        application_ref=application.application_ref,
        lead_uuid=application.lead_uuid,
        customer_code=application.client_profile.customer_code,
        loan_type_id=application.loan_type_id,
        loan_type_label=application.loan_type.label,
        bank_id=application.bank_id,
        bank_name=application.bank.name if application.bank else None,
        business_line=application.business_line,
        status=application.status,
        status_reason=application.status_reason,
        amount_requested=application.amount_requested,
        amount_sanctioned=application.amount_sanctioned,
        interest_rate=application.interest_rate,
        processing_fee=application.processing_fee,
        fee_outcome=application.fee_outcome,
        opened_at=application.opened_at,
        closed_at=application.closed_at,
        form_version=application.form_version,
        form_schema_snapshot=application.form_schema_snapshot,
        form_answers=application.form_answers,
    )


def _to_admin_property_deal_read(deal) -> AdminPropertyDealRead:  # noqa: ANN001
    return AdminPropertyDealRead(
        id=deal.id,
        deal_ref=deal.deal_ref,
        lead_uuid=deal.lead_uuid,
        customer_code=deal.client_profile.customer_code,
        property_title=deal.property.title,
        business_line=deal.business_line,
        status=deal.status,
        status_reason=deal.status_reason,
        price_quoted=deal.price_quoted,
        booking_amount=deal.booking_amount,
        site_visit_uuid=deal.site_visit_uuid,
        opened_at=deal.opened_at,
        closed_at=deal.closed_at,
    )


@router.post(
    "/users/create", response_model=StaffCreateResponse, status_code=status.HTTP_201_CREATED
)
async def create_staff_user(
    payload: StaffCreateRequest,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> StaffCreateResponse:
    if current_user.admin_grants is not None and payload.role != "sub_admin":
        raise HTTPException(403, "This grant permits creating Sub Admins only.")
    try:
        profile, temp_password = await create_staff(
            db,
            current_user.id,
            payload,
            actor_role=current_user.role,
            actor_staff_profile_uuid=current_user.staff_profile_uuid,
        )
    except InvalidLoanSpecialty as exc:
        raise field_issues_error(
            [
                FieldIssue(
                    ("loan_specialty_id",),
                    "Choose an active product for this Telecaller or Officer.",
                )
            ]
        ) from exc
    except InvalidSubAdminAgents as exc:
        raise field_issues_error(
            [FieldIssue(("sub_admin_grants",), "Choose existing Agents in the assigned line.")]
        ) from exc
    except StaffAlreadyExists as exc:
        # Not located: the same answer covers an email already in use.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This mobile number already has an active staff account.",
        ) from exc
    except PrimaryAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the Main Admin may create an Admin or set Sub Admin access.",
        ) from exc
    except AdditionalAdminLimitReached as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The limit of three additional Admin accounts has been reached.",
        ) from exc
    return StaffCreateResponse(
        first_name=payload.first_name,
        last_name=payload.last_name,
        mobile=payload.mobile,
        role=payload.role,
        business_line=profile.business_line,
        staff_code=profile.staff_code,
        loan_specialty_id=profile.loan_specialty_id,
        auth_user_uuid=profile.auth_user_uuid,
        temp_password=temp_password if current_user.admin_grants is None else None,
    )


@router.get("/staff-access", response_model=StaffAccessListResponse)
async def get_staff_access(
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
    pending_only: bool = False,
) -> StaffAccessListResponse:
    if not pending_only and not await is_primary_admin(
        db,
        auth_user_uuid=current_user.id,
        staff_profile_uuid=current_user.staff_profile_uuid,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the Main Admin may manage staff feature access.",
        )
    entries, additional_count = await list_staff_access(db, pending_only=pending_only)
    return StaffAccessListResponse(
        entries=[StaffAccessEntry(**entry) for entry in entries],
        additional_admin_limit=ADDITIONAL_ADMIN_LIMIT,
        additional_admin_count=additional_count,
    )


@router.get(
    "/staff-access/{staff_profile_uuid}/history", response_model=list[SubAdminAccessHistory]
)
async def get_sub_admin_dashboard_history(
    staff_profile_uuid: UUID,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> list[SubAdminAccessHistory]:
    if not await is_primary_admin(
        db, auth_user_uuid=current_user.id, staff_profile_uuid=current_user.staff_profile_uuid
    ):
        raise HTTPException(403, detail="Only the Main Admin may view Sub Admin access history.")
    return await access_history(db, staff_profile_uuid)


@router.put("/staff-access/{staff_profile_uuid}/dashboard", response_model=StaffAccessListResponse)
async def update_sub_admin_dashboard(
    staff_profile_uuid: UUID,
    payload: SubAdminAccessUpdate,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> StaffAccessListResponse:
    if not await is_primary_admin(
        db, auth_user_uuid=current_user.id, staff_profile_uuid=current_user.staff_profile_uuid
    ):
        raise HTTPException(403, detail="Only the Main Admin may manage Sub Admin access.")
    try:
        await update_access(
            db, staff_id=staff_profile_uuid, actor_id=current_user.id, update=payload
        )
    except SubAdminAccessTargetMissing as exc:
        raise HTTPException(404, detail="Sub Admin account not found.") from exc
    except InvalidSubAdminAgents as exc:
        raise field_issues_error(
            [FieldIssue(("grants",), "Choose existing Agents in the assigned line.")]
        ) from exc
    except SubAdminTeamsNeedReassignment as exc:
        raise HTTPException(
            409, detail="Reassign this Sub Admin’s live teams before deactivation."
        ) from exc
    except SubAdminAccessConflict as exc:
        raise HTTPException(
            409, detail="Access changed or cannot be activated. Reload the account and try again."
        ) from exc
    return await get_staff_access(current_user, db)


@router.put(
    "/staff-access/{staff_profile_uuid}/features",
    response_model=StaffAccessListResponse,
)
async def update_staff_feature(
    staff_profile_uuid: UUID,
    payload: StaffFeatureUpdateRequest,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> StaffAccessListResponse:
    try:
        await set_staff_feature(
            db,
            actor_uuid=current_user.id,
            actor_staff_profile_uuid=current_user.staff_profile_uuid,
            target_staff_profile_uuid=staff_profile_uuid,
            feature=payload.feature,
            enabled=payload.enabled,
            actor_role=current_user.role,
        )
    except PrimaryAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the Main Admin may manage staff feature access.",
        ) from exc
    except InvalidStaffFeatureTarget as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Feature grants may target only an active Sub Admin.",
        ) from exc

    entries, additional_count = await list_staff_access(db)
    return StaffAccessListResponse(
        entries=[StaffAccessEntry(**entry) for entry in entries],
        additional_admin_limit=ADDITIONAL_ADMIN_LIMIT,
        additional_admin_count=additional_count,
    )


async def _check_account_target(db, actor, target):
    if actor.admin_grants is not None:
        try:
            await require_nonstaff_account(db, target)
        except AdminUserNotFound as exc:
            raise HTTPException(404, "Account not found.") from exc


@router.get("/users/{auth_user_uuid}/contact-history", response_model=ContactHistoryResponse)
async def contact_history(
    auth_user_uuid: UUID,
    response: Response,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> ContactHistoryResponse:
    """CS-025 permanent phone/email history, old values included.

    Platform Admin only (the dependency and the table's RLS policy both say
    so; the account holder cannot read it). Every read is audited.
    """
    response.headers["Cache-Control"] = "private, no-store"
    await _check_account_target(db, current_user, auth_user_uuid)
    entries = await contact_change.history_for_admin(
        db,
        target_uuid=auth_user_uuid,
        actor=contact_change.Actor(user_uuid=current_user.id, role=current_user.role),
    )
    return ContactHistoryResponse(entries=entries)


@router.post("/users/{auth_user_uuid}/delete", response_model=MessageResponse)
async def delete_user(
    auth_user_uuid: UUID,
    payload: AdminAccountDeleteRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
    cache: RedisCache = Depends(get_cache),
) -> MessageResponse:
    """FR-17.4 — Admin removal of a suspicious account. Admin-only (not Sub
    Admin): mirrors the require_platform_admin wall on the other irreversible
    platform-identity actions above (staff provisioning, agent-app review)."""
    if auth_user_uuid == current_user.id:
        # This path never blacklists the caller's own current access token
        # (actor_jti is always None here) — self-deletion belongs to
        # DELETE /auth/me, which does. Rejecting outright avoids a soft-deleted
        # Admin whose live token keeps working for the rest of its TTL.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use account settings to delete your own account.",
        )
    await _check_account_target(db, current_user, auth_user_uuid)
    try:
        await delete_account(
            db,
            cache,
            target_auth_user_uuid=auth_user_uuid,
            actor_auth_user_uuid=current_user.id,
            actor_jti=None,
            actor_access_token_exp=None,
            reason=payload.reason,
            ip=get_client_ip(request),
            user_agent=request.headers.get("user-agent"),
            actor_role=current_user.role,
        )
    except AccountNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Account not found."
        ) from exc
    except AccountAlreadyDeleted as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This account has already been deleted.",
        ) from exc
    except AdminHasDirectReports as exc:
        raise HTTPException(
            409, "Transfer this Admin's Sub Admins before removing the account."
        ) from exc
    except PrimaryAdminDeletionForbidden as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The Main Admin cannot be deleted without an explicit ownership transfer.",
        ) from exc
    return MessageResponse(message="Account deleted.")


def _client_profiles_read(
    profiles: Sequence[ClientProfile], managers: dict[UUID, ClientRelationshipManagerName]
) -> list[AdminClientProfileRead]:
    return [
        AdminClientProfileRead.model_validate(profile, from_attributes=True).model_copy(
            update={"relationship_manager": managers.get(profile.id)}
        )
        for profile in profiles
    ]


@router.get("/users", response_model=AdminUserListResponse)
async def list_users(
    response: Response,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=100),
    status_filter: (
        Literal["active", "suspended", "pending_password_reset", "soft_deleted"] | None
    ) = Query(default=None, alias="status"),
    role: (
        Literal["admin", "sub_admin", "telecaller", "employee", "agent", "client"] | None
    ) = Query(default=None),
    business_line: Literal["loans", "real_estate"] | None = Query(default=None),
    created_from: datetime | None = Query(default=None),
    created_to: datetime | None = Query(default=None),
    never_logged_in: bool | None = Query(default=None),
    staff_only: bool = Query(default=False),
    department: Literal["loans", "real_estate"] | None = Query(default=None),
    product_id: UUID | None = Query(default=None),
    team_manager: UUID | None = Query(default=None),
    current_user: CurrentUser = Depends(require_platform_admin),  # noqa: ARG001
    db: AsyncSession = Depends(get_db),
) -> AdminUserListResponse:
    """The operational account directory.

    Filtering is server-side because the console pages this list: filtering only
    the fetched page meant a match on page three was invisible from page one.
    Every parameter is optional and omitting all of them preserves the original
    unfiltered behavior. `staff_only`, `department`, `product_id` and
    `team_manager` (a Sub Admin's staff profile id) filter staff profiles for
    the Teams page's All staff view; a delegated Admin still gets no staff.
    """
    response.headers["Cache-Control"] = "private, no-store"
    exclude_staff = current_user.admin_grants is not None
    users, total = await list_operational_users(
        db,
        limit=limit,
        offset=offset,
        search=search,
        statuses=[UserStatus(status_filter)] if status_filter else None,
        role=role,
        business_line=business_line,
        created_from=created_from,
        created_to=created_to,
        never_logged_in=never_logged_in,
        exclude_staff=exclude_staff,
        staff_only=staff_only,
        department=department,
        product_id=product_id,
        team_manager=team_manager,
    )
    role_profiles = await role_profiles_for_users(db, [user.id for user, _, _ in users])
    managers = await client_relationships.managers_for_profiles(
        db, [profile.id for _, _, profiles in users for profile in profiles]
    )
    return AdminUserListResponse(
        users=[
            AdminUserRead(
                role_profiles=role_profiles.get(user.id, []),
                id=user.id,
                first_name=user.first_name,
                last_name=user.last_name,
                mobile=operational_mobile_for(user),
                email=operational_email_for(user),
                status=user.status.value,
                roles=roles,
                client_profiles=_client_profiles_read(client_profiles, managers),
                created_at=user.created_at,
                last_login_at=user.last_login_at,
            )
            for user, roles, client_profiles in users
        ],
        total=total,
        staff_excluded=exclude_staff,
    )


@router.post(
    "/users/{auth_user_uuid}/invite-link",
    response_model=StaffInviteLinkRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_staff_invite_link(
    auth_user_uuid: UUID,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> StaffInviteLinkRead:
    """Issue a first-login link so the temp password never has to be relayed.

    Creating one revokes the invitee's outstanding link: two live links would
    mean two working credentials for one account. The raw token is returned
    exactly once, here, and only its SHA-256 hash is stored.
    """
    try:
        link, token = await staff_invites.create_invite_link(
            db,
            auth_user_uuid=auth_user_uuid,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except staff_invites.StaffInviteNotAllowed as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only an active staff account that has not set its own password can be invited.",
        ) from exc
    return StaffInviteLinkRead(
        id=link.id,
        share_path=f"/staff-invite/{token}",
        expires_at=link.expires_at,
    )


@router.delete("/invite-links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_staff_invite_link(
    link_id: UUID,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    try:
        await staff_invites.revoke_invite_link(db, link_uuid=link_id, actor_uuid=current_user.id)
    except staff_invites.StaffInviteNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation link not found.") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/agent-invites", response_model=AgentInviteCandidateListResponse)
async def list_agent_invite_candidates(
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AgentInviteCandidateListResponse:
    """List approved Agents who still need to choose their first password."""
    candidates = await agent_invites.list_candidates(db)
    return AgentInviteCandidateListResponse(
        agents=[
            AgentInviteCandidateRead.model_validate(candidate, from_attributes=True)
            for candidate in candidates
        ]
    )


@router.post(
    "/agents/{application_id}/invite-link",
    response_model=AgentInviteLinkRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_agent_invite_link(
    application_id: UUID,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AgentInviteLinkRead:
    try:
        link, token = await agent_invites.create_invite_link(
            db,
            application_uuid=application_id,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except agent_invites.AgentInviteNotAllowed as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only an active approved Agent who has not set a password can be invited.",
        ) from exc
    return AgentInviteLinkRead(
        id=link.id,
        share_path=f"/agent-invite/{token}",
        expires_at=link.expires_at,
    )


@router.delete("/agent-invite-links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_agent_invite_link(
    link_id: UUID,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    try:
        await agent_invites.revoke_invite_link(
            db,
            link_uuid=link_id,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except agent_invites.AgentInviteNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation link not found.") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/users/{auth_user_uuid}/status", response_model=AdminUserRead)
async def update_user_status(
    auth_user_uuid: UUID,
    payload: AdminUserStatusUpdateRequest,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminUserRead:
    await _check_account_target(db, current_user, auth_user_uuid)
    try:
        user = await set_operational_user_status(
            db,
            target_user_uuid=auth_user_uuid,
            target_status=UserStatus(payload.status),
            reason=payload.reason,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except AdminUserNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Account not found."
        ) from exc
    except AdminUserUpdateForbidden as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This account cannot be updated through the Admin status control.",
        ) from exc
    roles = await operational_roles_for(db, user.id)
    client_profiles = await operational_client_profiles_for(db, user.id)
    managers = await client_relationships.managers_for_profiles(
        db, [profile.id for profile in client_profiles]
    )
    return AdminUserRead(
        role_profiles=(await role_profiles_for_users(db, [user.id])).get(user.id, []),
        id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        mobile=operational_mobile_for(user),
        email=operational_email_for(user),
        status=user.status.value,
        roles=roles,
        client_profiles=_client_profiles_read(client_profiles, managers),
        created_at=user.created_at,
        last_login_at=user.last_login_at,
    )


@router.patch("/users/{auth_user_uuid}/loan-specialty", response_model=list[RoleProfileRead])
async def update_staff_loan_specialty(
    auth_user_uuid: UUID,
    payload: StaffSpecialtyUpdateRequest,
    response: Response,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> list[RoleProfileRead]:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        await set_staff_specialty(
            db,
            user_id=auth_user_uuid,
            product_id=payload.loan_specialty_id,
            actor_id=current_user.id,
        )
    except AdminUserNotFound as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Active Telecaller or Officer not found."
        ) from exc
    except InvalidLoanSpecialty as exc:
        raise field_issues_error(
            [
                FieldIssue(
                    ("loan_specialty_id",),
                    "Choose an active product for a Loans Telecaller or Officer.",
                )
            ]
        ) from exc
    return (await role_profiles_for_users(db, [auth_user_uuid])).get(auth_user_uuid, [])


@router.get("/product-staffing", response_model=ProductStaffingResponse)
async def get_product_staffing(
    response: Response,
    current_user: CurrentUser = Depends(require_platform_admin),  # noqa: ARG001
    db: AsyncSession = Depends(get_db),
) -> ProductStaffingResponse:
    """Every catalogue product with its specialist Telecallers and Officers,
    open and unassigned leads, open tasks and a coverage flag, plus the
    unspecialised staff Admin can assign. Platform Admin only."""
    response.headers["Cache-Control"] = "private, no-store"
    return await product_staffing(db)


@router.get("/agents", response_model=AgentApplicationListResponse)
async def list_agent_applications(
    status_filter: Literal["pending", "approved", "rejected", "all"] = Query(
        default="pending", alias="status"
    ),
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AgentApplicationListResponse:
    """Defaults to the pending queue, which is what the console opens on.

    `status` was previously hardcoded, so an Admin had no way to look back at
    what they had already approved or rejected. Omitting the parameter keeps the
    original behavior; `status=all` clears the filter. "all" is an explicit
    member rather than an empty string because FastAPI validates `""` against
    the Literal and rejects it rather than reading it as "unset".
    """
    statement = select(AgentApplication).order_by(AgentApplication.created_at.desc())
    if status_filter != "all":
        statement = statement.where(AgentApplication.status == SubmissionStatus(status_filter))
    rows = (await db.scalars(statement)).all()
    return AgentApplicationListResponse(applications=await _with_relationship_managers(db, rows))


async def _with_relationship_managers(
    db: AsyncSession, applications: Sequence[AgentApplication]
) -> list[AgentApplicationRead]:
    """Approved applications carry the Agent profile id and its Relationship
    Manager (confined ``agent_relationship_managers`` read)."""
    approved = [a.id for a in applications if a.status == SubmissionStatus.APPROVED]
    profiles = (
        dict(
            (
                await db.execute(
                    select(AgentProfile.application_uuid, AgentProfile.id).where(
                        AgentProfile.application_uuid.in_(approved)
                    )
                )
            ).all()
        )
        if approved
        else {}
    )
    managers = await relationship_managers_for(db, list(profiles.values()))
    reads = []
    for application in applications:
        read = AgentApplicationRead.model_validate(application, from_attributes=True)
        profile_id = profiles.get(application.id)
        if profile_id is not None:
            read.agent_profile_id = profile_id
            read.relationship_manager = managers.get(profile_id)
        reads.append(read)
    return reads


@router.get("/agents/{application_id}", response_model=AgentApplicationDetailRead)
async def get_agent_application(
    application_id: UUID,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AgentApplicationDetailRead:
    """Detail view, not fields on the list: presign_download URLs are 5-minute
    signed links, so minting them at list time would leave most of them dead
    before an admin finishes scrolling. Fetched on dialog-open instead."""
    application = await db.scalar(
        select(AgentApplication).where(AgentApplication.id == application_id)
    )
    if application is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    doc_refs: list[tuple[str, str | None]] = [
        ("aadhaar_front", application.aadhaar_ref),
        ("aadhaar_back", application.aadhaar_back_ref),
        ("pan", application.pan_ref),
        ("photo", application.photo_ref),
    ]
    documents = [
        AgentApplicationDocument(doc_type=doc_type, download_url=storage.presign_download(ref))
        for doc_type, ref in doc_refs
        if ref is not None
    ]
    (read,) = await _with_relationship_managers(db, [application])
    return AgentApplicationDetailRead(
        **read.model_dump(),
        documents=documents,
        review_note=application.review_note,
    )


async def _require_main_admin(current_user: CurrentUser, db: AsyncSession, detail: str) -> None:
    if not await is_primary_admin(
        db, auth_user_uuid=current_user.id, staff_profile_uuid=current_user.staff_profile_uuid
    ):
        raise HTTPException(403, detail=detail)


@router.get(
    "/agents/{agent_id}/relationship-manager/options",
    response_model=list[RelationshipManagerOption],
)
async def list_relationship_manager_options(
    agent_id: UUID,
    response: Response,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> list[RelationshipManagerOption]:
    """Sub Admins with an active Relationship Manager grant that can take this
    Agent (by Agent profile id). Main Admin only."""
    await _require_main_admin(
        current_user, db, "Only the Main Admin can assign Relationship Managers."
    )
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await relationship_manager_options(db, agent_id)
    except RelationshipAgentMissing as exc:
        raise HTTPException(404, detail="Agent not found.") from exc


@router.put("/agents/{agent_id}/relationship-manager", response_model=AgentRelationshipManagerRead)
async def set_agent_relationship_manager(
    agent_id: UUID,
    payload: AgentRelationshipManagerUpdate,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AgentRelationshipManagerRead:
    """Give an Agent exactly one Relationship Manager (or none). The Agent
    leaves every other Relationship Manager's list; no Sub Admin is signed
    out. Main Admin only."""
    await _require_main_admin(
        current_user, db, "Only the Main Admin can assign Relationship Managers."
    )
    try:
        manager = await assign_relationship_manager(
            db,
            agent_id=agent_id,
            sub_admin_profile_id=payload.sub_admin_profile_id,
            actor_id=current_user.id,
        )
    except RelationshipAgentMissing as exc:
        raise HTTPException(404, detail="Agent not found.") from exc
    except RelationshipAgentInactive as exc:
        raise HTTPException(
            409, detail="Only an active Agent can be given a Relationship Manager."
        ) from exc
    except RelationshipManagerUnavailable as exc:
        raise HTTPException(
            422,
            detail="Choose an active Relationship Manager whose access covers the Agent's line.",
        ) from exc
    except RelationshipManagerFull as exc:
        raise HTTPException(
            409, detail="This Relationship Manager already has 100 Agents on that line."
        ) from exc
    return AgentRelationshipManagerRead(agent_profile_id=agent_id, relationship_manager=manager)


@router.get(
    "/clients/{client_profile_id}/relationship-manager",
    response_model=ClientRelationshipManagerOptions,
)
async def get_client_relationship_manager(
    client_profile_id: UUID,
    response: Response,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> ClientRelationshipManagerOptions:
    """A client profile's Relationship Manager and the active Relationship
    Managers on its department, with their client counts. Main Admin only."""
    await _require_main_admin(
        current_user, db, "Only the Main Admin can assign Relationship Managers."
    )
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await client_relationships.admin_options(db, client_profile_id)
    except client_relationships.ClientProfileMissing as exc:
        raise HTTPException(404, detail="Client not found.") from exc


@router.put(
    "/clients/{client_profile_id}/relationship-manager",
    response_model=ClientRelationshipManagerRead,
)
async def set_client_relationship_manager(
    client_profile_id: UUID,
    payload: ClientRelationshipManagerUpdate,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> ClientRelationshipManagerRead:
    """Give a client profile one Relationship Manager on its department, or
    none (which also stops automatic assignment for it). Main Admin only."""
    await _require_main_admin(
        current_user, db, "Only the Main Admin can assign Relationship Managers."
    )
    try:
        return await client_relationships.admin_set(
            db,
            client_profile_id=client_profile_id,
            sub_admin_profile_id=payload.sub_admin_profile_id,
            actor_id=current_user.id,
        )
    except client_relationships.ClientProfileMissing as exc:
        raise HTTPException(404, detail="Client not found.") from exc
    except client_relationships.ClientProfileInactive as exc:
        raise HTTPException(
            409, detail="Only an active client can be given a Relationship Manager."
        ) from exc
    except client_relationships.ClientRelationshipManagerUnavailable as exc:
        raise HTTPException(
            422,
            detail="Choose an active Relationship Manager whose access covers the client's line.",
        ) from exc


@router.post("/agents/{application_id}/approve", response_model=AgentApproveResponse)
async def approve_agent(
    application_id: UUID,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AgentApproveResponse:
    try:
        result = await approve_agent_application(
            db,
            application_id,
            current_user.staff_profile_uuid,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except AgentApplicationAlreadyReviewed as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This application has already been reviewed.",
        ) from exc
    except AgentApplicationAccountConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This account cannot be upgraded to Agent. Ask the applicant to apply again "
                "with a different mobile number, verify it by OTP and use an email address "
                "that is not linked to another account."
            ),
        ) from exc
    except AgentApplicationEmailConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This email already belongs to another account. Ask the applicant "
                "to apply again with a different email."
            ),
        ) from exc
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")
    profile, temp_password = result
    return AgentApproveResponse(
        agent_code=profile.agent_code,
        business_line=profile.business_line,
        temp_password=temp_password,
    )


@router.post("/agents/{application_id}/reject", response_model=AgentApplicationRead)
async def reject_agent(
    application_id: UUID,
    payload: AgentRejectRequest,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AgentApplicationRead:
    try:
        ok = await reject_agent_application(
            db,
            application_id,
            current_user.staff_profile_uuid,
            payload.note,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except AgentApplicationAlreadyReviewed as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This application has already been reviewed.",
        ) from exc
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")
    application = await db.scalar(
        select(AgentApplication).where(AgentApplication.id == application_id)
    )
    if application is None:  # pragma: no cover — admin RLS always sees the row it just rejected
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")
    return AgentApplicationRead.model_validate(application, from_attributes=True)


@router.get("/employees", response_model=list[AdminEmployeeRead])
async def list_employees(
    business_line: str | None = None,
    role: Literal["employee", "telecaller"] | None = None,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AdminEmployeeRead]:
    business_line = limit_line(current_user, "admin.list_employees", business_line)
    rows = await list_active_employees(
        db, business_line, StaffRole(role) if role else StaffRole.EMPLOYEE
    )
    return [
        AdminEmployeeRead(
            id=profile.id,
            staff_code=profile.staff_code,
            business_line=profile.business_line,
            first_name=user.first_name,
            last_name=user.last_name,
        )
        for profile, user in rows
    ]


async def _finance_session(response: Response) -> AsyncIterator[AsyncSession]:
    """The owner session the payroll reads need (their tables are deny-all for
    api_user). The staff overview service applies the department rule itself."""
    response.headers["Cache-Control"] = "private, no-store"
    async with database.AsyncSessionLocal() as db, db.begin():
        yield db


@router.get("/staff/{staff_id}/overview", response_model=StaffOverview)
async def staff_overview(
    staff_id: UUID,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(_finance_session, scope="function"),
) -> StaffOverview:
    """Everything an Admin may see about one staff member, read-only (round 6).

    Platform Admin only. A delegated Admin needs the ``admin.staff_overview``
    grant and sees only staff wholly inside its departments, without contact
    details. An unknown or out-of-scope id is a 404. Every read is audited.
    """
    return await staff_overview_service.overview(db, current_user, staff_id)


def admin_lead_list_filters(
    resubmitted: bool | None = Query(
        default=None, description="Only leads the Agent resubmitted (true) or never did (false)."
    ),
    expired: bool | None = Query(
        default=None, description="Only leads whose Agent window ended (true) or did not (false)."
    ),
    reassigned: bool | None = Query(
        default=None,
        description="Only leads moved to a Telecaller after a hand-over (true) or never (false).",
    ),
    product_id: list[UUID] | None = Query(
        default=None,
        max_length=MAX_FILTER_VALUES,
        description="The lead's product, or a loan application of it; any of these.",
    ),
    telecaller_code: list[str] | None = Query(
        default=None,
        max_length=MAX_FILTER_VALUES,
        description="Staff codes of the assigned Telecaller; any of these.",
    ),
    officer_code: list[str] | None = Query(
        default=None,
        max_length=MAX_FILTER_VALUES,
        description="Staff codes of the Officer on the latest open task; any of these.",
    ),
) -> LeadListFilters:
    """Round 4 lead list filters for the Admin lead lists (server-side, since
    those lists are paginated). Values of one filter are alternatives and at
    most 50 are accepted; a malformed staff code is a 422."""
    codes = {"telecaller_code": telecaller_code, "officer_code": officer_code}
    for name, values in codes.items():
        if any(not STAFF_CODE_PATTERN.fullmatch(value) for value in values or ()):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"{name} must be a staff code."
            )
    return LeadListFilters(
        resubmitted=resubmitted,
        expired=expired,
        reassigned=reassigned,
        product_ids=filter_values(product_id),
        telecaller_codes=filter_values(telecaller_code),
        officer_codes=filter_values(officer_code),
    )


@router.get("/leads", response_model=list[AdminLeadRead])
async def list_leads(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(require_platform_admin),
    lead_number: int | None = Depends(lead_number_filter),
    filters: LeadListFilters = Depends(admin_lead_list_filters),
    db: AsyncSession = Depends(get_db),
) -> list[AdminLeadRead]:
    leads = await list_unassigned_leads(db, limit, offset, lead_number=lead_number, filters=filters)
    labels = await product_labels(db, (lead.product_id for lead in leads))
    officers = await lead_officers(db, (lead.id for lead in leads))
    progress = await progress_for(leads)
    return [
        AdminLeadRead(
            id=lead.id,
            lead_ref=lead.lead_ref,
            name=lead.name,
            mobile=lead.mobile,
            business_line=lead.business_line,
            origin=lead.origin,
            created_at=lead.created_at,
            resubmit_count=lead.resubmit_count,
            last_resubmitted_at=lead.last_resubmitted_at,
            product_id=lead.product_id,
            product_label=labels.get(lead.product_id) if lead.product_id else None,
            agent_expired_at=lead.agent_expired_at,
            reassign_count=lead.reassign_count,
            last_reassigned_at=lead.last_reassigned_at,
            officer=officers.get(lead.id),
            lead_progress=progress[lead.id].progress,
            needs_review=progress[lead.id].needs_review,
        )
        for lead in leads
    ]


@router.get("/leads/assigned", response_model=list[AdminAssignedLeadRead])
async def list_assigned(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(require_platform_admin),
    lead_number: int | None = Depends(lead_number_filter),
    filters: LeadListFilters = Depends(admin_lead_list_filters),
    db: AsyncSession = Depends(get_db),
) -> list[AdminAssignedLeadRead]:
    rows = await list_assigned_leads(db, limit, offset, lead_number=lead_number, filters=filters)
    labels = await product_labels(db, (lead.product_id for lead, _, _ in rows))
    officers = await lead_officers(db, (lead.id for lead, _, _ in rows))
    progress = await progress_for([lead for lead, _, _ in rows])
    return [
        AdminAssignedLeadRead(
            id=lead.id,
            lead_ref=lead.lead_ref,
            name=lead.name,
            mobile=lead.mobile,
            business_line=lead.business_line,
            origin=lead.origin,
            status=lead.status,
            assigned_telecaller_staff_profile_uuid=staff.id if staff else None,
            assigned_telecaller_name=(
                f"{user.first_name} {user.last_name}" if user is not None else None
            ),
            assigned_telecaller_staff_code=staff.staff_code if staff else None,
            created_at=lead.created_at,
            updated_at=lead.updated_at,
            resubmit_count=lead.resubmit_count,
            last_resubmitted_at=lead.last_resubmitted_at,
            product_id=lead.product_id,
            product_label=labels.get(lead.product_id) if lead.product_id else None,
            agent_expired_at=lead.agent_expired_at,
            reassign_count=lead.reassign_count,
            last_reassigned_at=lead.last_reassigned_at,
            officer=officers.get(lead.id),
            lead_progress=progress[lead.id].progress,
            needs_review=progress[lead.id].needs_review,
        )
        for lead, staff, user in rows
    ]


@router.get("/leads/{lead_id}/details", response_model=AdminLeadDetailsRead)
async def get_lead_details(
    lead_id: UUID,
    response: Response,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminLeadDetailsRead:
    response.headers["Cache-Control"] = "private, no-store"
    actor = DetailActor(role="admin", subject_uuid=current_user.id, auth_user_uuid=current_user.id)
    try:
        lead = await get_lead_details_for_actor(db, lead_id, actor)
    except LeadDetailsNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lead not found.") from exc
    # What the client applied for and when (loan applications, enquiries,
    # site visits, deals), newest first.
    requests = (await request_summaries_for_leads(db, [lead.id]))[lead.id]
    return AdminLeadDetailsRead(
        **to_lead_details_read(lead, actor).model_dump(),
        lead_ref=lead.lead_ref,
        requests=requests,
        chat_inquiries=await list_chat_inquiries(db, lead.id),
    )


@router.patch("/leads/{lead_id}/details", response_model=LeadDetailsRead)
async def update_lead_details(
    lead_id: UUID,
    payload: AdminLeadDetailsPatch,
    response: Response,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> LeadDetailsRead:
    response.headers["Cache-Control"] = "private, no-store"
    actor = DetailActor(role="admin", subject_uuid=current_user.id, auth_user_uuid=current_user.id)
    try:
        lead = await get_lead_details_for_actor(db, lead_id, actor)
    except LeadDetailsNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lead not found.") from exc
    try:
        lead = await patch_owned_lead_details(
            db,
            lead=lead,
            payload=payload,
            actor=actor,
            admin_reason=payload.reason,
        )
    except LeadDetailsClosed as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, CLOSED_LEAD_MESSAGE) from exc
    except LeadDetailsLocked as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Lead details changed concurrently; reload and try again.",
        ) from exc
    return to_lead_details_read(lead, actor)


@router.get("/tasks", response_model=list[AdminTaskRead])
async def list_tasks(
    status_filter: TaskStatus | None = None,
    task_type_filter: TaskType | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AdminTaskRead]:
    tasks = await list_tasks_for_admin(
        db,
        status_filter,
        task_type_filter,
        limit=limit,
    )
    return [
        AdminTaskRead(
            id=view.task.id,
            lead_uuid=view.task.lead_uuid,
            raised_by_staff_profile_uuid=view.task.raised_by_staff_profile_uuid,
            assigned_employee_profile_uuid=view.task.assigned_employee_profile_uuid,
            lead_name=view.lead_name,
            lead_mobile=view.lead_mobile,
            raised_by_telecaller_name=view.raised_by_telecaller_name,
            assigned_employee_name=view.assigned_employee_name,
            business_line=view.task.business_line,
            task_type=view.task.task_type,
            status=view.task.status,
            outcome=view.task.outcome,
            notes=view.task.notes,
            due_at=view.task.due_at,
            created_at=view.task.created_at,
            updated_at=view.task.updated_at,
        )
        for view in tasks
    ]


@router.get(
    "/tasks/{task_id}/feedback-media",
    response_model=list[TaskFeedbackMediaRead],
)
async def list_task_feedback_for_admin(
    task_id: UUID,
    response: Response,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> list[TaskFeedbackMediaRead]:
    del current_user
    response.headers["Cache-Control"] = "private, no-store"
    task = await db.get(Task, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found.")
    return [
        TaskFeedbackMediaRead(
            id=item.id,
            kind=item.kind,
            content_type=item.content_type,
            size_bytes=item.size_bytes,
            created_at=item.created_at,
            preview_url=(
                storage.presign_preview(item.object_key) if item.kind == "image" else None
            ),
            download_url=storage.presign_download(item.object_key),
        )
        for item in await list_feedback_media(db, task_id)
    ]


@router.get("/loans", response_model=AdminLoanApplicationListResponse)
async def list_loan_applications(
    response: Response,
    status_filter: str | None = None,
    current_user: CurrentUser = Depends(require_platform_admin),  # noqa: ARG001
    db: AsyncSession = Depends(get_db),
    application_number: int | None = Depends(application_number_filter),
) -> AdminLoanApplicationListResponse:
    response.headers["Cache-Control"] = "private, no-store"
    applications = await list_applications_for_admin(db, status_filter, application_number)
    return AdminLoanApplicationListResponse(
        applications=[
            _to_admin_loan_application_read(a, include_intake=application_number is not None)
            for a in applications
        ]
    )


@router.patch("/loan-applications/{application_id}", response_model=AdminLoanApplicationRead)
async def update_loan_application_progress(
    application_id: UUID,
    payload: LoanApplicationProgressUpdate,
    response: Response,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminLoanApplicationRead:
    response.headers["Cache-Control"] = "private, no-store"
    application = await get_application_for_admin(db, application_id)
    if application is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Loan application not found.")

    try:
        application = await apply_progress_update(
            db,
            application,
            payload,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except TerminalApplication as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This application is already closed."
        ) from exc
    except InvalidLoanStatusTransition as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "That status change is not allowed from the current status."
        ) from exc
    except StatusReasonRequired as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "A reason is required when moving to rejected or on hold.",
        ) from exc
    except TermsNotAllowedAtStage as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Deal terms can only be set once the application has been submitted to a bank.",
        ) from exc
    except SanctionTermsRequired as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Add the approved amount and bank before moving the loan to Approved or a later stage.",
        ) from exc
    except UnknownBank as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown or inactive bank."
        ) from exc
    except BankNotAvailableForLoanType as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "This bank does not offer that loan type."
        ) from exc
    except ActiveApplicationOfSameType as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "The Client has another active application for this loan type, so this "
            "disbursed application can't be put back in progress.",
        ) from exc

    application = await get_application_for_admin(db, application_id)
    assert application is not None  # just updated it above
    return _to_admin_loan_application_read(application)


@router.get("/property-deals", response_model=AdminPropertyDealListResponse)
async def list_property_deals(
    status_filter: str | None = None,
    current_user: CurrentUser = Depends(require_platform_admin),  # noqa: ARG001
    db: AsyncSession = Depends(get_db),
    deal_number: int | None = Depends(deal_number_filter),
) -> AdminPropertyDealListResponse:
    deals = await list_deals_for_admin(db, status_filter, deal_number)
    return AdminPropertyDealListResponse(deals=[_to_admin_property_deal_read(d) for d in deals])


@router.patch("/property-deals/{deal_id}", response_model=AdminPropertyDealRead)
async def update_property_deal_progress(
    deal_id: UUID,
    payload: PropertyDealProgressUpdate,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminPropertyDealRead:
    deal = await get_deal_for_admin(db, deal_id)
    if deal is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Property deal not found.")

    try:
        deal = await apply_deal_progress_update(
            db,
            deal,
            payload,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except TerminalDeal as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "This deal is already closed.") from exc
    except InvalidDealStatusTransition as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "That status change is not allowed from the current status."
        ) from exc
    except DealStatusReasonRequired as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "A reason is required when moving to rejected or on hold.",
        ) from exc
    except DealTermsNotAllowedAtStage as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Deal terms can only be set once the deal has been booked.",
        ) from exc
    except UnknownSiteVisit as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown site visit for this client."
        ) from exc

    deal = await get_deal_for_admin(db, deal_id)
    assert deal is not None  # just updated it above
    return _to_admin_property_deal_read(deal)


def _to_support_ticket_admin_read(view: AdminTicketView) -> SupportTicketAdminRead:
    t = view.ticket
    return SupportTicketAdminRead(
        id=t.id,
        category=t.category,
        subject=t.subject,
        body=t.body,
        status=t.status,
        resolution_note=t.resolution_note,
        created_at=t.created_at,
        updated_at=t.updated_at,
        requester_name=view.requester_name,
        requester_mobile=view.requester_mobile,
    )


@router.get("/support-tickets", response_model=SupportTicketAdminListResponse)
async def list_support_tickets(
    status_filter: SupportStatus | None = Query(default=None, alias="status"),
    current_user: CurrentUser = Depends(require_platform_admin),  # noqa: ARG001
    db: AsyncSession = Depends(get_db),
) -> SupportTicketAdminListResponse:
    views = await list_support_tickets_for_admin(db, status_filter=status_filter)
    return SupportTicketAdminListResponse(tickets=[_to_support_ticket_admin_read(v) for v in views])


@router.patch("/support-tickets/{ticket_id}", response_model=SupportTicketAdminRead)
async def advance_support_ticket(
    ticket_id: UUID,
    payload: SupportTicketAdvanceRequest,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> SupportTicketAdminRead:
    try:
        ticket = await advance_ticket(
            db,
            ticket_id,
            target_status=payload.status,
            resolution_note=payload.resolution_note,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except TicketNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Support ticket not found.") from exc
    except TicketIllegalTransition as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "That status change is not allowed from the current status."
        ) from exc
    except TicketManagedWorkflow as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Use the mobile-change review workflow for this recovery ticket.",
        ) from exc

    view = await view_support_ticket_for_admin(db, ticket)
    return _to_support_ticket_admin_read(view)


def _to_audit_log_read(view: AuditEntryView) -> AuditLogRead:
    e = view.entry
    return AuditLogRead(
        id=e.id,
        actor_uuid=e.actor_uuid,
        actor_name=view.actor_name,
        actor_role=e.actor_role,
        action=e.action,
        entity_type=e.entity_type,
        entity_uuid=e.entity_uuid,
        business_line=e.business_line,
        detail=e.detail,
        created_at=e.created_at,
    )


@router.get("/audit-log", response_model=AuditLogListResponse)
async def list_audit_entries(
    action: AuditAction | None = Query(default=None),
    actor_uuid: UUID | None = Query(default=None),
    entity_type: str | None = Query(default=None, max_length=64),
    entity_uuid: UUID | None = Query(default=None),
    business_line: Literal["loans", "real_estate"] | None = Query(default=None),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: CurrentUser = Depends(require_platform_admin),  # noqa: ARG001
    db: AsyncSession = Depends(get_db),
) -> AuditLogListResponse:
    """Read-only activity feed (Admin design §5.6). Admin-only twice over: this
    guard, and `audit_log_select` in the database, which no other role satisfies.

    There is deliberately no POST/PATCH/DELETE counterpart anywhere in the API —
    the table grants `api_user` only SELECT/INSERT, and the INSERT path belongs to
    the services that perform audited actions, not to a caller.
    """
    views, total = await list_audit_log(
        db,
        action=action,
        actor_uuid=actor_uuid,
        entity_type=entity_type,
        entity_uuid=entity_uuid,
        business_line=business_line,
        since=since,
        until=until,
        limit=limit,
        offset=offset,
    )
    return AuditLogListResponse(entries=[_to_audit_log_read(v) for v in views], total=total)


# ---------------------------------------------------------------------------
# Loan config — loan types, banks, per-bank availability (FR-6.3/FR-6.4)
# ---------------------------------------------------------------------------


def _to_admin_loan_type_read(
    loan_type,
    application_count: int,
    enquiry_count: int = 0,  # noqa: ANN001
) -> AdminLoanTypeRead:
    return AdminLoanTypeRead(
        id=loan_type.id,
        name=loan_type.name,
        label=loan_type.label,
        active=loan_type.active,
        category=loan_type.category,
        display_order=loan_type.display_order,
        form_version=loan_type.form_version,
        form_schema=form_for_product(loan_type),
        public_visible=loan_type.public_visible,
        public_summary=loan_type.public_summary,
        public_description=loan_type.public_description,
        public_highlights=loan_type.public_highlights,
        public_eligibility=loan_type.public_eligibility,
        public_documents=loan_type.public_documents,
        public_faq=loan_type.public_faq,
        homepage_featured=loan_type.homepage_featured,
        homepage_feature_order=loan_type.homepage_feature_order,
        created_at=loan_type.created_at,
        updated_at=loan_type.updated_at,
        application_count=application_count,
        enquiry_count=enquiry_count,
    )


def _to_admin_bank_read(bank, count: int, offer_count: int = 0) -> AdminBankRead:  # noqa: ANN001
    logo_url, logo_source, logo_verified_at = provider_logo_metadata(bank)
    return AdminBankRead(
        id=bank.id,
        name=bank.name,
        legal_name=bank.legal_name,
        provider_type=bank.provider_type,
        logo_key=bank.logo_key,
        logo_url=logo_url,
        logo_source=logo_source,
        logo_verified_at=logo_verified_at,
        active=bank.active,
        created_at=bank.created_at,
        updated_at=bank.updated_at,
        application_count=count,
        offer_count=offer_count,
    )


@router.get("/loan-types", response_model=AdminLoanTypeListResponse)
async def list_admin_loan_types(
    current_user: CurrentUser = Depends(require_platform_admin),  # noqa: ARG001
    db: AsyncSession = Depends(get_db),
) -> AdminLoanTypeListResponse:
    loan_types = await list_loan_types(db)
    application_counts = await loan_type_application_counts(db)
    enquiry_counts = await loan_type_enquiry_counts(db)
    return AdminLoanTypeListResponse(
        loan_types=[
            _to_admin_loan_type_read(
                lt, application_counts.get(lt.id, 0), enquiry_counts.get(lt.id, 0)
            )
            for lt in loan_types
        ]
    )


@router.post("/loan-types", response_model=AdminLoanTypeRead, status_code=status.HTTP_201_CREATED)
async def create_admin_loan_type(
    payload: LoanTypeCreate,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminLoanTypeRead:
    try:
        loan_type = await create_loan_type(
            db, payload, actor_uuid=current_user.id, actor_role=current_user.role
        )
    except DuplicateLoanTypeName as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A loan type with an equivalent name already exists."
        ) from exc
    return _to_admin_loan_type_read(loan_type, 0, 0)


@router.patch("/loan-types/{loan_type_id}", response_model=AdminLoanTypeRead)
async def update_admin_loan_type(
    loan_type_id: UUID,
    payload: LoanTypeUpdate,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminLoanTypeRead:
    try:
        loan_type = await update_loan_type(
            db, loan_type_id, payload, actor_uuid=current_user.id, actor_role=current_user.role
        )
    except LoanTypeNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Loan type not found.") from exc
    except InvalidProductForm as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    application_counts = await loan_type_application_counts(db)
    enquiry_counts = await loan_type_enquiry_counts(db)
    return _to_admin_loan_type_read(
        loan_type,
        application_counts.get(loan_type.id, 0),
        enquiry_counts.get(loan_type.id, 0),
    )


@router.delete("/loan-types/{loan_type_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_admin_loan_type(
    loan_type_id: UUID,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    try:
        await delete_loan_type(
            db, loan_type_id, actor_uuid=current_user.id, actor_role=current_user.role
        )
    except LoanTypeNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Financial product not found.") from exc
    except LoanTypeInUse as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This product has applications, enquiries, leads, specialists or provider offers. "
            "Deactivate it instead.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/banks", response_model=AdminBankListResponse)
async def list_admin_banks(
    current_user: CurrentUser = Depends(require_platform_admin),  # noqa: ARG001
    db: AsyncSession = Depends(get_db),
) -> AdminBankListResponse:
    banks = await list_banks(db)
    counts = await bank_application_counts(db)
    offer_counts = await bank_offer_counts(db)
    return AdminBankListResponse(
        banks=[
            _to_admin_bank_read(b, counts.get(b.id, 0), offer_counts.get(b.id, 0)) for b in banks
        ]
    )


@router.post("/banks", response_model=AdminBankRead, status_code=status.HTTP_201_CREATED)
async def create_admin_bank(
    payload: BankCreate,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminBankRead:
    try:
        bank = await create_bank(
            db, payload, actor_uuid=current_user.id, actor_role=current_user.role
        )
    except DuplicateBankName as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A bank with an equivalent name already exists."
        ) from exc
    except ProviderLogoInvalid as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Use a reviewed built-in logo or the managed provider-logo upload flow.",
        ) from exc
    return _to_admin_bank_read(bank, 0)


@router.patch("/banks/{bank_id}", response_model=AdminBankRead)
async def update_admin_bank(
    bank_id: UUID,
    payload: BankUpdate,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminBankRead:
    try:
        bank = await update_bank(
            db, bank_id, payload, actor_uuid=current_user.id, actor_role=current_user.role
        )
    except BankNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bank not found.") from exc
    except DuplicateBankName as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A bank with an equivalent name already exists."
        ) from exc
    except ProviderLogoInvalid as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Use a reviewed built-in logo or the managed provider-logo upload flow.",
        ) from exc
    counts = await bank_application_counts(db)
    offer_counts = await bank_offer_counts(db)
    return _to_admin_bank_read(bank, counts.get(bank.id, 0), offer_counts.get(bank.id, 0))


@router.delete("/banks/{bank_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_admin_bank(
    bank_id: UUID,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    try:
        await delete_bank(
            db,
            bank_id,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except BankNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provider not found.") from exc
    except BankInUse as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This provider is referenced by an application or offer. Disable it instead.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _to_admin_provider_offer_read(
    offer,
    product_label: str,
    provider_name: str,  # noqa: ANN001
) -> AdminProviderOfferRead:
    return AdminProviderOfferRead(
        id=offer.id,
        loan_type_id=offer.loan_type_id,
        bank_id=offer.bank_id,
        product_label=product_label,
        provider_name=provider_name,
        offer_name=offer.offer_name,
        summary=offer.summary,
        published=offer.published,
        display_order=offer.display_order,
        min_amount=offer.min_amount,
        max_amount=offer.max_amount,
        min_interest_rate=offer.min_interest_rate,
        max_interest_rate=offer.max_interest_rate,
        min_tenure_months=offer.min_tenure_months,
        max_tenure_months=offer.max_tenure_months,
        processing_fee_text=offer.processing_fee_text,
        eligibility_summary=offer.eligibility_summary,
        last_verified_at=offer.last_verified_at,
        created_at=offer.created_at,
        updated_at=offer.updated_at,
    )


@router.get("/product-provider-offers", response_model=AdminProviderOfferListResponse)
async def list_product_provider_offers(
    current_user: CurrentUser = Depends(require_platform_admin),  # noqa: ARG001
    db: AsyncSession = Depends(get_db),
) -> AdminProviderOfferListResponse:
    rows = await list_admin_provider_offers(db)
    return AdminProviderOfferListResponse(
        offers=[
            _to_admin_provider_offer_read(offer, product.label, provider.name)
            for offer, product, provider in rows
        ]
    )


@router.post(
    "/product-provider-offers",
    response_model=AdminProviderOfferRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_product_provider_offer(
    payload: ProviderOfferCreate,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminProviderOfferRead:
    try:
        offer = await create_provider_offer(
            db, payload, actor_uuid=current_user.id, actor_role=current_user.role
        )
    except ProductOrProviderNotFound as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Financial product or provider not found."
        ) from exc
    except ProviderOfferInvalid as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Publish only when the product and provider are active and the terms are verified.",
        ) from exc
    rows = await list_admin_provider_offers(db)
    row = next(item for item in rows if item[0].id == offer.id)
    return _to_admin_provider_offer_read(offer, row[1].label, row[2].name)


@router.patch("/product-provider-offers/{offer_id}", response_model=AdminProviderOfferRead)
async def edit_product_provider_offer(
    offer_id: UUID,
    payload: ProviderOfferUpdate,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminProviderOfferRead:
    try:
        offer = await update_provider_offer(
            db,
            offer_id,
            payload,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except ProviderOfferNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provider offer not found.") from exc
    except ProviderOfferTermsInvalid as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except (ProductOrProviderNotFound, ProviderOfferInvalid) as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Publish only when the product and provider are active and the terms are verified.",
        ) from exc
    rows = await list_admin_provider_offers(db)
    row = next(item for item in rows if item[0].id == offer.id)
    return _to_admin_provider_offer_read(offer, row[1].label, row[2].name)


@router.post("/provider-logos/upload-url", response_model=ProviderLogoUploadResponse)
async def get_provider_logo_upload_url(
    payload: ProviderLogoUploadRequest,
    current_user: CurrentUser = Depends(require_platform_admin),  # noqa: ARG001
) -> ProviderLogoUploadResponse:
    upload_url, fields, object_key = presign_provider_logo(payload.filename, payload.content_type)
    return ProviderLogoUploadResponse(
        object_key=object_key,
        upload_url=upload_url,
        fields=fields,
        max_bytes=PROVIDER_LOGO_MAX_BYTES,
    )


@router.post("/banks/{bank_id}/logo", response_model=AdminBankRead)
async def set_provider_logo(
    bank_id: UUID,
    payload: ProviderLogoConfirmRequest,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminBankRead:
    try:
        bank = await confirm_provider_logo(
            db,
            bank_id,
            object_key=payload.object_key,
            content_type=payload.content_type,
            source_reference=payload.source_reference,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except ProductOrProviderNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Provider not found.") from exc
    except ProviderLogoInvalid as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "The logo upload is missing, unsafe, too large, or not the declared image type.",
        ) from exc
    except ProviderLogoStorageUnavailable as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Logo verification is temporarily unavailable. Please retry.",
        ) from exc
    counts = await bank_application_counts(db)
    offer_counts = await bank_offer_counts(db)
    return _to_admin_bank_read(bank, counts.get(bank.id, 0), offer_counts.get(bank.id, 0))


async def _availability_matrix(db: AsyncSession) -> BankAvailabilityMatrixResponse:
    loan_types = [product for product in await list_loan_types(db) if product.category == "loan"]
    banks = await list_banks(db)
    lt_counts = await loan_type_application_counts(db)
    enquiry_counts = await loan_type_enquiry_counts(db)
    bank_counts = await bank_application_counts(db)
    bank_offer_count = await bank_offer_counts(db)
    entries = await list_availability_entries(db)
    return BankAvailabilityMatrixResponse(
        banks=[
            _to_admin_bank_read(b, bank_counts.get(b.id, 0), bank_offer_count.get(b.id, 0))
            for b in banks
        ],
        loan_types=[
            _to_admin_loan_type_read(lt, lt_counts.get(lt.id, 0), enquiry_counts.get(lt.id, 0))
            for lt in loan_types
        ],
        entries=[
            BankAvailabilityEntry(
                bank_id=e.bank_id, loan_type_id=e.loan_type_id, available=e.available
            )
            for e in entries
        ],
    )


@router.get("/bank-availability", response_model=BankAvailabilityMatrixResponse)
async def get_bank_availability_matrix(
    current_user: CurrentUser = Depends(require_platform_admin),  # noqa: ARG001
    db: AsyncSession = Depends(get_db),
) -> BankAvailabilityMatrixResponse:
    return await _availability_matrix(db)


@router.put("/banks/{bank_id}/availability", response_model=BankAvailabilityMatrixResponse)
async def set_admin_bank_availability(
    bank_id: UUID,
    payload: BankAvailabilitySet,
    current_user: CurrentUser = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> BankAvailabilityMatrixResponse:
    try:
        await set_bank_availability(
            db,
            bank_id,
            payload.entries,
            actor_uuid=current_user.id,
            actor_role=current_user.role,
        )
    except BankNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bank not found.") from exc
    except LoanTypeNotFound as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "One or more loan types in the request were not found."
        ) from exc
    return await _availability_matrix(db)
