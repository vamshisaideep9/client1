"""The closed Admin action catalogue. Route names are qualified by their source module.

Unmapped authenticated operations fail closed for managed Admins. Existing route
dependencies still apply after a capability is selected.
"""

from fastapi import HTTPException
from sqlalchemy import select, text

from app.models.profile import ProfileStatus, StaffProfile, StaffRole
from app.schemas.admin_hierarchy import Capability, Grant

PLATFORM = ("platform",)
LINES = ("loans", "real_estate")
SCOPES = {f"staff.{name}": PLATFORM for name in ("view", "create", "invite", "suspend", "restore")}
ROUTES: dict[str, str] = {}


def register(module, names, scopes, *, action=None):
    for name in names.split():
        key = f"{module}.{name}"
        power = action or key
        ROUTES[key] = power
        SCOPES[power] = scopes


register("admin", "create_staff_user", PLATFORM, action="staff.create")
register("admin", "list_users contact_history update_user_status delete_user", PLATFORM)
register(
    "reporting",
    "get_agents_report get_leads_report get_deals_report get_loans_report list_report_telecallers",
    LINES,
    action="reports.view",
)
register(
    "reporting",
    "export_agents_report export_agents_report_xlsx export_leads_report "
    "export_leads_report_xlsx export_deals_report export_deals_report_xlsx "
    "export_loans_report export_loans_report_xlsx",
    LINES,
    action="reports.export",
)
register("reporting", "export_clients", PLATFORM)
register(
    "payments",
    "list_payouts create_payout approve_payout reject_payout issue_manual_cheque "
    "clear_manual_cheque fail_manual_cheque reverse_manual_cheque list_payout_recipients",
    LINES,
)
register(
    "payments",
    "get_recipient_cancelled_cheque get_agent_cancelled_cheque "
    "get_recipient_saved_destination get_agent_saved_destination "
    "get_payout_link_divergences",
    PLATFORM,
)
register("properties", "list_properties get_property update_property_status", ("real_estate",))
register(
    "properties",
    "property_media_schedule set_property_media_schedule",
    ("real_estate",),
    action="properties.update_property_status",
)
register("property_catalog_types", "managed_types add_type update_type", ("real_estate",))
register(
    "property_submissions",
    "get_property_media_upload_url submit_property update_submission delete_submission "
    "list_submissions get_submission correct_approved_property access_submission_media "
    "approve record_rera_review reject",
    ("real_estate",),
)
register("admin", "list_property_deals update_property_deal_progress", ("real_estate",))
register(
    "admin",
    "list_loan_applications update_loan_application_progress list_admin_loan_types "
    "create_admin_loan_type update_admin_loan_type delete_admin_loan_type "
    "list_admin_banks create_admin_bank update_admin_bank delete_admin_bank "
    "list_product_provider_offers add_product_provider_offer edit_product_provider_offer "
    "get_provider_logo_upload_url set_provider_logo get_bank_availability_matrix "
    "set_admin_bank_availability",
    ("loans",),
)
register(
    "admin_operations", "list_loan_transaction_history list_financial_service_enquiries", ("loans",)
)
register("admin_operations", "list_site_visits", ("real_estate",))
# These endpoints operate on shared directories, configuration or cross-line queues.
# Each operation is independently grantable, and its existing guard remains mandatory.
register(
    "admin",
    "home list_agent_invite_candidates create_agent_invite_link revoke_agent_invite_link "
    "list_agent_applications get_agent_application approve_agent reject_agent "
    "get_product_staffing list_support_tickets advance_support_ticket "
    "list_audit_entries",
    PLATFORM,
)
register(
    "admin",
    "list_leads list_assigned get_lead_details update_lead_details "
    "list_tasks list_task_feedback_for_admin",
    LINES,
)
register("admin", "list_employees", LINES)
# Round 6 S5: one staff member's read-only overview. Granted per department;
# the service also limits a delegate to staff wholly inside those departments.
register("admin", "staff_overview", LINES)
register("admin", "update_staff_loan_specialty", ("loans",))
register("contact_change", "list_requests approve reject", PLATFORM)
register("mobile_change", "list_requests verify_identity complete reject", PLATFORM)
register("admin_operations", "list_auth_events list_field_visibility_configs", PLATFORM)
register("admin_operations", "list_enquiries list_lead_activities list_transactions", LINES)
register("admin_teams", "get_teams", LINES)
register("admin_vehicle_arrangements", "list_vehicle_arrangements patch_vehicle_arrangement", LINES)
register(
    "attendance",
    "get_roster get_codes get_requests review_request decide_request get_policy "
    "put_policy get_holidays put_holiday stop_recurring_holiday delete_holiday "
    "get_employment_reviewers get_employment put_employment get_month_report close_month "
    "reopen_month export_month export_attendance download_certificate",
    PLATFORM,
)
register(
    "commissions",
    "list_eligible create_commission list_commissions scoped_commission_summary "
    "list_pending_payout_groups cancel_commission create_bulk_commission_payout "
    "list_covered_commissions create_commission_payout",
    LINES,
)
register("commission_rates", "list_rates set_rate approve_rate reject_rate", PLATFORM)
register(
    "contests",
    "list_contests get_contest update_contest contest_standings cancel_contest recalculate_contest "
    "finalize_contest request_prize_payout mark_prize_paid approve_contest reject_contest",
    PLATFORM,
)
register("document_verification", "list_subjects list_documents verify_document", PLATFORM)
register(
    "fee_cashbacks",
    "list_eligible create_fee_cashback list_fee_cashbacks cancel_fee_cashback "
    "create_fee_cashback_payout",
    LINES,
)
register("banners", "list_banners get_banner approve reject remove", LINES)
register("banners", "edit_pending", LINES, action="banners.approve")
register("offers", "list_offers get_offer approve reject schedule activate remove", LINES)
register(
    "content",
    "list_content_blocks get_content_block create_content_block update_content_block "
    "publish archive",
    LINES,
)
register("referrals", "list_referrals_admin create_referral_payout", LINES)
register(
    "payment_runs",
    "list_runs claim_run read_run eligibility edit_run retry payroll_requests_inbox "
    "decide_payroll_request tds_settings tds_rate tds_override gst_rate statement_people "
    "person_statement person_statement_csv managers employees designation salary "
    "beneficiaries verify list_salary_advances record_salary_advance "
    "cancel_salary_advance read_statutory_profile update_statutory_profile "
    "list_advance_requests decide_advance_request",
    LINES,
)
for transition in ("submit", "return", "approve", "handoff"):
    SCOPES["payment_runs." + transition] = LINES
