// Filters for the Agent's own Leads list (CS-024): search, status,
// eligibility, and — from the Batch C facts on each row — product, bank and
// loan status (loans line) or property category, type and deal status (real
// estate line). An Agent's list rows carry no call outcomes, referral codes or
// transactions, so those lead-signal filters never apply here. Round 4 adds Expired and
// Reassigned next to Resubmission, several products at once, the Telecaller
// and Officer working the lead, and keeps it all in the URL. Since the user
// decision of 2026-12-18 Agents also filter by round 6 lead progress,
// including "Needs review" (a negative call after disbursal, closure or
// conversion). Pure, for unit tests.

import { matchesEligibility } from "@/features/dashboard/eligibility";
import { LEAD_PROGRESS_FILTER_VALUES, matchesLeadProgress } from "@/features/dashboard/lead-progress";
import {
  LEAD_HISTORY_URL_SCHEMA,
  LEAD_PEOPLE_URL_SCHEMA,
  LEAD_SIGNAL_URL_SCHEMA,
} from "@/features/dashboard/lead-list-url";
import { choiceCodec, pageCodec, textCodec, type UrlSchema } from "@/features/dashboard/url-filters";
import {
  DEFAULT_LEAD_HISTORY_FILTERS,
  DEFAULT_LEAD_PEOPLE_FILTERS,
  DEFAULT_LEAD_SIGNAL_FILTERS,
  lineScope,
  matchesLeadHistory,
  matchesLeadSignals,
  matchesStaffCode,
  scopedLeadSignalFilters,
  type LeadHistoryFilters,
  type LeadPeopleFilters,
  type LeadSignalFilters,
  type LeadSignalScope,
} from "@/features/telecaller/lead-signal-filters";
import type { AgentLead } from "@/lib/agent-api";
import { matchesLeadRef } from "@/lib/lead-ref";

export const AGENT_LEAD_STATUS_LABEL: Record<string, string> = {
  new: "New",
  assigned: "Assigned",
  working: "Working",
  converted: "Converted",
  closed: "Closed",
  released: "Released",
  expired: "Expired",
};

export type AgentLeadFilters = LeadSignalFilters &
  LeadHistoryFilters &
  LeadPeopleFilters & {
    search: string;
    status: string;
    eligibility: string;
    /** "all", a derived progress value or "needs_review" (`?progress=converted`). */
    progress: string;
  };

export const DEFAULT_AGENT_LEAD_FILTERS: AgentLeadFilters = {
  ...DEFAULT_LEAD_SIGNAL_FILTERS,
  ...DEFAULT_LEAD_HISTORY_FILTERS,
  ...DEFAULT_LEAD_PEOPLE_FILTERS,
  search: "",
  status: "all",
  eligibility: "all",
  progress: "all",
};

export const AGENT_LEAD_TABS = ["leads", "not-accepted"] as const;

/** The Agent's Leads page as kept in the URL: tab, filters and page. */
export type AgentLeadUrlState = AgentLeadFilters & { tab: (typeof AGENT_LEAD_TABS)[number]; page: number };

export const DEFAULT_AGENT_LEAD_URL_STATE: AgentLeadUrlState = { ...DEFAULT_AGENT_LEAD_FILTERS, tab: "leads", page: 0 };

/** `/dashboard/leads?status=working&expired=no&officer=EM-…&page=2`; `page=` keeps older links working. */
export const AGENT_LEAD_URL_SCHEMA: UrlSchema<AgentLeadUrlState> = {
  ...LEAD_SIGNAL_URL_SCHEMA,
  ...LEAD_HISTORY_URL_SCHEMA,
  ...LEAD_PEOPLE_URL_SCHEMA,
  search: { key: "q", codec: textCodec(100) },
  status: { key: "status", codec: choiceCodec<string>(["all", ...Object.keys(AGENT_LEAD_STATUS_LABEL)]) },
  eligibility: { key: "eligibility", codec: choiceCodec<string>(["all", "eligible", "not_eligible"]) },
  progress: { key: "progress", codec: choiceCodec<string>(LEAD_PROGRESS_FILTER_VALUES) },
  tab: { key: "tab", codec: choiceCodec(AGENT_LEAD_TABS) },
  page: { key: "page", codec: pageCodec },
};

/** Agents are line-scoped, so every row shares one line; none without rows. */
export function agentLeadScope(rows: readonly Pick<AgentLead, "business_line">[]): LeadSignalScope {
  const line = rows.find((row) => row.business_line)?.business_line ?? "";
  return lineScope(line);
}

function matchesSearch(
  lead: Pick<AgentLead, "name" | "mobile" | "lead_ref">,
  search: string,
): boolean {
  const query = search.trim().toLocaleLowerCase();
  if (!query) return true;
  if (matchesLeadRef(search, lead.lead_ref)) return true;
  if ((lead.name ?? "").toLocaleLowerCase().includes(query)) return true;
  const digits = query.replace(/\D/g, "");
  return digits.length > 0 && lead.mobile.replace(/\D/g, "").includes(digits);
}

export function filterAgentLeads<T extends AgentLead>(
  rows: readonly T[],
  filters: AgentLeadFilters,
  scope: LeadSignalScope,
): T[] {
  const signals = scopedLeadSignalFilters(filters, scope);
  return rows.filter(
    (lead) =>
      (filters.status === "all" || lead.status === filters.status) &&
      matchesEligibility(lead, filters.eligibility) &&
      matchesLeadProgress(lead, filters.progress) &&
      matchesLeadHistory(
        { resubmitCount: lead.resubmit_count, expiredAt: lead.expired_at, reassignCount: lead.reassign_count },
        filters,
      ) &&
      matchesStaffCode(lead.telecaller?.staff_code, filters.telecallerCodes) &&
      matchesStaffCode(lead.officer?.staff_code, filters.officerCodes) &&
      matchesSearch(lead, filters.search) &&
      matchesLeadSignals({ facets: lead.facets }, signals),
  );
}
