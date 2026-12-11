// Pure helpers for the admin analytics & reporting UI (FR-16.1-16.3). Kept
// framework-free and side-effect-free so they can be unit tested directly
// (reports.test.ts) -- this app has no component tests, only pure-function
// ones, matching every other lib/*.test.ts file in this repo.

import { businessLineFilter } from "@/lib/business-line-filter";
import type { ReportBucket, SortDir } from "@/lib/reports-api";

const IST_OFFSET_MS = 5.5 * 60 * 60 * 1000;
const DAY_MS = 24 * 60 * 60 * 1000;

function pad(n: number, width: number): string {
  return String(n).padStart(width, "0");
}

function isoFromParts(y: number, m0: number, d: number): string {
  return `${pad(y, 4)}-${pad(m0 + 1, 2)}-${pad(d, 2)}`;
}

// India has no DST, so a fixed +5:30 shift is exact (not an approximation
// that could drift on a particular date the way real timezone-database
// lookups would for zones with seasonal offsets).
function toIstParts(date: Date): { y: number; m0: number; d: number; isoWeekday: number } {
  const shifted = new Date(date.getTime() + IST_OFFSET_MS);
  const weekday = shifted.getUTCDay(); // 0=Sun..6=Sat
  return {
    y: shifted.getUTCFullYear(),
    m0: shifted.getUTCMonth(),
    d: shifted.getUTCDate(),
    isoWeekday: weekday === 0 ? 7 : weekday, // 1=Mon..7=Sun
  };
}

/** The IST calendar date (YYYY-MM-DD) a UTC instant falls on. */
export function toIsoDateIST(date: Date): string {
  const { y, m0, d } = toIstParts(date);
  return isoFromParts(y, m0, d);
}

export type DatePreset = "this_week" | "this_month" | "last_30_days";

/** Resolves a preset to an inclusive [dateFrom, dateTo] pair, both IST
 * calendar dates, anchored on `now`. "This week" is ISO (Monday-start),
 * matching the backend's date_trunc('week', ...) bucketing. */
export function resolveDatePreset(preset: DatePreset, now: Date): { dateFrom: string; dateTo: string } {
  const { y, m0, d, isoWeekday } = toIstParts(now);
  const todayUtcMidnight = Date.UTC(y, m0, d);
  const dateTo = isoFromParts(y, m0, d);

  if (preset === "last_30_days") {
    const from = new Date(todayUtcMidnight - 29 * DAY_MS);
    return { dateFrom: isoFromParts(from.getUTCFullYear(), from.getUTCMonth(), from.getUTCDate()), dateTo };
  }
  if (preset === "this_month") {
    return { dateFrom: isoFromParts(y, m0, 1), dateTo };
  }
  const monday = new Date(todayUtcMidnight - (isoWeekday - 1) * DAY_MS);
  return {
    dateFrom: isoFromParts(monday.getUTCFullYear(), monday.getUTCMonth(), monday.getUTCDate()),
    dateTo,
  };
}

/** total=0 must render as an em dash, never "NaN%" or "0/0". */
export function formatConversionRate(total: number, converted: number): string {
  if (total <= 0) return "—";
  return `${Math.round((converted / total) * 1000) / 10}%`;
}

export type ReportLeadSource = "direct" | "agent" | "client";

/**
 * Optional narrowing for the leads/loans/deals reports (the agents report
 * ignores it). Categorical filters take several values: values of one filter
 * are alternatives, different filters must all match (sent as repeated query
 * parameters, e.g. `loan_status=sanctioned&loan_status=disbursed`).
 */
export type ReportDetailFilters = {
  telecallerProfileUuid?: string[];
  leadSource?: ReportLeadSource[];
  callStatus?: string[];
  interest?: string[];
  leadStatus?: string[];
  loanStatus?: string[];
  loanTypeId?: string[];
  bankId?: string[];
  dealStatus?: string[];
  propertyCity?: string;
  propertyCategory?: string[];
  propertySubtype?: string[];
  /** Rupees as typed: requested loan amount or quoted property price (CS-023). */
  amountMin?: string;
  amountMax?: string;
};

const DETAIL_PARAM: Record<keyof ReportDetailFilters, string> = {
  telecallerProfileUuid: "telecaller_profile_uuid",
  leadSource: "lead_source",
  callStatus: "call_status",
  interest: "interest",
  leadStatus: "lead_status",
  loanStatus: "loan_status",
  loanTypeId: "loan_type_id",
  bankId: "bank_id",
  dealStatus: "deal_status",
  propertyCity: "property_city",
  propertyCategory: "property_category",
  propertySubtype: "property_subtype",
  amountMin: "amount_min",
  amountMax: "amount_max",
};

/** The detail filters that take several values (every one but the city and the amounts). */
export const MULTI_DETAIL_KEYS = [
  "telecallerProfileUuid",
  "leadSource",
  "callStatus",
  "interest",
  "leadStatus",
  "loanStatus",
  "loanTypeId",
  "bankId",
  "dealStatus",
  "propertyCategory",
  "propertySubtype",
] as const satisfies readonly (keyof ReportDetailFilters)[];
export type MultiDetailKey = (typeof MULTI_DETAIL_KEYS)[number];

