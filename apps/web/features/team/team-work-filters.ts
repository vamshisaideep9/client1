// Filters for a manager's team work lists (CS-020). Pure and framework-free so
// the team-wide list, the member list and their unit tests share one rule set.
// The lead signal rules (loan status, last call, interest, referral) are the
// Telecaller / Employee lists' own `matchesLeadSignals`. Round 4 adds the
// lead-history filters (Resubmitted, Expired, Reassigned), several team members
// and the lead's Officer, and keeps every filter in the URL.

import { LEAD_PROGRESS_FILTER_VALUES, matchesLeadProgress } from "@/features/dashboard/lead-progress";
import { LEAD_HISTORY_URL_SCHEMA, LEAD_SIGNAL_URL_SCHEMA } from "@/features/dashboard/lead-list-url";
import {
  choiceCodec,
  flagCodec,
  listCodec,
  staffCodeListCodec,
  textCodec,
  UUID_PATTERN,
  type UrlSchema,
} from "@/features/dashboard/url-filters";
import {
  DEFAULT_LEAD_HISTORY_FILTERS,
  DEFAULT_LEAD_SIGNAL_FILTERS,
  leadHistoryFiltersActive,
  leadSignalFiltersActive,
  matchesLeadHistory,
  matchesLeadSignals,
  matchesStaffCode,
  type LeadHistoryFilters,
  type LeadSignalFilters,
  type LeadSignalValues,
} from "@/features/telecaller/lead-signal-filters";
import { matchesLeadRef } from "@/lib/lead-ref";
import type { TeamLeadRow, TeamTaskRow } from "@/lib/staff-teams-api";

export type TeamWorkFilters = LeadSignalFilters &
  LeadHistoryFilters & {
  /** Team members' staff profile ids (the assigned Telecaller or Officer); any of these. */
  assignees: string[];
  /** Staff codes of a lead's Officer (Telecaller teams); any of these. */
  officerCodes: string[];
  /** Lead or task status, or "all". */
  status: string;
  /** Round 6 S10b (leads): a derived progress value, "needs_review" or "all". */
  progress: string;
  /** Task type, or "all" (Employee teams). */
  taskType: string;
  /** Client name or mobile. */
  search: string;
  /** Leads past their follow-up, tasks past their due time. */
  overdueOnly: boolean;
};

export const DEFAULT_TEAM_WORK_FILTERS: TeamWorkFilters = {
  ...DEFAULT_LEAD_SIGNAL_FILTERS,
  ...DEFAULT_LEAD_HISTORY_FILTERS,
  assignees: [],
  officerCodes: [],
  status: "all",
  progress: "all",
  taskType: "all",
  search: "",
  overdueOnly: false,
};

const OPEN_LEAD = new Set(["assigned", "working"]);
const OPEN_TASK = new Set(["assigned", "in_progress", "blocked"]);

export function teamWorkFiltersActive(filters: TeamWorkFilters): boolean {
  return (
    leadSignalFiltersActive(filters) ||
    leadHistoryFiltersActive(filters) ||
    filters.assignees.length > 0 ||
    filters.officerCodes.length > 0 ||
    filters.status !== "all" ||
    filters.progress !== "all" ||
    filters.taskType !== "all" ||
    filters.search.trim() !== "" ||
    filters.overdueOnly
  );
}

function matchesSearch(query: string, ...values: (string | null | undefined)[]): boolean {
  const needle = query.trim().toLocaleLowerCase();
  if (!needle) return true;
  const digits = needle.replace(/\D/g, "");
  return values.some((value) => {
    if (!value) return false;
    if (value.toLocaleLowerCase().includes(needle)) return true;
    return digits.length >= 3 && value.replace(/\D/g, "").includes(digits);
  });
}

/** The lead facts the shared lead-signal filters read. */
export function teamSignalValues(row: TeamLeadRow | TeamTaskRow): LeadSignalValues {
  return {
    loanStatuses: row.signals?.loan_statuses,
    lastDisposition: row.signals?.last_disposition,
    lastInterestLevel: row.signals?.last_interest_level,
    referrer: row.signals?.referrer,
    facets: row.signals?.facets,
    transactions: row.signals?.transactions,
    productId: row.product_id,
    productLabel: row.product_label,
  };
}

