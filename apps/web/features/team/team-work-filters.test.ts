import { describe, expect, it } from "vitest";

import type { TeamLeadRow, TeamTaskRow } from "@/lib/staff-teams-api";

import { filtersFromQuery, filtersToQuery } from "@/features/dashboard/url-filters";

import {
  DEFAULT_TEAM_WORK_FILTERS,
  DEFAULT_TEAM_WORK_URL_STATE,
  TEAM_WORK_URL_SCHEMA,
  filterTeamLeads,
  filterTeamTasks,
  teamWorkFiltersActive,
} from "./team-work-filters";

const NOW = new Date("2026-11-15T10:00:00Z");
const ASHA = "30000000-0000-4000-8000-000000000001";
const BALA = "30000000-0000-4000-8000-000000000002";

function lead(overrides: Partial<TeamLeadRow>): TeamLeadRow {
  return {
    id: crypto.randomUUID(),
    lead_ref: "LD-00000001",
    name: "Kiran Kumar",
    mobile: "+919800000001",
    status: "working",
    business_line: "loans",
    created_at: NOW.toISOString(),
    updated_at: NOW.toISOString(),
    requests: [],
    last_call: null,
    assigned_to: { staff_profile_uuid: ASHA, first_name: "Asha", last_name: "Rao" },
    signals: { loan_statuses: [], last_disposition: null, last_interest_level: null, referrer: null },
    hidden_fields: [],
    resubmit_count: 0,
    reassign_count: 0,
    lead_progress: "open",
    needs_review: false,
    ...overrides,
  };
}

function task(overrides: Partial<TeamTaskRow>): TeamTaskRow {
  return {
    id: crypto.randomUUID(),
    lead_uuid: crypto.randomUUID(),
    lead_name: "Field Client",
    lead_mobile: "+919800000002",
    task_type: "document_collection",
    status: "assigned",
    business_line: "loans",
    notes: null,
    due_at: null,
    created_at: NOW.toISOString(),
    updated_at: NOW.toISOString(),
    assigned_to: { staff_profile_uuid: BALA, first_name: "Bala", last_name: "Rao" },
    signals: { loan_statuses: [], last_disposition: null, last_interest_level: null, referrer: null },
    hidden_fields: [],
    ...overrides,
  };
}

