import { afterEach, describe, expect, it, vi } from "vitest";

import { registerBusinessLineGetter, registerTokenGetter } from "@/lib/api/client";

import { getOperationalUsers, getStaffOverview } from "./admin-users-api";

function fakeResponse(): Response {
  return {
    ok: true,
    status: 200,
    text: async () => JSON.stringify({ users: [], total: 0, staff_excluded: false }),
  } as unknown as Response;
}

afterEach(() => {
  vi.unstubAllGlobals();
  registerTokenGetter(() => null);
  registerBusinessLineGetter(() => null);
});

describe("Admin user directory query", () => {
  it("sends the All staff filters to the server", async () => {
    registerTokenGetter(() => "admin-token");
    const fetchMock = vi.fn(async (_url: string, _options?: RequestInit) => fakeResponse());
    vi.stubGlobal("fetch", fetchMock);

    await getOperationalUsers({
      limit: 25,
      offset: 50,
      staffOnly: true,
      role: "telecaller",
      department: "real_estate",
      productId: "10000000-0000-4000-8000-000000000001",
      teamManager: "20000000-0000-4000-8000-000000000002",
    });

    const url = new URL(String(fetchMock.mock.calls[0][0]), "http://api.test");
    expect(url.pathname).toBe("/api/v1/admin/users");
    expect(Object.fromEntries(url.searchParams)).toEqual({
      limit: "25",
      offset: "50",
      staff_only: "true",
      role: "telecaller",
      department: "real_estate",
      product_id: "10000000-0000-4000-8000-000000000001",
      team_manager: "20000000-0000-4000-8000-000000000002",
    });
  });

  it("leaves the staff filters out of the plain directory", async () => {
    registerTokenGetter(() => "admin-token");
    const fetchMock = vi.fn(async (_url: string, _options?: RequestInit) => fakeResponse());
    vi.stubGlobal("fetch", fetchMock);

    await getOperationalUsers({ businessLine: "loans" });

    const url = new URL(String(fetchMock.mock.calls[0][0]), "http://api.test");
    expect(Object.fromEntries(url.searchParams)).toEqual({
      limit: "25",
      offset: "0",
      business_line: "loans",
    });
  });
});

describe("Staff overview read", () => {
  it("asks for one staff member's overview by id, encoded", async () => {
    registerTokenGetter(() => "admin-token");
    const fetchMock = vi.fn(async (_url: string, _options?: RequestInit) => fakeResponse());
    vi.stubGlobal("fetch", fetchMock);

    await getStaffOverview("30000000-0000-4000-8000-000000000003");
    await getStaffOverview("../users");

    const first = new URL(String(fetchMock.mock.calls[0][0]), "http://api.test");
    expect(first.pathname).toBe("/api/v1/admin/staff/30000000-0000-4000-8000-000000000003/overview");
    expect(first.search).toBe("");
    expect(fetchMock.mock.calls[0][1]?.method ?? "GET").toBe("GET");
    // A path-like id stays inside the overview route.
    expect(String(fetchMock.mock.calls[1][0])).toContain("/api/v1/admin/staff/..%2Fusers/overview");
  });
});
