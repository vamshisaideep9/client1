// Round 6 S10b: the lead progress people see (Open, Under Process, Converted,
// Not Converted, and New / Assigned / Re-assigned / Re-submitted for a lead
// without a loan application). The API derives it (services/lead_progress.py);
// this module only names, colours and filters it. Pure, for unit tests.

import type { components } from "@contracts/generated/schema";

import type { StatusTone } from "./status-badge";

export type LeadProgress = components["schemas"]["TelecallerLeadRead"]["lead_progress"];

/** In the order a lead usually moves through them. */
export const LEAD_PROGRESS_VALUES = [
  "new",
  "assigned",
  "reassigned",
  "resubmitted",
  "open",
  "under_process",
  "converted",
  "not_converted",
] as const satisfies readonly LeadProgress[];

export const LEAD_PROGRESS_LABEL: Record<LeadProgress, string> = {
  new: "New",
  assigned: "Assigned",
  reassigned: "Re-assigned",
  resubmitted: "Re-submitted",
  open: "Open",
  under_process: "Under Process",
  converted: "Converted",
  not_converted: "Not Converted",
};

export const LEAD_PROGRESS_TONE: Record<LeadProgress, StatusTone> = {
  new: "neutral",
  assigned: "neutral",
  reassigned: "neutral",
  resubmitted: "neutral",
  open: "info",
  under_process: "warning",
  converted: "success",
  not_converted: "danger",
};

/** One short sentence per label, for the badge's tooltip and screen readers. */
export const LEAD_PROGRESS_HINT: Record<LeadProgress, string> = {
  new: "Waiting for a Telecaller.",
  assigned: "With a Telecaller, not called yet.",
  reassigned: "Moved to another Telecaller, not called since.",
  resubmitted: "Resubmitted by the Agent, not called since.",
  open: "Being worked; any loan application is new or being contacted.",
  under_process: "The loan application is with documents, the bank or disbursal.",
  converted: "The loan application is closed or the lead was converted.",
  not_converted: "The lead was closed without conversion, the loan was rejected, or the last decisive call was negative.",
};

export const NEEDS_REVIEW_LABEL = "Needs review";
export const NEEDS_REVIEW_HINT =
  "A negative call was logged after disbursal, loan closure or lead conversion.";

/** The filter's "needs review" choice (Team Manager, Admin and Agent lists; not Telecallers). */
export const NEEDS_REVIEW_FILTER = "needs_review";
export type LeadProgressFilter = "all" | LeadProgress | typeof NEEDS_REVIEW_FILTER;

export const LEAD_PROGRESS_FILTER_VALUES = ["all", ...LEAD_PROGRESS_VALUES, NEEDS_REVIEW_FILTER] as const;

export function isLeadProgress(value: unknown): value is LeadProgress {
  return typeof value === "string" && (LEAD_PROGRESS_VALUES as readonly string[]).includes(value);
}

/** The label, or null for a value this build does not know (an older or newer API). */
export function leadProgressLabel(value: string | null | undefined): string | null {
  return isLeadProgress(value) ? LEAD_PROGRESS_LABEL[value] : null;
}

export function leadProgressTone(value: string | null | undefined): StatusTone {
  return isLeadProgress(value) ? LEAD_PROGRESS_TONE[value] : "neutral";
}

/** Filter choices; `withNeedsReview` adds the review flag for managers, Admins and Agents. */
export function leadProgressFilterOptions(withNeedsReview: boolean): { value: string; label: string }[] {
  const options = LEAD_PROGRESS_VALUES.map((value) => ({ value, label: LEAD_PROGRESS_LABEL[value] }));
  return withNeedsReview ? [...options, { value: NEEDS_REVIEW_FILTER, label: NEEDS_REVIEW_LABEL }] : options;
}

export type LeadProgressRow = {
  lead_progress?: string | null;
  needs_review?: boolean | null;
};

export function matchesLeadProgress(row: LeadProgressRow, filter: string): boolean {
  if (filter === "all" || filter === "") return true;
  if (filter === NEEDS_REVIEW_FILTER) return row.needs_review === true;
  return row.lead_progress === filter;
}

/** The chip text for an active filter, or null when unfiltered or unknown. */
export function leadProgressFilterLabel(filter: string): string | null {
  if (filter === NEEDS_REVIEW_FILTER) return NEEDS_REVIEW_LABEL;
  return leadProgressLabel(filter);
}
