import { afterEach, describe, expect, it, vi } from "vitest";

import { registerBusinessLineGetter, registerTokenGetter } from "@/lib/api/client";
import { listAuditLog } from "@/lib/admin-api";
import { getReportTelecallers, type ReportBusinessLine } from "@/lib/reports-api";

// "Both departments" used to reach the API as business_line=both, which it
// rejects with a 422. Every department filter now leaves it out instead.

function fakeResponse(body: unknown): Response {
  return { ok: true, status: 200, text: async () => JSON.stringify(body) } as unknown as Response;
}

afterEach(() => {
  vi.unstubAllGlobals();
  registerTokenGetter(() => null);
  registerBusinessLineGetter(() => null);
});

function stubFetch(body: unknown) {
  registerTokenGetter(() => "admin-token");
  const fetchMock = vi.fn(async (_url: string, _options?: RequestInit) => fakeResponse(body));
  vi.stubGlobal("fetch", fetchMock);
  return () => fetchMock.mock.calls.map(([url]) => new URL(url, "http://localhost"));
}

describe("department filters in API requests", () => {
  it("never sends both or all to the audit log", async () => {
    const urls = stubFetch({ entries: [], total: 0 });
    await listAuditLog({ businessLine: "both" as unknown as "loans" });
    await listAuditLog({ businessLine: "all" as unknown as "loans" });
    await listAuditLog({ businessLine: "real_estate" });
    expect(urls().map((url) => url.searchParams.get("business_line"))).toEqual([null, null, "real_estate"]);
  });

  it("never sends both to the report telecaller lookup", async () => {
    const urls = stubFetch([]);
    await getReportTelecallers("both" as unknown as ReportBusinessLine);
    await getReportTelecallers("loans");
    expect(urls().map((url) => url.searchParams.get("business_line"))).toEqual([null, "loans"]);
  });
});
