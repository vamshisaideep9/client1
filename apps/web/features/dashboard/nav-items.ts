import type { LucideIcon } from "lucide-react";

import type {
  BusinessLine,
  StaffBusinessLine,
  StaffFeature,
  UserRole,
} from "@/lib/auth";

import { assignedLines, type SubAdminAccess } from "@/lib/sub-admin-access";

import { DASHBOARD_ICONS } from "./dashboard-icons";

const ALL_ROLES: readonly UserRole[] = [
  "admin",
  "sub_admin",
  "agent",
  "telecaller",
  "employee",
  "client",
];

const CAPABILITIES = {
  shared: { roles: ALL_ROLES },
  paymentRuns: { roles: ["admin", "sub_admin"] },
  client: { roles: ["client"] },
  clientLoans: { roles: ["client"], lines: ["loans"] },
  clientRealEstate: { roles: ["client"], lines: ["real_estate"] },
  transactions: { roles: ["client", "agent"] },
  agent: { roles: ["agent"] },
  agentRealEstate: { roles: ["agent"], lines: ["real_estate"] },
  telecaller: { roles: ["telecaller"] },
  calculators: { roles: ["client", "telecaller"] },
  employee: { roles: ["employee"] },
  employeeRealEstate: { roles: ["employee"], lines: ["real_estate"] },
  subAdmin: { roles: ["sub_admin"] },
  relationships: { roles: ["sub_admin"] },
  admin: { roles: ["admin"] },
  staffInsights: { roles: ["telecaller", "employee", "agent", "sub_admin"] },
  staffAttendance: { roles: ["telecaller", "employee", "sub_admin"] },
  attendanceManagement: { roles: ["sub_admin", "admin"] },
  // CS-027: the people contests can target (managers follow theirs in My team).
  contestParticipant: { roles: ["agent", "telecaller", "employee"] },
  payouts: { roles: ["admin", "sub_admin"], staffFeature: "payout_requests" },
  subAdminPayouts: { roles: ["sub_admin"], staffFeature: "payout_requests" },
  // Shown only once /api/v1/manager/teams says the Sub Admin runs a team.
  teamManager: { roles: ["sub_admin"], teamManager: true },
  cms: { roles: ["sub_admin", "admin"] },
  // Round 5: the Main Admin, Additional Admins, Team Managers and Relationship
  // Managers author team banners (scopedPathAllowed narrows Sub Admins).
  teamBanners: { roles: ["admin", "sub_admin"] },
  websiteContent: { roles: ["sub_admin", "admin"] },
  referralRules: { roles: ["sub_admin", "admin"] },
  commissionRates: { roles: ["sub_admin", "admin"] },
} as const satisfies Record<
  string,
  {
    roles: readonly UserRole[];
    lines?: readonly BusinessLine[];
    staffFeature?: StaffFeature;
    teamManager?: true;
  }
>;

export type DashboardCapability = keyof typeof CAPABILITIES;
export type NavSectionKey =
  | "workspace"
  | "operations"
  | "people"
  | "my-info"
  | "finance"
  | "content"
  | "insights";

export type DashboardAccessContext = {
  role: UserRole;
  businessLine: StaffBusinessLine | null;
  activeLine?: BusinessLine;
  profileLines?: readonly BusinessLine[];
  staffFeatures?: readonly StaffFeature[];
  /** Navigation hint only: the Sub Admin manages at least one live team. */
  managesTeam?: boolean;
  adminGrants?: readonly {action:string;scope:string}[] | null;
  subAdminAccess?: SubAdminAccess | null;
  subAdminAccessLoading?: boolean;
  websiteDraftAccess?: boolean;
};

export type NavItem = {
  key: string;
  label: string;
  href: string;
  icon: LucideIcon;
  capability: DashboardCapability;
  section: NavSectionKey;
};

export type NavSection = {
  key: NavSectionKey;
  label: string | null;
  items: NavItem[];
};

const SECTION_META: readonly {
  key: NavSectionKey;
  label: string | null;
}[] = [
  { key: "workspace", label: null },
  { key: "operations", label: "Operations" },
  { key: "people", label: "People & access" },
  { key: "my-info", label: "My Info" },
  { key: "finance", label: "Finance" },
  { key: "content", label: "Content" },
  { key: "insights", label: "Insights" },
];

