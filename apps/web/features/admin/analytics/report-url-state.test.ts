import { createLoader, createSerializer } from "nuqs";
import { describe, expect, it } from "vitest";

import {
  REPORT_QUERY_PARSERS,
  REPORT_URL_KEYS,
  attendanceMonthFromQuery,
  detailValuesFromQuery,
  defaultReportFilters,
  reportViewFromQuery,
  reportViewToQuery,
  type ReportView,
} from "./report-url-state";

const NOW = new Date("2026-12-03T06:00:00Z");
const DEFAULTS = defaultReportFilters(NOW);
const AGENT = "60000000-0000-4000-8000-000000000001";

const serializeLeads = createSerializer(REPORT_QUERY_PARSERS, { urlKeys: REPORT_URL_KEYS.leads });
const loadLeads = createLoader(REPORT_QUERY_PARSERS, { urlKeys: REPORT_URL_KEYS.leads });
const loadLoans = createLoader(REPORT_QUERY_PARSERS, { urlKeys: REPORT_URL_KEYS.loans });

function view(overrides: Partial<ReportView> = {}): ReportView {
  return { filters: DEFAULTS, sortBy: undefined, sortDir: "desc", page: 1, ...overrides };
}

describe("analytics report URL state", () => {
  it("writes nothing for an untouched report", () => {
    expect(serializeLeads(reportViewToQuery(view(), DEFAULTS))).toBe("");
  });

  it("writes only changed values, under the tab's own prefix", () => {
    const url = serializeLeads(
      reportViewToQuery(
        view({
          filters: {
            ...DEFAULTS,
            dateFrom: "2026-11-01",
            dateTo: "2026-11-30",
            bucket: "month",
            businessLine: "real_estate",
            agentProfileUuids: [AGENT],
            detail: { leadSource: ["client"], propertyCity: "Hyderabad", amountMin: "" },
          },
          sortBy: "total",
          sortDir: "asc",
          page: 3,
        }),
        DEFAULTS,
      ),
    );
    const params = new URLSearchParams(url);
    expect(Object.fromEntries(params)).toEqual({
      "leads.from": "2026-11-01",
      "leads.to": "2026-11-30",
      "leads.bucket": "month",
      "leads.line": "real_estate",
      "leads.agents": AGENT,
      "leads.source": "client",
      "leads.city": "Hyderabad",
      "leads.sort": "total",
      "leads.dir": "asc",
      "leads.page": "3",
    });
  });

  it("round-trips a view through the URL", () => {
    const original = view({
      filters: {
        ...DEFAULTS,
        dateFrom: "2026-10-01",
        dateTo: "2026-10-31",
        businessLine: "loans",
        agentProfileUuids: [AGENT],
        detail: {
          loanStatus: ["disbursed", "sanctioned"],
          loanTypeId: [AGENT],
          telecallerProfileUuid: [AGENT],
          amountMax: "500000",
        },
      },
      sortBy: "converted",
      sortDir: "desc",
      page: 2,
    });
    const params = new URLSearchParams(serializeLeads(reportViewToQuery(original, DEFAULTS)));
    expect(reportViewFromQuery("leads", loadLeads(params), DEFAULTS)).toEqual(original);
  });

  it("keeps each tab's filters apart", () => {
    const params = new URLSearchParams("leads.line=loans&loans.line=real_estate&loans.page=2");
    expect(reportViewFromQuery("leads", loadLeads(params), DEFAULTS).filters.businessLine).toBe("loans");
    const loans = reportViewFromQuery("loans", loadLoans(params), DEFAULTS);
    expect(loans.filters.businessLine).toBe("real_estate");
    expect(loans.page).toBe(2);
  });

  it("reads both or all as every department, never a department filter", () => {
    for (const line of ["both", "all", "anything"]) {
      const params = new URLSearchParams(`leads.line=${line}`);
      expect(reportViewFromQuery("leads", loadLeads(params), DEFAULTS).filters.businessLine).toBeUndefined();
    }
    expect(
      reportViewToQuery(view({ filters: { ...DEFAULTS, businessLine: "both" as never } }), DEFAULTS).line,
    ).toBeNull();
  });

  it("falls back to defaults for malformed or stale values", () => {
    const params = new URLSearchParams(
      [
        "leads.from=2026-02-30",
        "leads.to=nope",
        "leads.bucket=year",
        "leads.agents=not-a-uuid," + AGENT,
        "leads.source=everyone",
        "leads.sort=total;drop",
        "leads.dir=sideways",
        "leads.page=-4",
      ].join("&"),
    );
    expect(reportViewFromQuery("leads", loadLeads(params), DEFAULTS)).toEqual(
      view({ filters: { ...DEFAULTS, agentProfileUuids: [AGENT] } }),
    );
  });

  it("drops an inverted date range and the per-report filters on the Agents tab", () => {
    const query = { from: "2026-11-30", to: "2026-11-01", leadStatus: ["new"] };
    const agents = reportViewFromQuery("agents", query, DEFAULTS);
    expect(agents.filters.dateFrom).toBe(DEFAULTS.dateFrom);
    expect(agents.filters.dateTo).toBe(DEFAULTS.dateTo);
    expect(agents.filters.detail).toEqual({});
  });

  it("reads several values per filter and still reads an old single-value link", () => {
    const params = new URLSearchParams(
      ["leads.loan=sanctioned,disbursed", "leads.status=new", "leads.product=" + AGENT].join("&"),
    );
    expect(reportViewFromQuery("leads", loadLeads(params), DEFAULTS).filters.detail).toEqual({
      loanStatus: ["sanctioned", "disbursed"],
      leadStatus: ["new"],
      loanTypeId: [AGENT],
    });
    // Several values are written comma-separated under the same key.
    const written = new URLSearchParams(
      serializeLeads(
        reportViewToQuery(view({ filters: { ...DEFAULTS, detail: { loanStatus: ["sanctioned", "disbursed"] } } }), DEFAULTS),
      ),
    );
    expect(written.get("leads.loan")).toBe("sanctioned,disbursed");
  });

  it("drops invalid, repeated and excess values of a multi-value filter", () => {
    const params = new URLSearchParams(
      [
        "leads.loan=sanctioned,maybe,sanctioned,disbursed",
        "leads.source=client,everyone",
        "leads.product=not-a-uuid," + AGENT,
        "leads.call=" + Array.from({ length: 60 }, () => "busy").join(","),
      ].join("&"),
    );
    expect(reportViewFromQuery("leads", loadLeads(params), DEFAULTS).filters.detail).toEqual({
      loanStatus: ["sanctioned", "disbursed"],
      leadSource: ["client"],
      loanTypeId: [AGENT],
      callStatus: ["busy"],
    });
    expect(detailValuesFromQuery("bankId", Array.from({ length: 60 }, (_, i) => `${AGENT.slice(0, -2)}${String(i).padStart(2, "0")}`))).toHaveLength(50);
  });

  it("ignores a sort direction without a sort column", () => {
    expect(reportViewToQuery(view({ sortDir: "asc" }), DEFAULTS).dir).toBeNull();
    expect(reportViewFromQuery("leads", { dir: "asc" }, DEFAULTS).sortDir).toBe("desc");
  });
});

describe("attendanceMonthFromQuery()", () => {
  it("keeps a valid past or current month", () => {
    expect(attendanceMonthFromQuery("2026-07", NOW)).toBe("2026-07");
    expect(attendanceMonthFromQuery("2026-12", NOW)).toBe("2026-12");
  });

  it("falls back to last month for missing, malformed, future or ancient months", () => {
    for (const value of [null, "", "2026-13", "2027-01", "1999-12", "July"]) {
      expect(attendanceMonthFromQuery(value, NOW)).toBe("2026-11");
    }
  });
});