register("payment_runs", "payroll_attendance_breakdown", PLATFORM)
register("product_dashboard", "get_product_dashboard", PLATFORM)
register("transactions", "list_transactions search_transactions transaction_detail", LINES)
register("notifications", "list_notifications_for_admin preview_broadcast send_broadcast", PLATFORM)

register(
    "referral_bonus",
    "list_configs get_config create_config update_config delete_config payout_activity",
    LINES,
)
register("website_content", "website_media_options", PLATFORM, action="website_content.document")
register("website_content", "documents document revisions update_document", PLATFORM)
register(
    "notifications",
    "list_notifications get_unread_count mark_read mark_all_read",
    PLATFORM,
    action="notifications.inbox",
)

# Each listed hierarchy endpoint performs its own target or Main Admin check.
HIERARCHY_ENDPOINTS = {
    "admin_hierarchy.hierarchy",
    "admin_hierarchy.grant_admin_powers",
    "admin_hierarchy.transfer_sub_admin",
    "admin_hierarchy.set_sub_admin_status",
    "admin_hierarchy.invite_sub_admin",
    "admin_hierarchy.enforce_permissions",
    "admin_hierarchy.return_direct_reports",
    # Team banners (round 5): an Additional Admin authors for, and reviews the
    # banners of, only the Sub Admins they supervise; the service re-reads that
    # supervision (and the Main Admin flag) on every call.
    "team_banners.team_banner_options",
    "team_banners.team_banner_upload_url",
    "team_banners.confirm_team_banner_media",
    "team_banners.my_team_banners",
    "team_banners.create_team_banner",
    "team_banners.update_team_banner",
    "team_banners.withdraw_team_banner",
    "team_banners.team_banner_review_queue",
    "team_banners.approve_team_banner",
    "team_banners.reject_team_banner",
}