// One navigation catalogue for all six dashboards. Capability definitions own
// role and line eligibility; the sidebar only renders the result. API
// dependencies and PostgreSQL RLS remain the authorization boundary.
export const NAV_ITEMS: readonly NavItem[] = [
  { key: "payment-runs", label: "Payments", href: "/dashboard/payment-runs", icon: DASHBOARD_ICONS.payouts, capability: "paymentRuns", section: "finance" },
  { key: "my-profile", label: "My Profile", href: "/dashboard/my-profile", icon: DASHBOARD_ICONS.profile, capability: "staffAttendance", section: "my-info" },
  {
    key: "staff-attendance",
    label: "Attendance",
    href: "/dashboard/attendance",
    icon: DASHBOARD_ICONS.attendance,
    capability: "staffAttendance",
    section: "my-info",
  },
  { key: "my-pay", label: "Payroll", href: "/dashboard/my-pay", icon: DASHBOARD_ICONS.payouts, capability: "shared", section: "my-info" },
  {
    key: "website-content",
    label: "Website Content",
    href: "/dashboard/website-content",
    icon: DASHBOARD_ICONS.websiteContent,
    capability: "websiteContent",
    section: "content",
  },
  {
    key: "home",
    label: "Home",
    href: "/dashboard",
    icon: DASHBOARD_ICONS.home,
    capability: "shared",
    section: "workspace",
  },

  // Client workspace. The active line filters the line-specific entries.
  {
    key: "explore",
    label: "Explore",
    href: "/dashboard/explore",
    icon: DASHBOARD_ICONS.explore,
    capability: "client",
    section: "workspace",
  },
  {
    key: "documents",
    label: "Loan media",
    href: "/dashboard/documents",
    icon: DASHBOARD_ICONS.loanMedia,
    capability: "clientLoans",
    section: "workspace",
  },
  {
    key: "loan-offers",
    label: "Compare Loan Offers",
    href: "/dashboard/loan-offers",
    icon: DASHBOARD_ICONS.compare,
    capability: "clientLoans",
    section: "workspace",
  },
  {
    key: "loan-officer",
    label: "My Loan Officer",
    href: "/dashboard/loan-officer",
    icon: DASHBOARD_ICONS.loanOfficer,
    capability: "clientLoans",
    section: "workspace",
  },
  {
    key: "bookmarks",
    label: "Bookmarks",
    href: "/dashboard/bookmarks",
    icon: DASHBOARD_ICONS.bookmarks,
    capability: "clientRealEstate",
    section: "workspace",
  },
  {
    key: "enquiries",
    label: "My Enquiries",
    href: "/dashboard/enquiries",
    icon: DASHBOARD_ICONS.enquiries,
    capability: "clientRealEstate",
    section: "workspace",
  },
  {
    key: "site-visits",
    label: "Site Visits",
    href: "/dashboard/site-visits",
    icon: DASHBOARD_ICONS.siteVisits,
    capability: "clientRealEstate",
    section: "workspace",
  },
  {
    key: "compare",
    label: "Compare",
    href: "/dashboard/compare",
    icon: DASHBOARD_ICONS.compare,
    capability: "clientRealEstate",
    section: "workspace",
  },
  {
    key: "client-agent",
    label: "My Agent",
    href: "/dashboard/agent",
    icon: DASHBOARD_ICONS.agent,
    capability: "clientRealEstate",
    section: "workspace",
  },
  {
    key: "client-transactions",
    label: "Transactions",
    href: "/dashboard/transactions",
    icon: DASHBOARD_ICONS.transactions,
    capability: "client",
    section: "workspace",
  },
  {
    key: "client-referrals",
    label: "Referrals",
    href: "/dashboard/referrals",
    icon: DASHBOARD_ICONS.referrals,
    capability: "client",
    section: "workspace",
  },
  {
    key: "client-calculators",
    label: "Calculators",
    href: "/dashboard/calculators",
    icon: DASHBOARD_ICONS.calculators,
    capability: "client",
    section: "workspace",
  },

  // Agent, Telecaller, and Employee workspaces.
  {
    key: "telecaller-leads",
    label: "Leads",
    href: "/dashboard/leads",
    icon: DASHBOARD_ICONS.leads,
    capability: "telecaller",
    section: "operations",
  },
  {
    key: "telecaller-calculators",
    label: "Calculators",
    href: "/dashboard/calculators",
    icon: DASHBOARD_ICONS.calculators,
    capability: "telecaller",
    section: "operations",
  },
  {
    key: "employee-tasks",
    label: "Tasks",
    href: "/dashboard/tasks",
    icon: DASHBOARD_ICONS.tasks,
    capability: "employee",
    section: "operations",
  },
  {
    key: "employee-vehicle-arrangements",
    label: "Vehicle arrangements",
    href: "/dashboard/vehicle-arrangements",
    icon: DASHBOARD_ICONS.vehicleArrangements,
    capability: "employeeRealEstate",
    section: "operations",
  },
  {
    key: "agent-leads",
    label: "Leads",
    href: "/dashboard/leads",
    icon: DASHBOARD_ICONS.leads,
    capability: "agent",
    section: "operations",
  },
  {
    key: "agent-listings",
    label: "Listings",
    href: "/dashboard/my-submissions",
    icon: DASHBOARD_ICONS.propertyListings,
    capability: "agentRealEstate",
    section: "operations",
  },
  {
    key: "agent-earnings",
    label: "Earnings",
    href: "/dashboard/earnings",
    icon: DASHBOARD_ICONS.earnings,
    capability: "agent",
    section: "finance",
  },
  {
    key: "agent-transactions",
    label: "Transactions",
    href: "/dashboard/transactions",
    icon: DASHBOARD_ICONS.transactions,
    capability: "agent",
    section: "finance",
  },

  // Sub Admin surfaces.
  {
    key: "sub-admin-listings",
    label: "Property listings",
    href: "/dashboard/my-submissions",
    icon: DASHBOARD_ICONS.propertyListings,
    capability: "subAdmin",
    section: "operations",
  },
  {
    key: "sub-admin-listing-submit",
    label: "Submit a listing",
    href: "/dashboard/property-submit",
    icon: DASHBOARD_ICONS.propertySubmit,
    capability: "subAdmin",
    section: "operations",
  },
  {
    key: "sub-admin-team",
    label: "My team",
    href: "/dashboard/team",
    icon: DASHBOARD_ICONS.team,
    capability: "teamManager",
    section: "people",
  },
  // The team's Loans products and one dashboard per product, scoped by the API.
  {
    key: "sub-admin-products",
    label: "Products",
    href: "/dashboard/products",
    icon: DASHBOARD_ICONS.products,
    capability: "teamManager",
    section: "people",
  },
  {
    key: "relationship-agents",
    label: "Relationships",
    href: "/dashboard/relationships",
    icon: DASHBOARD_ICONS.team,
    capability: "relationships",
    section: "people",
  },
  // CS-027: Sub Admins author contests; a platform Admin approves them.
  {
    key: "sub-admin-contests",
    label: "Contests",
    href: "/dashboard/contests",
    icon: DASHBOARD_ICONS.contests,
    capability: "subAdmin",
    section: "people",
  },
  {
    key: "sub-admin-finance",
    label: "Finance overview",
    href: "/dashboard/finance",
    icon: DASHBOARD_ICONS.payouts,
    capability: "subAdmin",
    section: "finance",
  },
  {
    key: "sub-admin-payouts",
    label: "Payout requests",
    href: "/dashboard/payouts",
    icon: DASHBOARD_ICONS.payouts,
    capability: "subAdminPayouts",
    section: "finance",
  },
  {
    key: "sub-admin-referral-rules",
    label: "Referral rules",
    href: "/dashboard/referral-rules",
    icon: DASHBOARD_ICONS.referrals,
    capability: "subAdmin",
    section: "finance",
  },

  // Campaign production and maker/checker review are intentionally separate.
  {
    key: "campaign-banners",
    label: "Banners",
    href: "/dashboard/banners",
    icon: DASHBOARD_ICONS.banners,
    capability: "subAdmin",
    section: "content",
  },
  {
    key: "campaign-offers",
    label: "Dashboard offers",
    href: "/dashboard/offers",
    icon: DASHBOARD_ICONS.offers,
    capability: "subAdmin",
    section: "content",
  },
  {
    key: "campaign-media",
    label: "Media library",
    href: "/dashboard/media-library",
    icon: DASHBOARD_ICONS.websiteContent,
    capability: "subAdmin",
    section: "content",
  },
  // CS-027: contests open to the Agent, Telecaller or Employee.
  {
    key: "my-contests",
    label: "Contests",
    href: "/dashboard/contests",
    icon: DASHBOARD_ICONS.contests,
    capability: "contestParticipant",
    section: "insights",
  },
  {
    key: "my-analytics",
    label: "My analytics",
    href: "/dashboard/insights",
    icon: DASHBOARD_ICONS.analytics,
    capability: "staffInsights",
    section: "insights",
  },
  {
    key: "attendance-management",
    label: "Attendance",
    href: "/dashboard/attendance-management",
    icon: DASHBOARD_ICONS.attendance,
    capability: "attendanceManagement",
    section: "people",
  },
  {
    key: "campaign-approvals",
    label: "Campaign approvals",
    href: "/dashboard/campaign-approvals",
    icon: DASHBOARD_ICONS.documentVerification,
    capability: "admin",
    section: "content",
  },
  {
    key: "team-banners",
    label: "Team banners",
    href: "/dashboard/team-banners",
    icon: DASHBOARD_ICONS.banners,
    capability: "teamBanners",
    section: "content",
  },
  // Admin operations.
  {
    key: "commission-rates",
    label: "Agent Commission",
    href: "/dashboard/commission-rates",
    icon: DASHBOARD_ICONS.commissions,
    capability: "commissionRates",
    section: "finance",
  },
  {
    key: "admin-leads",
    label: "Lead assignments",
    href: "/dashboard/admin-leads",
    icon: DASHBOARD_ICONS.leads,
    capability: "admin",
    section: "operations",
  },
  {
    key: "admin-tasks",
    label: "Task assignments",
    href: "/dashboard/admin-tasks",
    icon: DASHBOARD_ICONS.tasks,
    capability: "admin",
    section: "operations",
  },
  {
    key: "admin-loans",
    label: "Loan applications",
    href: "/dashboard/loan-applications",
    icon: DASHBOARD_ICONS.loanApplications,
    capability: "admin",
    section: "operations",
  },
  {
    key: "admin-loan-config",
    label: "Financial products",
    href: "/dashboard/loan-config",
    icon: DASHBOARD_ICONS.loanConfiguration,
    capability: "admin",
    section: "operations",
  },
  {
    key: "admin-deals",
    label: "Property deals",
    href: "/dashboard/property-deals",
    icon: DASHBOARD_ICONS.propertyDeals,
    capability: "admin",
    section: "operations",
  },
  {
    key: "admin-vehicle-arrangements",
    label: "Vehicle arrangements",
    href: "/dashboard/vehicle-arrangements",
    icon: DASHBOARD_ICONS.vehicleArrangements,
    capability: "admin",
    section: "operations",
  },
  {
    key: "admin-property-listings",
    label: "Property listings",
    href: "/dashboard/my-submissions",
    icon: DASHBOARD_ICONS.propertyListings,
    capability: "admin",
    section: "operations",
  },
  {
    key: "admin-property-review",
    label: "Listing approvals",
    href: "/dashboard/property-review",
    icon: DASHBOARD_ICONS.listingApprovals,
    capability: "admin",
    section: "operations",
  },
  {
    key: "admin-document-verification",
    label: "Document verification",
    href: "/dashboard/document-verification",
    icon: DASHBOARD_ICONS.documentVerification,
    capability: "admin",
    section: "operations",
  },

  // Admin people, security, finance, content, and reporting.
  {
    key: "admin-users",
    label: "Users & staff",
    href: "/dashboard/users",
    icon: DASHBOARD_ICONS.usersAndStaff,
    capability: "admin",
    section: "people",
  },
  {
    key: "admin-teams",
    label: "Teams",
    href: "/dashboard/teams",
    icon: DASHBOARD_ICONS.team,
    capability: "admin",
    section: "people",
  },
  // Which specialists cover each product; each product opens its dashboard.
  {
    key: "admin-products",
    label: "Products & staffing",
    href: "/dashboard/products",
    icon: DASHBOARD_ICONS.products,
    capability: "admin",
    section: "people",
  },
  // CS-027: approve Sub Admin contests, confirm winners, pay prizes.
  {
    key: "admin-contests",
    label: "Contest approvals",
    href: "/dashboard/contest-approvals",
    icon: DASHBOARD_ICONS.contests,
    capability: "admin",
    section: "people",
  },
  {
    key: "admin-agents",
    label: "Agent applications",
    href: "/dashboard/agents",
    icon: DASHBOARD_ICONS.agentApplications,
    capability: "admin",
    section: "people",
  },
  {
    key: "admin-support-tickets",
    label: "Support tickets",
    href: "/dashboard/support-tickets",
    icon: DASHBOARD_ICONS.supportTickets,
    capability: "admin",
    section: "people",
  },
  {
    key: "admin-payouts",
    label: "Payouts",
    href: "/dashboard/payouts",
    icon: DASHBOARD_ICONS.payouts,
    capability: "admin",
    section: "finance",
  },
  {
    key: "admin-commissions",
    label: "Commissions",
    href: "/dashboard/commissions",
    icon: DASHBOARD_ICONS.commissions,
    capability: "admin",
    section: "finance",
  },
  {
    key: "admin-fee-cashbacks",
    label: "Fee cashbacks",
    href: "/dashboard/fee-cashbacks",
    icon: DASHBOARD_ICONS.feeCashbacks,
    capability: "admin",
    section: "finance",
  },
  {
    key: "admin-referral-payouts",
    label: "Referral payouts",
    href: "/dashboard/referral-payouts",
    icon: DASHBOARD_ICONS.referrals,
    capability: "admin",
    section: "finance",
  },
  {
    key: "admin-referral-rules",
    label: "Referral rules",
    href: "/dashboard/referral-rules",
    icon: DASHBOARD_ICONS.referrals,
    capability: "admin",
    section: "finance",
  },
  {
    key: "admin-broadcast",
    label: "Broadcast",
    href: "/dashboard/broadcast",
    icon: DASHBOARD_ICONS.broadcast,
    capability: "admin",
    section: "content",
  },
  {
    key: "admin-analytics",
    label: "Analytics",
    href: "/dashboard/analytics",
    icon: DASHBOARD_ICONS.analytics,
    capability: "admin",
    section: "insights",
  },
];