/** The API accepts at most this many values per filter. */
export const MAX_FILTER_VALUES = 50;

export function isMultiDetailKey(key: string): key is MultiDetailKey {
  return (MULTI_DETAIL_KEYS as readonly string[]).includes(key);
}

/** Detail keys that only exist on one line (the leads report offers both). */
export const LOAN_DETAIL_KEYS: readonly (keyof ReportDetailFilters)[] = ["loanStatus", "loanTypeId", "bankId"];
export const PROPERTY_DETAIL_KEYS: readonly (keyof ReportDetailFilters)[] = [
  "dealStatus",
  "propertyCity",
  "propertyCategory",
  "propertySubtype",
];

/** The detail filters that still apply after switching to `businessLine`. */
export function detailForLine(
  detail: ReportDetailFilters,
  businessLine: string | undefined,
): ReportDetailFilters {
  const dropped =
    businessLine === "loans" ? PROPERTY_DETAIL_KEYS : businessLine === "real_estate" ? LOAN_DETAIL_KEYS : [];
  return Object.fromEntries(
    Object.entries(detail).filter(([key]) => !dropped.includes(key as keyof ReportDetailFilters)),
  ) as ReportDetailFilters;
}

/** Rupees as typed ("1,50,000") to plain rupees ("150000"), or null. */
function plainRupees(value: string | undefined): string | null {
  const trimmed = (value ?? "").trim().replace(/,/g, "");
  if (!trimmed) return null;
  const rupees = Number(trimmed);
  return Number.isFinite(rupees) && rupees >= 0 ? String(rupees) : null;
}

/** Trimmed, distinct, non-blank values, at most MAX_FILTER_VALUES. */
export function cleanValues(values: readonly string[] | undefined): string[] {
  const out: string[] = [];
  for (const value of values ?? []) {
    const trimmed = value.trim();
    if (trimmed && !out.includes(trimmed)) out.push(trimmed);
  }
  return out.slice(0, MAX_FILTER_VALUES);
}

/** How many detail filters are set (a filter with several values counts once). */
export function activeDetailCount(detail: ReportDetailFilters | undefined): number {
  return Object.values(detail ?? {}).filter((value) =>
    Array.isArray(value) ? cleanValues(value).length > 0 : typeof value === "string" && value.trim() !== "",
  ).length;
}

export type ReportParamsInput = {
  dateFrom: string;
  dateTo: string;
  bucket?: ReportBucket;
  businessLine?: string;
  agentProfileUuids?: string[];
  detail?: ReportDetailFilters;
  sortBy?: string;
  sortDir?: SortDir;
  limit?: number;
  offset?: number;
};

export function buildReportParams(filters: ReportParamsInput): URLSearchParams {
  const params = new URLSearchParams();
  params.set("date_from", filters.dateFrom);
  params.set("date_to", filters.dateTo);
  if (filters.bucket) params.set("bucket", filters.bucket);
  // "all" and the old "both" mean every department: never sent (the API 422s).
  const businessLine = businessLineFilter(filters.businessLine);
  if (businessLine) params.set("business_line", businessLine);
  for (const id of filters.agentProfileUuids ?? []) params.append("agent_profile_uuid", id);
  for (const [key, value] of Object.entries(filters.detail ?? {}) as [
    keyof ReportDetailFilters,
    string | string[] | undefined,
  ][]) {
    if (key === "amountMin" || key === "amountMax") continue;
    if (Array.isArray(value)) {
      // One repeated parameter per value: the API reads them as alternatives.
      for (const item of cleanValues(value)) params.append(DETAIL_PARAM[key], item);
      continue;
    }
    const trimmed = value?.trim();
    if (trimmed) params.set(DETAIL_PARAM[key], trimmed);
  }
  // Amounts go as plain rupees; an inverted range is left out (the bar says so).
  const min = plainRupees(filters.detail?.amountMin);
  const max = plainRupees(filters.detail?.amountMax);
  if (!(min !== null && max !== null && Number(min) > Number(max))) {
    if (min !== null) params.set(DETAIL_PARAM.amountMin, min);
    if (max !== null) params.set(DETAIL_PARAM.amountMax, max);
  }
  if (filters.sortBy) params.set("sort_by", filters.sortBy);
  if (filters.sortDir) params.set("sort_dir", filters.sortDir);
  if (filters.limit !== undefined) params.set("limit", String(filters.limit));
  if (filters.offset !== undefined) params.set("offset", String(filters.offset));
  return params;
}

/** Clicking the currently-sorted column flips direction; clicking a new one
 * selects it, defaulting to descending (the useful default for every count
 * column this UI has -- "biggest first"). */
export function nextSort(
  current: { sortBy: string | undefined; sortDir: SortDir },
  column: string,
): { sortBy: string; sortDir: SortDir } {
  if (current.sortBy === column) {
    return { sortBy: column, sortDir: current.sortDir === "desc" ? "asc" : "desc" };
  }
  return { sortBy: column, sortDir: "desc" };
}
