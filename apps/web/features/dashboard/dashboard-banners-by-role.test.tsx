import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import DashboardPage from "@/app/(app)/dashboard/page";

// Round 5, item 3: Agents see dashboard banners as well as Clients. The API
// applies each banner's audience rules per role; this only decides which homes
// render the banner list at all.

vi.stubGlobal("React", React);

const state = vi.hoisted(() => ({
  role: "client" as string,
  businessLine: "loans" as string,
}));

vi.mock("@/components/auth/session-provider", () => ({
  useAuth: () => ({ session: { role: state.role, businessLine: state.businessLine } }),
}));
vi.mock("@/features/dashboard/me-provider", () => ({
  useMe: () => ({ me: {}, status: "ready", error: null, errorStatus: null, retry: () => {} }),
}));
vi.mock("@/features/dashboard/line-provider", () => ({ useLine: () => ({ activeLine: "loans" }) }));
vi.mock("@/features/dashboard/personalized-placements", () => ({
  PersonalizedPlacements: ({ showBanners = false, businessLine }: { showBanners?: boolean; businessLine: string }) => (
    <div data-placements={businessLine} data-show-banners={String(showBanners)} />
  ),
}));
vi.mock("@/features/dashboard/team-banner-carousel", () => ({
  TeamBannerCarousel: () => <div data-team-banners="" />,
}));
const { stub } = vi.hoisted(() => ({ stub: () => null }));
vi.mock("@/features/agent/agent-home", () => ({ AgentHome: stub }));
vi.mock("@/features/telecaller/telecaller-home", () => ({ TelecallerHome: stub }));
vi.mock("@/features/employee/employee-home", () => ({ EmployeeHome: stub }));
vi.mock("@/features/dashboard/loans-applications", () => ({ LoansApplications: stub }));
vi.mock("@/features/dashboard/client-relationship-manager", () => ({ ClientRelationshipManagerCard: stub }));
vi.mock("@/features/real-estate/real-estate-home", () => ({ RealEstateHome: stub }));
vi.mock("@/features/real-estate/home-skeleton", () => ({ RealEstateHomeSkeleton: stub }));
vi.mock("@/features/admin/admin-home", () => ({ AdminHome: stub }));
vi.mock("@/features/admin/user-provisioning-view", () => ({ UserProvisioningView: stub }));
vi.mock("@/features/sub-admin/sub-admin-home", () => ({ SubAdminHome: stub }));
vi.mock("@/features/sub-admin/scoped-sub-admin-home", () => ({ ScopedSubAdminHome: stub }));
vi.mock("@/features/dashboard/fetch-error", () => ({ FetchError: stub }));

function renderFor(role: string, businessLine = "loans"): string {
  state.role = role;
  state.businessLine = businessLine;
  return renderToStaticMarkup(<DashboardPage />);
}

beforeEach(() => {
  state.role = "client";
  state.businessLine = "loans";
});

describe("dashboard banners by role", () => {
  it("shows banners on the Client and Agent homes", () => {
    expect(renderFor("client")).toContain('data-show-banners="true"');
    const agent = renderFor("agent", "real_estate");
    expect(agent).toContain('data-show-banners="true"');
    expect(agent).toContain('data-placements="real_estate"');
  });

  it("keeps staff workspaces to offers only", () => {
    expect(renderFor("telecaller")).toContain('data-show-banners="false"');
    expect(renderFor("employee")).toContain('data-show-banners="false"');
  });
});

// Round 5, items 2 and 3: team banners show on staff and Agent homes; the API
// decides each viewer's audience. Clients never see them.
describe("team banner carousel by role", () => {
  it("shows the carousel on Telecaller, Officer, Agent, Sub Admin and Admin homes", () => {
    for (const role of ["telecaller", "employee", "agent", "sub_admin", "admin"]) {
      expect(renderFor(role)).toContain("data-team-banners");
    }
  });

  it("keeps it off the Client home", () => {
    expect(renderFor("client")).not.toContain("data-team-banners");
    expect(renderFor("client", "real_estate")).not.toContain("data-team-banners");
  });
});