# Personal account and shared reference endpoints.
PERSONAL = {
    "payment_runs.documents",
    "payment_runs.my_salary_advances",
    "payment_runs.my_destination",
    "payment_runs.save_destination",
    "payment_runs.my_statutory_profile",
    "website_content.access",
    "auth.me",
    "auth.update_me",
    "auth.logout",
    "auth.change_password",
    "auth.email_add",
    "auth.email_verify_initiate",
    "auth.email_verify_confirm",
    "auth.email_add_verify",
    "auth.email_add_resend",
    "auth.delete_me",
    "push.subscribe",
    "push.unsubscribe",
    "support_tickets.list_tickets",
    "support_tickets.create_ticket",
    "pincodes.get_pincode",
    "pincodes.nearest_pincode",
    "pincodes.list_districts",
    "contact_change.active",
    "contact_change.start",
    "contact_change.resend",
    "contact_change.verify_current",
    "contact_change.new_value",
    "contact_change.verify_new",
    "contact_change.cancel",
    "mobile_change.initiate_authenticated",
    "contact_change.request_change",
    "contact_change.request_resend",
    "contact_change.request_verify",
    "personalization.get_preferences",
    "personalization.update_preferences",
    "payment_runs.my_statement",
    "payment_runs.my_statement_csv",
    "payment_runs.read_my_profile",
    "payment_runs.save_my_profile",
    "payment_runs.read_my_hierarchy",
    "payment_runs.advance_request_eligibility",
    "payment_runs.my_advance_requests",
    "payment_runs.request_salary_advance",
    "payment_runs.cancel_advance_request",
    # The caller's own team banner feed (display fields for their audience only).
    "team_banners.team_banner_feed",
}

LOCK = 81435219


def catalogue():
    return [
        Capability(
            action=key, label=key.replace(".", " / ").replace("_", " ").title(), scopes=list(scopes)
        )
        for key, scopes in sorted(SCOPES.items())
    ]


async def effective(db, user_id, staff_id):
    profile = await db.scalar(
        select(StaffProfile).where(
            StaffProfile.id == staff_id,
            StaffProfile.role == StaffRole.ADMIN,
            StaffProfile.scope == "platform",
            StaffProfile.auth_user_uuid == user_id,
            StaffProfile.status == ProfileStatus.ACTIVE,
        )
    )
    if not profile:
        raise HTTPException(403, "Active platform Admin required.")
    if profile.is_primary_admin:
        return None
    await db.execute(text("select pg_advisory_xact_lock_shared(:key)"), {"key": LOCK})
    row = (
        (
            await db.execute(
                text("""select a.grants, a.legacy, r.enforced
        from admin_authorities a cross join admin_hierarchy_rollout r where a.staff_id=:id"""),
                {"id": staff_id},
            )
        )
        .mappings()
        .one_or_none()
    )
    if not row:
        raise HTTPException(403, "Admin authority unavailable.")
    if row.legacy and not row.enforced:
        return None
    return frozenset(Grant.model_validate(g) for g in row.grants)


def authorize_route(request, grants):
    endpoint = request.scope.get("endpoint")
    key = f"{endpoint.__module__.rsplit('.', 1)[-1]}.{endpoint.__name__}" if endpoint else ""
    if key in HIERARCHY_ENDPOINTS or key in PERSONAL:
        return
    action = ROUTES.get(key)
    if key == "payment_runs.act":
        action = "payment_runs." + str(request.path_params.get("action", ""))
    if not action or not any(g.action == action for g in grants):
        raise HTTPException(403, "Main Admin has not granted this action.")
    return action


def allowed_lines(user, action):
    if user.admin_grants is None:
        return None
    scopes = {g.scope for g in user.admin_grants if g.action == action}
    return None if "platform" in scopes else scopes


def limit_line(user, action, requested):
    lines = allowed_lines(user, action)
    if lines is None:
        return requested
    if not lines or (requested is not None and requested not in lines):
        raise HTTPException(403, "Outside the permitted departments.")
    return next(iter(lines)) if len(lines) == 1 else requested