describe("team work filters", () => {
  it("starts inactive and passes everything", () => {
    const rows = [lead({}), lead({ status: "closed" })];
    expect(teamWorkFiltersActive(DEFAULT_TEAM_WORK_FILTERS)).toBe(false);
    expect(filterTeamLeads(rows, DEFAULT_TEAM_WORK_FILTERS, NOW)).toHaveLength(2);
  });

  it("filters leads by assignee, status, search and the shared lead signals", () => {
    const hot = lead({
      name: "Priya Shah",
      mobile: "+919811122233",
      signals: {
        loan_statuses: ["under_review"],
        last_disposition: "connected",
        last_interest_level: "hot",
        referrer: { kind: "agent", reference_id: "AG-1042" },
      },
    });
    const bala = lead({ assigned_to: { staff_profile_uuid: BALA, first_name: "Bala", last_name: "Rao" } });
    const notCalled = lead({ name: "Nobody Called" });
    const rows = [hot, bala, notCalled];
    const base = DEFAULT_TEAM_WORK_FILTERS;

    expect(filterTeamLeads(rows, { ...base, assignees: [BALA] }, NOW)).toEqual([bala]);
    expect(filterTeamLeads(rows, { ...base, search: "priya" }, NOW)).toEqual([hot]);
    expect(filterTeamLeads(rows, { ...base, search: "11122" }, NOW)).toEqual([hot]);
    expect(filterTeamLeads(rows, { ...base, loanStatus: "under_review" }, NOW)).toEqual([hot]);
    expect(filterTeamLeads(rows, { ...base, interest: "hot" }, NOW)).toEqual([hot]);
    expect(filterTeamLeads(rows, { ...base, source: "agent", referredBy: "ag-10" }, NOW)).toEqual([hot]);
    expect(filterTeamLeads(rows, { ...base, callStatus: "not_called" }, NOW)).toEqual([bala, notCalled]);
    expect(filterTeamLeads(rows, { ...base, status: "closed" }, NOW)).toEqual([]);
  });

  it("filters several members, lead history and the lead's Officer (round 4)", () => {
    const moved = lead({
      name: "Moved Lead",
      resubmit_count: 1,
      reassign_count: 2,
      agent_expired_at: "2026-11-01T00:00:00Z",
      officer: { name: "Olga Field", staff_code: "EM-LN7K9OLGA" },
    });
    const bala = lead({ assigned_to: { staff_profile_uuid: BALA, first_name: "Bala", last_name: "Rao" } });
    const plain = lead({ name: "Plain Lead" });
    const rows = [moved, bala, plain];
    const base = DEFAULT_TEAM_WORK_FILTERS;
    expect(filterTeamLeads(rows, { ...base, assignees: [ASHA, BALA] }, NOW)).toEqual(rows);
    expect(filterTeamLeads(rows, { ...base, reassigned: "yes" }, NOW)).toEqual([moved]);
    expect(filterTeamLeads(rows, { ...base, reassigned: "no" }, NOW)).toEqual([bala, plain]);
    expect(filterTeamLeads(rows, { ...base, expired: "yes" }, NOW)).toEqual([moved]);
    expect(filterTeamLeads(rows, { ...base, resubmission: "no" }, NOW)).toEqual([bala, plain]);
    expect(filterTeamLeads(rows, { ...base, officerCodes: ["EM-LN7K9OLGA"] }, NOW)).toEqual([moved]);
    expect(teamWorkFiltersActive({ ...base, officerCodes: ["EM-LN7K9OLGA"] })).toBe(true);
    expect(teamWorkFiltersActive({ ...base, expired: "no" })).toBe(true);
  });

  it("keeps Open / All and the filters in the URL", () => {
    const view = { ...DEFAULT_TEAM_WORK_URL_STATE, scope: "all" as const, assignees: [BALA], reassigned: "yes" as const };
    const query = filtersToQuery(TEAM_WORK_URL_SCHEMA, DEFAULT_TEAM_WORK_URL_STATE, view);
    expect(query).toMatchObject({ work: "all", member: BALA, reassigned: "yes", q: null });
    expect(filtersFromQuery(TEAM_WORK_URL_SCHEMA, DEFAULT_TEAM_WORK_URL_STATE, query)).toEqual(view);
    expect(
      filtersFromQuery(TEAM_WORK_URL_SCHEMA, DEFAULT_TEAM_WORK_URL_STATE, { work: "closed", member: "asha", status: "DROP TABLE" }),
    ).toEqual(DEFAULT_TEAM_WORK_URL_STATE);
  });

  it("finds a lead by its exact reference", () => {
    const target = lead({ lead_ref: "LD-00000777" });
    const other = lead({ lead_ref: "LD-00007770" });
    const rows = [target, other];
    const base = DEFAULT_TEAM_WORK_FILTERS;
    expect(filterTeamLeads(rows, { ...base, search: "LD-00000777" }, NOW)).toEqual([target]);
    expect(filterTeamLeads(rows, { ...base, search: "ld-777" }, NOW)).toEqual([target]);
    expect(filterTeamLeads(rows, { ...base, search: "7770" }, NOW)).toEqual([other]);
  });

  it("keeps only open leads past their follow-up when overdue is on", () => {
    const due = lead({
      last_call: { disposition: "callback_requested", interest_level: null, follow_up_at: "2026-11-14T10:00:00Z", created_at: NOW.toISOString() },
    });
    const later = lead({
      last_call: { disposition: "callback_requested", interest_level: null, follow_up_at: "2026-11-16T10:00:00Z", created_at: NOW.toISOString() },
    });
    const closed = lead({ status: "closed", last_call: due.last_call });
    expect(filterTeamLeads([due, later, closed], { ...DEFAULT_TEAM_WORK_FILTERS, overdueOnly: true }, NOW)).toEqual([due]);
  });

  it("filters tasks by type, status, overdue due time and client search", () => {
    const late = task({ due_at: "2026-11-14T09:00:00Z", task_type: "property_visit" });
    const fine = task({ due_at: "2026-11-20T09:00:00Z" });
    const blocked = task({ status: "blocked", lead_name: "Ravi Teja" });
    const rows = [late, fine, blocked];
    const base = DEFAULT_TEAM_WORK_FILTERS;
    expect(filterTeamTasks(rows, { ...base, taskType: "property_visit" }, NOW)).toEqual([late]);
    expect(filterTeamTasks(rows, { ...base, overdueOnly: true }, NOW)).toEqual([late]);
    expect(filterTeamTasks(rows, { ...base, status: "blocked" }, NOW)).toEqual([blocked]);
    expect(filterTeamTasks(rows, { ...base, search: "ravi" }, NOW)).toEqual([blocked]);
  });
});