export type DashboardRouteRule = {
  path: string;
  exact?: boolean;
  capabilities: readonly DashboardCapability[];
};

// Specific child routes must precede their parent prefix.
export const DASHBOARD_ROUTE_RULES: readonly DashboardRouteRule[] = [
  { path: "/dashboard", exact: true, capabilities: ["shared"] },
  { path: "/dashboard/leads/new", exact: true, capabilities: ["agent"] },
  { path: "/dashboard/leads/bulk", exact: true, capabilities: ["agent"] },
  { path: "/dashboard/commission-rates", exact: true, capabilities: ["commissionRates"] },
  { path: "/dashboard/operations", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/admin-leads", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/admin-tasks", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/agent", exact: true, capabilities: ["clientRealEstate"] },
  { path: "/dashboard/agents", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/analytics", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/apply", exact: true, capabilities: ["clientLoans"] },
  { path: "/dashboard/audit-log", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/banners", exact: true, capabilities: ["cms"] },
  { path: "/dashboard/banner-media", exact: true, capabilities: ["cms"] },
  // /dashboard/campaigns is now a redirect that resolves pre-split notification
  // links; both roles must be able to reach it to be forwarded on.
  { path: "/dashboard/campaigns", exact: true, capabilities: ["cms"] },
  { path: "/dashboard/website-content", exact: true, capabilities: ["websiteContent"] },
  { path: "/dashboard/campaign-approvals", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/team-banners", exact: true, capabilities: ["teamBanners"] },
  { path: "/dashboard/media-library", exact: true, capabilities: ["subAdmin"] },
  { path: "/dashboard/bookmarks", exact: true, capabilities: ["clientRealEstate"] },
  { path: "/dashboard/broadcast", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/calculators", capabilities: ["calculators"] },
  { path: "/dashboard/commissions", exact: true, capabilities: ["admin"] },
  // CS-027: one page, a view per role (Sub Admin authoring; the Admin is sent
  // on to Contest approvals).
  {
    path: "/dashboard/contests",
    exact: true,
    capabilities: ["subAdmin", "admin", "contestParticipant"],
  },
  { path: "/dashboard/contest-approvals", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/compare", exact: true, capabilities: ["clientRealEstate"] },
  { path: "/dashboard/documents", exact: true, capabilities: ["clientLoans"] },
  {
    path: "/dashboard/document-verification",
    exact: true,
    capabilities: ["admin"],
  },
  { path: "/dashboard/earnings", exact: true, capabilities: ["agent"] },
  { path: "/dashboard/enquiries", exact: true, capabilities: ["clientRealEstate"] },
  { path: "/dashboard/properties", capabilities: ["client"] },
  { path: "/dashboard/explore", capabilities: ["client"] },
  { path: "/dashboard/fee-cashbacks", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/insights", exact: true, capabilities: ["staffInsights"] },
  { path: "/dashboard/attendance", exact: true, capabilities: ["staffAttendance"] },
  { path: "/dashboard/attendance-management", exact: true, capabilities: ["attendanceManagement"] },
  { path: "/dashboard/payment-runs", exact: true, capabilities: ["paymentRuns"] },
  { path: "/dashboard/my-profile", exact: true, capabilities: ["staffAttendance"] },
  { path: "/dashboard/my-pay", exact: true, capabilities: ["shared"] },
  { path: "/dashboard/finance", exact: true, capabilities: ["subAdmin"] },
  { path: "/dashboard/relationships", exact: true, capabilities: ["relationships"] },
  { path: "/dashboard/leads", capabilities: ["agent", "telecaller"] },
  { path: "/dashboard/loan-applications", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/loan-config", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/loan-offers", exact: true, capabilities: ["clientLoans"] },
  { path: "/dashboard/loan-officer", exact: true, capabilities: ["clientLoans"] },
  { path: "/dashboard/loans", capabilities: ["clientLoans"] },
  {
    path: "/dashboard/my-submissions",
    capabilities: ["agentRealEstate", "subAdmin", "admin"],
  },
  { path: "/dashboard/notifications", exact: true, capabilities: ["shared"] },
  { path: "/dashboard/offers", exact: true, capabilities: ["cms"] },
  { path: "/dashboard/payouts", exact: true, capabilities: ["admin", "subAdminPayouts"] },
  // The index and every /dashboard/products/<id> dashboard: Admin or Team Manager.
  { path: "/dashboard/products", capabilities: ["admin", "teamManager"] },
  { path: "/dashboard/property-deals", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/property-review", capabilities: ["admin"] },
  {
    path: "/dashboard/property-submit",
    exact: true,
    capabilities: ["agentRealEstate", "subAdmin", "admin"],
  },
  { path: "/dashboard/referral-payouts", exact: true, capabilities: ["admin"] },
  {
    path: "/dashboard/referral-rules",
    exact: true,
    capabilities: ["referralRules"],
  },
  { path: "/dashboard/referrals", exact: true, capabilities: ["client"] },
  { path: "/dashboard/settings", exact: true, capabilities: ["shared"] },
  { path: "/dashboard/site-visits", exact: true, capabilities: ["clientRealEstate"] },
  { path: "/dashboard/support", exact: true, capabilities: ["shared"] },
  { path: "/dashboard/get-started", exact: true, capabilities: ["shared"] },
  { path: "/dashboard/help-center", exact: true, capabilities: ["shared"] },
  { path: "/dashboard/terms", exact: true, capabilities: ["shared"] },
  { path: "/dashboard/privacy", exact: true, capabilities: ["shared"] },
  { path: "/dashboard/cookies", exact: true, capabilities: ["shared"] },
  { path: "/dashboard/support-tickets", exact: true, capabilities: ["admin"] },
  { path: "/dashboard/tasks", capabilities: ["employee"] },
  { path: "/dashboard/teams", exact: true, capabilities: ["admin"] },
  // One staff member's read-only overview, opened from Users & staff and Teams.
  { path: "/dashboard/staff", capabilities: ["admin"] },
  // Every Sub Admin may open it; without a team the page explains why it is empty.
  { path: "/dashboard/team", capabilities: ["subAdmin"] },
  { path: "/dashboard/transactions", exact: true, capabilities: ["transactions"] },
  { path: "/dashboard/users", exact: true, capabilities: ["admin"] },
  {
    path: "/dashboard/vehicle-arrangements",
    exact: true,
    capabilities: ["employeeRealEstate", "admin"],
  },
];

function hasCapability(
  capability: DashboardCapability,
  context: DashboardAccessContext,
  useProfileLines: boolean,
): boolean {
  const access = CAPABILITIES[capability];
  if (!(access.roles as readonly UserRole[]).includes(context.role)) return false;
  if (
    context.role === "sub_admin" &&
    "staffFeature" in access &&
    !context.staffFeatures?.includes(access.staffFeature)
  ) {
    return false;
  }
  if ("teamManager" in access && !context.managesTeam) return false;
  if (!("lines" in access)) return true;

  const allowedLines = access.lines as readonly BusinessLine[];
  if (context.role !== "client") {
    const line = context.businessLine === "both" ? context.activeLine : context.businessLine;
    return line != null && allowedLines.includes(line);
  }

  if (!useProfileLines) {
    return context.activeLine != null && allowedLines.includes(context.activeLine);
  }

  // /auth/me failures must not become an accidental browser authorization
  // boundary. When the profile list is unavailable, let the API/RLS decide.
  if (context.profileLines === undefined) return true;
  return context.profileLines.some((line) => allowedLines.includes(line));
}

const ADMIN_PAGE_POWERS: Record<string, string[]> = {
  notifications: ["notifications.inbox"],
  "referral-rules": ["referral_bonus."],
  "website-content": ["website_content."],
  analytics: ["reports.", "attendance.get_month_report"],
  operations: ["admin_operations."],
  payouts: ["payments."],
  finance: ["payment_runs.", "payments."],
  "payment-runs": ["payment_runs."],
  "admin-leads": ["admin.list_leads", "admin.list_assigned", "admin.get_lead_details"],
  "admin-tasks": ["admin.list_tasks"],
  "loan-applications": ["admin.list_loan_applications"],
  "property-deals": ["admin.list_property_deals"],
  "audit-log": ["admin.list_audit_entries"],
  offers: ["offers."],
  banners: ["banners."],
  "campaign-approvals": ["offers.", "banners.", "content."],
  "attendance-management": ["attendance."],
  properties: ["properties."],
  "my-submissions": ["property_submissions."],
  "property-review": ["property_submissions."],
  "commission-rates": ["commission_rates."],
  commissions: ["commissions."],
  "fee-cashbacks": ["fee_cashbacks."],
  "referral-payouts": ["referrals."],
  "document-verification": ["document_verification."],
  teams: ["admin_teams."],
  staff: ["admin.staff_overview"],
  products: ["product_dashboard.", "admin.get_product_staffing"],
  "contest-approvals": ["contests."],
  contests: ["contests."],
  "vehicle-arrangements": ["admin_vehicle_arrangements."],
  agents: ["admin.list_agent_applications", "admin.list_agent_invite_candidates"],
  "support-tickets": ["admin.list_support_tickets", "contact_change.", "mobile_change."],
  broadcast: ["notifications.preview_broadcast", "notifications.send_broadcast", "notifications.list_notifications_for_admin"],
  "loan-config": ["admin.list_admin_loan_types", "admin.list_admin_banks"],
  transactions: ["transactions."],
};

// Team banners are a hierarchy power (apps/api/app/services/admin_powers.py
// HIERARCHY_ENDPOINTS): every Additional Admin authors for, and reviews, the
// Sub Admins they supervise without a separate grant. Their review lives on
// Campaign approvals, whose banner and offer tabs still need a campaign grant.
const ADMIN_HIERARCHY_PAGES = ["team-banners", "campaign-approvals"];

/** Navigation hint: may this Admin see the banner and offer review tabs? */
export function canReviewCampaigns(adminGrants: DashboardAccessContext["adminGrants"]): boolean {
  if (adminGrants == null) return true;
  const powers = ADMIN_PAGE_POWERS["campaign-approvals"];
  return adminGrants.some(({ action }) => powers.some((power) => action.startsWith(power)));
}

/** Navigation hint: a Sub Admin with a live Team Manager or Relationship Manager grant. */
function authorsTeamBanners(access: SubAdminAccess | null | undefined): boolean {
  return access?.status === "active" && access.grants.some(
    (grant) => grant.assignment === "team_manager" || grant.assignment === "relationship_manager",
  );
}

function scopedPathAllowed(pathname: string, context: DashboardAccessContext): boolean | undefined {
  if (context.role === "admin" && context.adminGrants != null) {
    const page = pathname.split("/")[2] ?? "";
    const shared = ["", "settings", "users", "my-pay", "my-profile", "terms", "cookies", "privacy", "help-center", "get-started", "support"];
    if (shared.includes(page) || ADMIN_HIERARCHY_PAGES.includes(page)) return true;
    const powers = ADMIN_PAGE_POWERS[page] ?? [];
    return context.adminGrants.some(({ action }) => powers.some(power =>
      power.endsWith(".") ? action.startsWith(power) : action === power,
    ));
  }
  if (context.role !== "sub_admin") return;
  if (pathname === "/dashboard/website-content" || pathname === "/dashboard/my-pay" || pathname === "/dashboard/my-profile") return true;
  if (pathname === "/dashboard/payment-runs") return assignedLines(context.subAdminAccess,"account_manager","view").length > 0;
  const access = context.subAdminAccess;
  // Legacy Sub Admins (no access record) hold neither manager assignment.
  if (!access && !context.subAdminAccessLoading) {
    return pathname === "/dashboard/relationships" || pathname === "/dashboard/team-banners" ? false : undefined;
  }
  if (["/dashboard", "/dashboard/settings", "/dashboard/notifications", "/dashboard/support", "/dashboard/get-started", "/dashboard/help-center", "/dashboard/terms", "/dashboard/privacy", "/dashboard/cookies"].includes(pathname)) return true;
  if (access?.status !== "active") return false;

  if (pathname === "/dashboard/attendance") return true;
  if (pathname === "/dashboard/team-banners") return authorsTeamBanners(access);
  if (pathname === "/dashboard/team" || pathname.startsWith("/dashboard/team/")) {
    return assignedLines(access, "team_manager", "view").length > 0;
  }
  // Navigation hint only: product dashboards need Team Manager view on Loans,
  // which the API (require_assignment plus check_assignment_line) enforces.
  if (pathname === "/dashboard/products" || pathname.startsWith("/dashboard/products/")) {
    return assignedLines(access, "team_manager", "view").includes("loans");
  }
  if (pathname === "/dashboard/attendance-management") {
    return assignedLines(access, "team_manager", "review").length > 0;
  }
  if (["/dashboard/campaigns", "/dashboard/banners", "/dashboard/offers", "/dashboard/media-library"].includes(pathname)) {
    return assignedLines(access, "media_sub_admin", "view").length > 0;
  }
  if (["/dashboard/finance", "/dashboard/payouts"].includes(pathname)) {
    return assignedLines(access, "account_manager", "view").length > 0;
  }
  // Round 6: a Team Manager runs self-funded contests for their own teams
  // (navigation hint; the contest routes check the live assignment).
  if (pathname === "/dashboard/contests") return assignedLines(access, "team_manager", "view").length > 0;
  if (pathname === "/dashboard/relationships") {
    return assignedLines(access, "relationship_manager", "view").length > 0;
  }
  return false;
}

export function getNavigationSections(context: DashboardAccessContext): NavSection[] {
  const visible = NAV_ITEMS.filter((item) =>
    (CAPABILITIES[item.capability].roles as readonly UserRole[]).includes(context.role) &&
    (item.capability !== "websiteContent" || context.websiteDraftAccess === true) &&
    (scopedPathAllowed(item.href, context) ?? hasCapability(item.capability, context, false)),
  );

  return SECTION_META.map((section) => ({
    ...section,
    items: visible.filter((item) => item.section === section.key),
  })).filter((section) => section.items.length > 0);
}

function matchesRoute(pathname: string, rule: DashboardRouteRule): boolean {
  if (rule.exact) return pathname === rule.path;
  return pathname === rule.path || pathname.startsWith(`${rule.path}/`);
}

export function findDashboardRouteRule(pathname: string): DashboardRouteRule | undefined {
  return DASHBOARD_ROUTE_RULES.find((rule) => matchesRoute(pathname, rule));
}

export function getDashboardPathLine(pathname: string): BusinessLine | null {
  const rule = findDashboardRouteRule(pathname);
  if (!rule) return null;

  const lines = new Set<BusinessLine>();
  for (const capability of rule.capabilities) {
    const access = CAPABILITIES[capability];
    if (!("lines" in access)) continue;
    for (const line of access.lines) lines.add(line);
  }
  return lines.size === 1 ? [...lines][0] : null;
}

export function isDashboardPathAllowed(
  pathname: string,
  context: DashboardAccessContext,
): boolean {
  if (!pathname.startsWith("/dashboard")) return true;
  const rule = findDashboardRouteRule(pathname);
  if (!rule) return false;
  const scoped = scopedPathAllowed(pathname, context);
  if (scoped !== undefined) return scoped;
  return rule.capabilities.some((capability) =>
    hasCapability(capability, context, true),
  );
}