function matchesAssignee(row: TeamLeadRow | TeamTaskRow, assignees: readonly string[]): boolean {
  return assignees.length === 0 || assignees.includes(row.assigned_to?.staff_profile_uuid ?? "");
}

export const TEAM_WORK_SCOPES = ["open", "all"] as const;
export type TeamWorkScope = (typeof TEAM_WORK_SCOPES)[number];

/** A team's work list as kept in the URL: Open / All, and every filter. */
export type TeamWorkUrlState = TeamWorkFilters & { scope: TeamWorkScope };

export const DEFAULT_TEAM_WORK_URL_STATE: TeamWorkUrlState = { ...DEFAULT_TEAM_WORK_FILTERS, scope: "open" };

const STATUS_VALUE = /^[a-z_]{1,40}$/;

/**
 * `/dashboard/team?team=<id>&section=work&work=all&member=<id>,<id>&reassigned=yes`.
 * Statuses are checked against the list's own options where they are shown.
 */
export const TEAM_WORK_URL_SCHEMA: UrlSchema<TeamWorkUrlState> = {
  ...LEAD_SIGNAL_URL_SCHEMA,
  ...LEAD_HISTORY_URL_SCHEMA,
  assignees: { key: "member", codec: listCodec(UUID_PATTERN) },
  officerCodes: { key: "officer", codec: staffCodeListCodec },
  status: { key: "status", codec: { parse: (raw) => (STATUS_VALUE.test(raw) ? raw : undefined), serialize: (v) => v } },
  progress: { key: "progress", codec: choiceCodec<string>(LEAD_PROGRESS_FILTER_VALUES) },
  taskType: { key: "type", codec: choiceCodec<string>(["all", "document_collection", "property_visit", "background_check"]) },
  search: { key: "q", codec: textCodec(100) },
  overdueOnly: { key: "overdue", codec: flagCodec() },
  scope: { key: "work", codec: choiceCodec(TEAM_WORK_SCOPES) },
};

export function isOverdueLead(row: TeamLeadRow, now: Date): boolean {
  const followUp = row.last_call?.follow_up_at;
  return OPEN_LEAD.has(row.status) && !!followUp && new Date(followUp).getTime() < now.getTime();
}

export function isOverdueTask(row: TeamTaskRow, now: Date): boolean {
  return OPEN_TASK.has(row.status) && !!row.due_at && new Date(row.due_at).getTime() < now.getTime();
}

export function filterTeamLeads(
  rows: readonly TeamLeadRow[],
  filters: TeamWorkFilters,
  now: Date,
): TeamLeadRow[] {
  return rows.filter(
    (row) =>
      matchesAssignee(row, filters.assignees) &&
      (filters.status === "all" || row.status === filters.status) &&
      matchesLeadProgress(row, filters.progress) &&
      matchesLeadHistory(
        { resubmitCount: row.resubmit_count, expiredAt: row.agent_expired_at, reassignCount: row.reassign_count },
        filters,
      ) &&
      matchesStaffCode(row.officer?.staff_code, filters.officerCodes) &&
      (matchesSearch(filters.search, row.name, row.mobile) ||
        matchesLeadRef(filters.search, row.lead_ref)) &&
      (!filters.overdueOnly || isOverdueLead(row, now)) &&
      matchesLeadSignals(teamSignalValues(row), filters),
  );
}

export function filterTeamTasks(
  rows: readonly TeamTaskRow[],
  filters: TeamWorkFilters,
  now: Date,
): TeamTaskRow[] {
  return rows.filter(
    (row) =>
      matchesAssignee(row, filters.assignees) &&
      (filters.status === "all" || row.status === filters.status) &&
      (filters.taskType === "all" || row.task_type === filters.taskType) &&
      matchesSearch(filters.search, row.lead_name, row.lead_mobile) &&
      (!filters.overdueOnly || isOverdueTask(row, now)) &&
      matchesLeadSignals(teamSignalValues(row), filters),
  );
}