describe("team work product filter", () => {
  const CARD = "40000000-0000-4000-8000-000000000001";
  const HOME = "40000000-0000-4000-8000-000000000002";

  it("matches the stored product of a lead or a task's lead", () => {
    const leads = [
      lead({ product_id: CARD, product_label: "Platinum Card" }),
      lead({ product_id: HOME, product_label: "Home Loan" }),
      lead({}),
    ];
    const tasks = [task({ product_id: HOME, product_label: "Home Loan" }), task({})];
    const byProduct = { ...DEFAULT_TEAM_WORK_FILTERS, loanTypeIds: [HOME] };
    expect(filterTeamLeads(leads, { ...DEFAULT_TEAM_WORK_FILTERS, loanTypeIds: [CARD] }, NOW).map((row) => row.product_label)).toEqual(["Platinum Card"]);
    expect(filterTeamTasks(tasks, byProduct, NOW)).toHaveLength(1);
    expect(teamWorkFiltersActive(byProduct)).toBe(true);
  });

  it("still finds a lead through an application of the product", () => {
    const applied = lead({
      signals: {
        loan_statuses: ["new"], last_disposition: null, last_interest_level: null, referrer: null,
        facets: { loans: [{ loan_type_id: HOME, loan_type_label: "Home Loan", status: "new" }], deals: [] },
      },
    });
    expect(filterTeamLeads([applied], { ...DEFAULT_TEAM_WORK_FILTERS, loanTypeIds: [HOME] }, NOW)).toHaveLength(1);
  });
});

describe("team work progress filter (round 6 S10b)", () => {
  const rows = [
    lead({ id: "a", lead_progress: "open" }),
    lead({ id: "b", lead_progress: "under_process", needs_review: true }),
    lead({ id: "c", lead_progress: "not_converted" }),
  ];

  it("narrows to one progress value or to leads that need review", () => {
    const ids = (progress: string) =>
      filterTeamLeads(rows, { ...DEFAULT_TEAM_WORK_FILTERS, progress }, NOW).map((row) => row.id);
    expect(ids("all")).toEqual(["a", "b", "c"]);
    expect(ids("not_converted")).toEqual(["c"]);
    expect(ids("needs_review")).toEqual(["b"]);
    expect(teamWorkFiltersActive({ ...DEFAULT_TEAM_WORK_FILTERS, progress: "open" })).toBe(true);
  });

  it("keeps the progress filter in the URL and drops an unknown value", () => {
    const view = { ...DEFAULT_TEAM_WORK_URL_STATE, progress: "needs_review" };
    const query = filtersToQuery(TEAM_WORK_URL_SCHEMA, DEFAULT_TEAM_WORK_URL_STATE, view);
    expect(query.progress).toBe("needs_review");
    expect(filtersFromQuery(TEAM_WORK_URL_SCHEMA, DEFAULT_TEAM_WORK_URL_STATE, query)).toEqual(view);
    expect(
      filtersFromQuery(TEAM_WORK_URL_SCHEMA, DEFAULT_TEAM_WORK_URL_STATE, { progress: "closed" }).progress,
    ).toBe("all");
  });
});
