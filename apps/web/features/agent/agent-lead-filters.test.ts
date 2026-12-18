import { describe, expect, it } from "vitest";

import { filtersFromQuery, filtersToQuery, queryString } from "@/features/dashboard/url-filters";
import type { AgentLead } from "@/lib/agent-api";

import {
  AGENT_LEAD_URL_SCHEMA,
  DEFAULT_AGENT_LEAD_FILTERS,
  DEFAULT_AGENT_LEAD_URL_STATE,
  agentLeadScope,
  filterAgentLeads,
} from "./agent-lead-filters";

function lead(id: string, overrides: Partial<AgentLead> = {}): AgentLead {
  return {
    id,
    lead_ref: `LD-0000000${id.slice(-1)}`,
    name: `Lead ${id}`,
    mobile: "+919812345678",
    business_line: "loans",
    status: "working",
    registered: true,
    editable: false,
    resubmittable: false,
    resubmit_count: 0,
    last_resubmitted_at: null,
    reassign_count: 0,
    expires_at: null,
    expired_at: null,
    created_at: "2026-11-01T00:00:00Z",
    updated_at: "2026-11-01T00:00:00Z",
    eligibility: "eligible",
    eligibility_reason: null,
    eligibility_reason_label: null,
    facets: { loans: [], deals: [] },
    lead_progress: "open",
    needs_review: false,
    ...overrides,
  };
}

const ROWS = [
  lead("lead-1", { lead_progress: "under_process" }),
  lead("lead-2", { lead_progress: "converted", needs_review: true }),
  lead("lead-3", { lead_progress: "converted" }),
  lead("lead-4", { lead_progress: "not_converted" }),
];

const ids = (progress: string) =>
  filterAgentLeads(ROWS, { ...DEFAULT_AGENT_LEAD_FILTERS, progress }, agentLeadScope(ROWS)).map((row) => row.id);

describe("Agent lead progress filter (user decision of 2026-12-18)", () => {
  it("keeps every lead by default and narrows to one progress value", () => {
    expect(DEFAULT_AGENT_LEAD_FILTERS.progress).toBe("all");
    expect(ids("all")).toEqual(["lead-1", "lead-2", "lead-3", "lead-4"]);
    expect(ids("converted")).toEqual(["lead-2", "lead-3"]);
    expect(ids("under_process")).toEqual(["lead-1"]);
  });

  it("lists only flagged leads under Needs review, whatever their progress", () => {
    expect(ids("needs_review")).toEqual(["lead-2"]);
  });

  it("keeps the choice in the URL and drops an unknown value", () => {
    const state = { ...DEFAULT_AGENT_LEAD_URL_STATE, progress: "needs_review" };
    expect(queryString(filtersToQuery(AGENT_LEAD_URL_SCHEMA, DEFAULT_AGENT_LEAD_URL_STATE, state))).toBe(
      "?progress=needs_review",
    );
    expect(filtersFromQuery(AGENT_LEAD_URL_SCHEMA, DEFAULT_AGENT_LEAD_URL_STATE, { progress: "converted" }).progress).toBe(
      "converted",
    );
    expect(filtersFromQuery(AGENT_LEAD_URL_SCHEMA, DEFAULT_AGENT_LEAD_URL_STATE, { progress: "bogus" }).progress).toBe(
      "all",
    );
  });
});
