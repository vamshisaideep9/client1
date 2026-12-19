import { describe, expect, it } from "vitest";

import { filtersFromQuery, filtersToQuery } from "@/features/dashboard/url-filters";
import { adminLeadListQuery } from "@/lib/admin-api";

import {
  ASSIGNED_LEADS_URL_SCHEMA,
  DEFAULT_ASSIGNED_LEADS_URL_STATE,
  assignedLeadsServerFilters,
  assignedLeadsServerFiltersActive,
} from "./assigned-leads-filters";

const HOME = "11111111-1111-4111-8111-111111111111";
const CARD = "22222222-2222-4222-8222-222222222222";

describe("Admin lead assignments filters", () => {
  it("sends only the chosen server filters to the API", () => {
    expect(adminLeadListQuery(assignedLeadsServerFilters(DEFAULT_ASSIGNED_LEADS_URL_STATE))).toBe("");
    const view = {
      ...DEFAULT_ASSIGNED_LEADS_URL_STATE,
      resubmission: "no" as const,
      expired: "yes" as const,
      reassigned: "yes" as const,
      productIds: [HOME, CARD],
      telecallerCodes: ["TC-LN7K9TARA"],
      officerCodes: ["EM-LN7K9OLGA", "EM-LN7K9OMAR"],
    };
    const params = new URLSearchParams(adminLeadListQuery(assignedLeadsServerFilters(view)).slice(1));
    expect(params.get("resubmitted")).toBe("false");
    expect(params.get("expired")).toBe("true");
    expect(params.get("reassigned")).toBe("true");
    expect(params.getAll("product_id")).toEqual([HOME, CARD]);
    expect(params.getAll("telecaller_code")).toEqual(["TC-LN7K9TARA"]);
    expect(params.getAll("officer_code")).toEqual(["EM-LN7K9OLGA", "EM-LN7K9OMAR"]);
    expect(assignedLeadsServerFiltersActive(view)).toBe(true);
    expect(assignedLeadsServerFiltersActive(DEFAULT_ASSIGNED_LEADS_URL_STATE)).toBe(false);
  });

  it("caps each repeatable filter at 50 values, without repeats", () => {
    const codes = Array.from({ length: 60 }, (_, index) => `EM-${index}`);
    const params = new URLSearchParams(adminLeadListQuery({ officerCodes: [...codes, "EM-0"] }).slice(1));
    expect(params.getAll("officer_code")).toHaveLength(50);
    expect(new Set(params.getAll("officer_code")).size).toBe(50);
  });

  it("keeps every filter, the sort and the page in the URL", () => {
    const view = {
      ...DEFAULT_ASSIGNED_LEADS_URL_STATE,
      search: "Kiran",
      line: "loans",
      status: "working",
      from: "2026-11-01",
      reassigned: "yes" as const,
      productIds: [HOME],
      officerCodes: ["EM-LN7K9OLGA"],
      sortKey: "created_at" as const,
      sortDir: "desc" as const,
      page: 3,
    };
    const query = filtersToQuery(ASSIGNED_LEADS_URL_SCHEMA, DEFAULT_ASSIGNED_LEADS_URL_STATE, view);
    expect(query).toMatchObject({ q: "Kiran", line: "loans", product: HOME, officer: "EM-LN7K9OLGA", page: "4" });
    expect(filtersFromQuery(ASSIGNED_LEADS_URL_SCHEMA, DEFAULT_ASSIGNED_LEADS_URL_STATE, query)).toEqual(view);
    expect(
      filtersFromQuery(ASSIGNED_LEADS_URL_SCHEMA, DEFAULT_ASSIGNED_LEADS_URL_STATE, {
        line: "both",
        status: "closed",
        telecaller: "../admin",
        product: "home",
      }),
    ).toEqual(DEFAULT_ASSIGNED_LEADS_URL_STATE);
  });
});
