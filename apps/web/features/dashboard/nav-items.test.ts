import { readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

import { describe, expect, it } from "vitest";

import type {
  BusinessLine,
  StaffBusinessLine,
  StaffFeature,
  UserRole,
} from "@/lib/auth";

import {
  NAV_ITEMS,
  canReviewCampaigns,
  findDashboardRouteRule,
  getDashboardPathLine,
  getNavigationSections,
  isDashboardPathAllowed,
  type DashboardAccessContext,
} from "./nav-items";
import { DASHBOARD_ICONS } from "./dashboard-icons";

function context(
  role: UserRole,
  businessLine: StaffBusinessLine | null = null,
  activeLine: BusinessLine = "loans",
  profileLines?: readonly BusinessLine[],
  staffFeatures?: readonly StaffFeature[],
): DashboardAccessContext {
  return { role, businessLine, activeLine, profileLines, staffFeatures };
}

function navKeys(access: DashboardAccessContext): string[] {
  return getNavigationSections(access).flatMap((section) =>
    section.items.map((item) => item.key),
  );
}

function dashboardPageRoutes(
  directory: string,
  segments: readonly string[] = [],
): string[] {
  const entries = readdirSync(directory, { withFileTypes: true });
  const routes: string[] = [];

  if (entries.some((entry) => entry.isFile() && entry.name === "page.tsx")) {
    const routeSegments = segments.map((segment) =>
      segment.startsWith("[") ? "example-id" : segment,
    );
    routes.push(`/dashboard${routeSegments.length > 0 ? `/${routeSegments.join("/")}` : ""}`);
  }

  for (const entry of entries) {
    if (!entry.isDirectory()) continue;
    routes.push(
      ...dashboardPageRoutes(path.join(directory, entry.name), [...segments, entry.name]),
    );
  }

  return routes;
}

describe("role-aware dashboard navigation", () => {
  it("groups personal pages in My Info according to role", () => {
    for (const role of ["employee", "telecaller", "sub_admin", "client", "agent", "admin"] as const) {
      const access = context(role, "loans");
      const section = getNavigationSections(access).find((group) => group.key === "my-info");
      const staff = ["employee", "telecaller", "sub_admin"].includes(role);
      expect(section?.label).toBe("My Info");
      expect(section?.items.map((item) => item.label).sort()).toEqual(
        staff ? ["Attendance", "My Profile", "Payroll"] : ["Payroll"]
      );
      expect(isDashboardPathAllowed("/dashboard/my-profile", access)).toBe(staff);
    }
  });

  it("uses one canonical icon for concepts repeated across role dashboards", () => {
    const iconsFor = (href: string) =>
      NAV_ITEMS.filter((item) => item.href === href).map((item) => item.icon);

    expect(iconsFor("/dashboard/leads")).toEqual([
      DASHBOARD_ICONS.leads,
      DASHBOARD_ICONS.leads,
    ]);
    expect(iconsFor("/dashboard/my-submissions")).toEqual([
      DASHBOARD_ICONS.propertyListings,
      DASHBOARD_ICONS.propertyListings,
      DASHBOARD_ICONS.propertyListings,
    ]);
    expect(iconsFor("/dashboard/referral-rules")).toEqual([
      DASHBOARD_ICONS.referrals,
      DASHBOARD_ICONS.referrals,
    ]);
    expect(iconsFor("/dashboard/vehicle-arrangements")).toEqual([
      DASHBOARD_ICONS.vehicleArrangements,
      DASHBOARD_ICONS.vehicleArrangements,
    ]);
  });

  it("keeps Client Loans and Real Estate features separate", () => {
    expect(navKeys(context("client", null, "loans"))).toEqual([
      "home",
      "explore",
      "documents",
      "loan-offers",
      "loan-officer",
      "client-transactions",
      "client-referrals",
      "client-calculators",
      "my-pay",
    ]);

    expect(navKeys(context("client", null, "real_estate"))).toEqual([
      "home",
      "explore",
      "bookmarks",
      "enquiries",
      "site-visits",
      "compare",
      "client-agent",
      "client-transactions",
      "client-referrals",
      "client-calculators",
      "my-pay",
    ]);
  });

  it("shows only each Agent, Telecaller, and Officer work surface", () => {
    expect(navKeys(context("agent", "loans"))).toEqual([
      "home",
      "agent-leads",
      "my-pay",
      "agent-earnings",
      "agent-transactions",
      "my-contests",
      "my-analytics",
    ]);
    expect(navKeys(context("agent", "real_estate"))).toEqual([
      "home",
      "agent-leads",
      "agent-listings",
      "my-pay",
      "agent-earnings",
      "agent-transactions",
      "my-contests",
      "my-analytics",
    ]);
    expect(navKeys(context("telecaller", "loans"))).toEqual([
      "home",
      "telecaller-leads",
      "telecaller-calculators",
      "my-profile",
      "staff-attendance",
      "my-pay",
      "my-contests",
      "my-analytics",
    ]);
    expect(navKeys(context("employee", "loans"))).toEqual([
      "home",
      "employee-tasks",
      "my-profile",
      "staff-attendance",
      "my-pay",
      "my-contests",
      "my-analytics",
    ]);
    expect(navKeys(context("employee", "real_estate"))).toEqual([
      "home",
      "employee-tasks",
      "employee-vehicle-arrangements",
      "my-profile",
      "staff-attendance",
      "my-pay",
      "my-contests",
      "my-analytics",
    ]);
  });

  it("uses the selected line for dual-line Telecaller and Officer navigation", () => {
    expect(navKeys(context("telecaller", "both", "loans"))).toEqual([
      "home",
      "telecaller-leads",
      "telecaller-calculators",
      "my-profile",
      "staff-attendance",
      "my-pay",
      "my-contests",
      "my-analytics",
    ]);
    expect(navKeys(context("employee", "both", "loans"))).toEqual([
      "home",
      "employee-tasks",
      "my-profile",
      "staff-attendance",
      "my-pay",
      "my-contests",
      "my-analytics",
    ]);
    expect(navKeys(context("employee", "both", "real_estate"))).toEqual([
      "home",
      "employee-tasks",
      "employee-vehicle-arrangements",
      "my-profile",
      "staff-attendance",
      "my-pay",
      "my-contests",
      "my-analytics",
    ]);
  });

  it("makes the supported Sub Admin surfaces reachable without Client items", () => {
    expect(navKeys(context("sub_admin"))).toEqual([
      "home",
      "sub-admin-listings",
      "sub-admin-listing-submit",
      "sub-admin-contests",
      "attendance-management",
      "my-profile",
      "staff-attendance",
      "my-pay",
      "sub-admin-finance",
      "sub-admin-referral-rules",
      "commission-rates",
      "campaign-banners",
      "campaign-offers",
      "campaign-media",
      "my-analytics",
    ]);

    expect(navKeys(context("sub_admin", null, "loans", undefined, ["payout_requests"]))).toEqual([
      "home",
      "sub-admin-listings",
      "sub-admin-listing-submit",
      "sub-admin-contests",
      "attendance-management",
      "my-profile",
      "staff-attendance",
      "my-pay",
      "sub-admin-finance",
      "sub-admin-payouts",
      "sub-admin-referral-rules",
      "commission-rates",
      "campaign-banners",
      "campaign-offers",
      "campaign-media",
      "my-analytics",
    ]);
  });

  it("shows My team only to a Sub Admin who manages a team", () => {
    const manager = { ...context("sub_admin"), managesTeam: true };
    expect(navKeys(manager)).toContain("sub-admin-team");
    expect(navKeys(context("sub_admin"))).not.toContain("sub-admin-team");
    expect(navKeys({ ...context("telecaller", "loans"), managesTeam: true })).not.toContain(
      "sub-admin-team",
    );
    // The route stays open to every Sub Admin; the page explains an empty team.
    expect(isDashboardPathAllowed("/dashboard/team", context("sub_admin"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/team/t1/members/m1", context("sub_admin"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/team", context("admin"))).toBe(false);
    expect(isDashboardPathAllowed("/dashboard/teams", context("admin"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/teams", context("sub_admin"))).toBe(false);
  });

  it("shows Products to Admin and to a Sub Admin who manages a team", () => {
    const manager = { ...context("sub_admin"), managesTeam: true };
    expect(navKeys(manager)).toContain("sub-admin-products");
    expect(navKeys(context("sub_admin"))).not.toContain("sub-admin-products");
    expect(navKeys(context("admin"))).toContain("admin-products");
    for (const role of ["telecaller", "employee", "agent", "client"] as const) {
      expect(navKeys({ ...context(role, "loans"), managesTeam: true })).not.toContain("sub-admin-products");
    }
    for (const route of ["/dashboard/products", "/dashboard/products/p1"]) {
      expect(isDashboardPathAllowed(route, context("admin"))).toBe(true);
      expect(isDashboardPathAllowed(route, manager)).toBe(true);
      expect(isDashboardPathAllowed(route, context("sub_admin"))).toBe(false);
      expect(isDashboardPathAllowed(route, context("telecaller", "loans"))).toBe(false);
      expect(isDashboardPathAllowed(route, context("employee", "both"))).toBe(false);
      expect(isDashboardPathAllowed(route, context("client", "loans"))).toBe(false);
    }
    expect(getDashboardPathLine("/dashboard/products/p1")).toBeNull();
  });

  it("opens Products to a scoped Sub Admin only with Team Manager view on Loans", () => {
    const scoped = (grants: { assignment: string; business_line: string; actions: string[] }[]) =>
      ({
        ...context("sub_admin"),
        subAdminAccess: { status: "active", version: 1, grants },
      }) as DashboardAccessContext;
    const loans = scoped([{ assignment: "team_manager", business_line: "loans", actions: ["view"] }]);
    const estate = scoped([{ assignment: "team_manager", business_line: "real_estate", actions: ["view"] }]);
    const media = scoped([{ assignment: "media_sub_admin", business_line: "loans", actions: ["view"] }]);
    for (const route of ["/dashboard/products", "/dashboard/products/p1"]) {
      expect(isDashboardPathAllowed(route, loans)).toBe(true);
      expect(isDashboardPathAllowed(route, estate)).toBe(false);
      expect(isDashboardPathAllowed(route, media)).toBe(false);
    }
    expect(navKeys(loans)).toContain("sub-admin-products");
    expect(navKeys(estate)).not.toContain("sub-admin-products");
    const pending = { ...context("sub_admin"), subAdminAccess: { status: "pending", version: 1, grants: [] } } as DashboardAccessContext;
    expect(isDashboardPathAllowed("/dashboard/products", pending)).toBe(false);
  });

  it("makes every existing Admin workspace reachable in grouped navigation", () => {
    expect(navKeys(context("admin"))).toEqual([
      "home",
      "admin-leads",
      "admin-tasks",
      "admin-loans",
      "admin-loan-config",
      "admin-deals",
      "admin-vehicle-arrangements",
      "admin-property-listings",
      "admin-property-review",
      "admin-document-verification",
      "attendance-management",
      "admin-users",
      "admin-teams",
      "admin-products",
      "admin-contests",
      "admin-agents",
      "admin-support-tickets",
      "my-pay",
      "payment-runs",
      "commission-rates",
      "admin-payouts",
      "admin-commissions",
      "admin-fee-cashbacks",
      "admin-referral-payouts",
      "admin-referral-rules",
      "campaign-approvals",
      "team-banners",
      "admin-broadcast",
      "admin-analytics",
    ]);
  });
});

describe("dashboard direct-route UX access", () => {
  it("opens attendance management only to Admin and Sub Admin", () => {
    const route = "/dashboard/attendance-management";
    expect(isDashboardPathAllowed(route, context("admin"))).toBe(true);
    expect(isDashboardPathAllowed(route, context("sub_admin"))).toBe(true);
    expect(isDashboardPathAllowed(route, context("employee", "loans"))).toBe(false);
    expect(isDashboardPathAllowed(route, context("client", "loans"))).toBe(false);
  });

  it("shows Website Content in navigation for an assigned Sub Admin", () => {
    const subAdmin = context("sub_admin");
    const items = (websiteDraftAccess: boolean) =>
      getNavigationSections({ ...subAdmin, websiteDraftAccess }).flatMap(({ items }) => items);
    expect(items(false).some(({ key }) => key === "website-content")).toBe(false);
    expect(items(true).some(({ key }) => key === "website-content")).toBe(true);
  });

  it("opens personal attendance to Telecallers, Officers, and Sub Admins", () => {
    expect(isDashboardPathAllowed("/dashboard/attendance", context("employee", "loans"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/attendance", context("telecaller", "both"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/attendance", context("sub_admin"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/attendance", context("agent", "loans"))).toBe(false);
    expect(isDashboardPathAllowed("/dashboard/attendance", context("admin"))).toBe(false);
  });

  it("covers every checked-in dashboard page with an explicit route rule", () => {
    const dashboardRoot = fileURLToPath(
      new URL("../../app/(app)/dashboard", import.meta.url),
    );
    const routes = dashboardPageRoutes(dashboardRoot);

    expect(routes.length).toBeGreaterThan(50);
    expect(routes.filter((route) => findDashboardRouteRule(route) === undefined)).toEqual([]);
  });

  it("uses held Client profiles for direct line-specific routes", () => {
    expect(getDashboardPathLine("/dashboard/loan-offers")).toBe("loans");
    expect(getDashboardPathLine("/dashboard/property-submit")).toBe("real_estate");
    expect(getDashboardPathLine("/dashboard/settings")).toBeNull();

    expect(
      isDashboardPathAllowed(
        "/dashboard/apply",
        context("client", null, "real_estate", ["loans", "real_estate"]),
      ),
    ).toBe(true);
    expect(
      isDashboardPathAllowed(
        "/dashboard/apply",
        context("client", null, "real_estate", ["real_estate"]),
      ),
    ).toBe(false);
    expect(
      isDashboardPathAllowed(
        "/dashboard/bookmarks",
        context("client", null, "loans", ["loans"]),
      ),
    ).toBe(false);
    expect(
      isDashboardPathAllowed(
        "/dashboard/properties/123e4567-e89b-42d3-a456-426614174000",
        context("client", null, "loans", ["loans"]),
      ),
    ).toBe(true);
  });

  it("keeps role-only and shared nested routes distinct", () => {
    expect(isDashboardPathAllowed("/dashboard/leads/example-id", context("telecaller", "loans"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/leads/new", context("telecaller", "loans"))).toBe(false);
    expect(isDashboardPathAllowed("/dashboard/leads/new", context("agent", "loans"))).toBe(true);

    expect(isDashboardPathAllowed("/dashboard/banners", context("admin"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/banners/new", context("admin"))).toBe(false);
    expect(isDashboardPathAllowed("/dashboard/banners/new", context("sub_admin"))).toBe(false);
    expect(isDashboardPathAllowed("/dashboard/offers/new", context("sub_admin"))).toBe(false);
    expect(isDashboardPathAllowed("/dashboard/banner-media", context("admin"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/banner-media", context("sub_admin"))).toBe(true);
    // /dashboard/campaigns is a redirect that resolves notification links sent
    // before banners and offers became separate pages. Both roles have to reach
    // it to be forwarded; it renders no campaign data of its own.
    expect(isDashboardPathAllowed("/dashboard/campaigns", context("sub_admin"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/campaigns", context("admin"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/media-library", context("sub_admin"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/media-library", context("admin"))).toBe(false);
    expect(isDashboardPathAllowed("/dashboard/campaign-approvals", context("admin"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/campaign-approvals", context("sub_admin"))).toBe(false);
    expect(isDashboardPathAllowed("/dashboard/content", context("admin"))).toBe(false);
    expect(isDashboardPathAllowed("/dashboard/content", context("sub_admin"))).toBe(false);
    expect(isDashboardPathAllowed("/dashboard/audit-log", context("admin"))).toBe(true);
    expect(
      isDashboardPathAllowed("/dashboard/property-review/listing-id/correct", context("admin")),
    ).toBe(true);
    expect(
      isDashboardPathAllowed("/dashboard/property-review/listing-id/correct", context("sub_admin")),
    ).toBe(false);
  });

  it("keeps Client and cross-line features out of staff workspaces", () => {
    expect(isDashboardPathAllowed("/dashboard/referrals", context("agent", "loans"))).toBe(false);
    expect(isDashboardPathAllowed("/dashboard/explore", context("employee", "real_estate"))).toBe(false);
    expect(
      isDashboardPathAllowed(
        "/dashboard/vehicle-arrangements",
        context("employee", "loans"),
      ),
    ).toBe(false);
    expect(
      isDashboardPathAllowed(
        "/dashboard/vehicle-arrangements",
        context("employee", "real_estate"),
      ),
    ).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/vehicle-arrangements", context("admin"))).toBe(true);
  });

  it("allows only a granted Sub Admin to open payouts", () => {
    expect(isDashboardPathAllowed("/dashboard/payouts", context("sub_admin"))).toBe(false);
    expect(
      isDashboardPathAllowed(
        "/dashboard/payouts",
        context("sub_admin", null, "loans", undefined, ["payout_requests"]),
      ),
    ).toBe(true);
  });

  it("allows known shared pages and rejects unknown dashboard paths", () => {
    for (const role of [
      "admin",
      "sub_admin",
      "agent",
      "telecaller",
      "employee",
      "client",
    ] satisfies UserRole[]) {
      expect(isDashboardPathAllowed("/dashboard/notifications", context(role))).toBe(true);
      expect(isDashboardPathAllowed("/dashboard/settings", context(role))).toBe(true);
    }
    expect(isDashboardPathAllowed("/dashboard/not-a-real-page", context("admin"))).toBe(false);
    expect(isDashboardPathAllowed("/contact", context("client"))).toBe(true);
  });

  it("keeps the Admin-only Operational Records route guarded but out of navigation", () => {
    expect(navKeys(context("admin"))).not.toContain("admin-operational-records");
    expect(isDashboardPathAllowed("/dashboard/operations", context("admin"))).toBe(true);
    expect(isDashboardPathAllowed("/dashboard/operations", context("sub_admin"))).toBe(false);
  });
});

describe("team banner navigation (round 5)", () => {
  const route = "/dashboard/team-banners";
  const scoped = (grants: { assignment: string; business_line: string; actions: string[] }[], status = "active") =>
    ({ ...context("sub_admin"), subAdminAccess: { status, version: 1, grants } }) as DashboardAccessContext;

  it("shows Team banners to the Main Admin and to every Additional Admin, grants or not", () => {
    expect(navKeys(context("admin"))).toContain("team-banners");
    const additional = { ...context("admin"), adminGrants: [{ action: "admin_teams.list", scope: "platform" }] };
    expect(navKeys(additional)).toContain("team-banners");
    expect(isDashboardPathAllowed(route, additional)).toBe(true);
    // Their review tab lives on Campaign approvals, which they may now open.
    expect(isDashboardPathAllowed("/dashboard/campaign-approvals", additional)).toBe(true);
    expect(navKeys(additional)).toContain("campaign-approvals");
  });

  it("shows Team banners only to a Sub Admin with a live Team Manager or RM grant", () => {
    const manager = scoped([{ assignment: "team_manager", business_line: "loans", actions: ["view"] }]);
    const rm = scoped([{ assignment: "relationship_manager", business_line: "real_estate", actions: ["view"] }]);
    const media = scoped([{ assignment: "media_sub_admin", business_line: "loans", actions: ["view"] }]);
    const suspended = scoped([{ assignment: "team_manager", business_line: "loans", actions: ["view"] }], "inactive");
    for (const access of [manager, rm]) {
      expect(navKeys(access)).toContain("team-banners");
      expect(isDashboardPathAllowed(route, access)).toBe(true);
    }
    for (const access of [media, suspended, context("sub_admin")]) {
      expect(navKeys(access)).not.toContain("team-banners");
      expect(isDashboardPathAllowed(route, access)).toBe(false);
    }
  });

  it("never offers authoring to Telecallers, Officers, Agents or Clients", () => {
    for (const access of [context("telecaller", "loans"), context("employee", "both"), context("agent", "loans"), context("client", "loans")]) {
      expect(navKeys(access)).not.toContain("team-banners");
      expect(isDashboardPathAllowed(route, access)).toBe(false);
    }
  });

  it("keeps banner and offer review behind a campaign grant", () => {
    expect(canReviewCampaigns(null)).toBe(true);
    expect(canReviewCampaigns(undefined)).toBe(true);
    expect(canReviewCampaigns([{ action: "banners.approve_banner", scope: "platform" }])).toBe(true);
    expect(canReviewCampaigns([{ action: "admin_teams.list", scope: "platform" }])).toBe(false);
  });
});

describe("staff overview route (round 6)", () => {
  const route = "/dashboard/staff/30000000-0000-4000-8000-000000000003";

  it("opens for the Main Admin and for an Additional Admin with the overview grant only", () => {
    expect(isDashboardPathAllowed(route, context("admin"))).toBe(true);
    const granted = { ...context("admin"), adminGrants: [{ action: "admin.staff_overview", scope: "loans" }] };
    expect(isDashboardPathAllowed(route, granted)).toBe(true);
    const other = { ...context("admin"), adminGrants: [{ action: "admin.list_users", scope: "platform" }] };
    expect(isDashboardPathAllowed(route, other)).toBe(false);
  });

  it("stays closed to Sub Admins, staff, Agents and Clients", () => {
    for (const access of [
      context("sub_admin"),
      { ...context("sub_admin"), managesTeam: true },
      context("telecaller", "loans"),
      context("employee", "both"),
      context("agent", "loans"),
      context("client", "loans"),
    ]) {
      expect(isDashboardPathAllowed(route, access)).toBe(false);
    }
  });
});

describe("self-funded contests navigation (round 6)", () => {
  const route = "/dashboard/contests";
  const scoped = (grants: { assignment: string; business_line: string; actions: string[] }[], status = "active") =>
    ({ ...context("sub_admin"), subAdminAccess: { status, version: 1, grants } }) as DashboardAccessContext;

  it("opens Contests to a scoped Sub Admin only with a live Team Manager grant", () => {
    const manager = scoped([{ assignment: "team_manager", business_line: "real_estate", actions: ["view"] }]);
    const media = scoped([{ assignment: "media_sub_admin", business_line: "loans", actions: ["view"] }]);
    const suspended = scoped([{ assignment: "team_manager", business_line: "loans", actions: ["view"] }], "inactive");
    expect(isDashboardPathAllowed(route, manager)).toBe(true);
    expect(navKeys(manager)).toContain("sub-admin-contests");
    for (const access of [media, suspended]) {
      expect(isDashboardPathAllowed(route, access)).toBe(false);
      expect(navKeys(access)).not.toContain("sub-admin-contests");
    }
  });

  it("keeps Contests for legacy Sub Admins and participants as before", () => {
    expect(isDashboardPathAllowed(route, context("sub_admin"))).toBe(true);
    expect(navKeys(context("sub_admin"))).toContain("sub-admin-contests");
    expect(isDashboardPathAllowed(route, context("telecaller", "loans"))).toBe(true);
    expect(isDashboardPathAllowed(route, context("client", "loans"))).toBe(false);
  });
});
