// URL state for the Admin Analytics page. The active tab, each report tab's
// filters, sort and page, and the attendance month live in the query string
// so switching tabs, reloading and coming Back restore exactly what was on
// screen. Each report tab writes under its own prefix ("leads.from",
// "loans.status", ...), so the tabs keep separate filters side by side, and
// only values that differ from the defaults are written. Filters with several
// values are comma-separated ("leads.loan=sanctioned,disbursed"); an older
// single-value link ("leads.loan=sanctioned") reads as a one-value list.

import {
  parseAsArrayOf,
  parseAsInteger,
  parseAsString,
  parseAsStringLiteral,
  type UrlKeys,
  type Values,
} from "nuqs";

import { istDay, previousMonth } from "@/features/attendance/attendance-display";
import {
  DEAL_STATUS_LABEL,
  PROPERTY_CATEGORY_LABEL,
  PROPERTY_SUBTYPE_LABEL,
} from "@/features/dashboard/product-filter-options";
import { INTEREST_LABEL, LOAN_STATUS_LABEL, REFERRER_SOURCE_LABEL } from "@/features/telecaller/lead-signal-filters";
import { DISPOSITION_LABEL, STATUS_LABEL } from "@/features/telecaller/telecaller-lead-status";
import { businessLineFilter } from "@/lib/business-line-filter";
import {
  MAX_FILTER_VALUES,
  MULTI_DETAIL_KEYS,
  isMultiDetailKey,
  resolveDatePreset,
  type MultiDetailKey,
  type ReportDetailFilters,
} from "@/lib/reports";
import type { ReportKind, SortDir } from "@/lib/reports-api";

import type { ReportFilterValue } from "./report-filter-bar";

/** Every report opens on this month, weekly, every department, no other filter. */
export function defaultReportFilters(now = new Date()): ReportFilterValue {
  const { dateFrom, dateTo } = resolveDatePreset("this_month", now);
  return { dateFrom, dateTo, bucket: "week", businessLine: undefined, agentProfileUuids: [], detail: {} };
}

export const REPORT_KINDS = ["leads", "loans", "deals", "agents"] as const satisfies readonly ReportKind[];
export const ANALYTICS_TABS = [...REPORT_KINDS, "attendance"] as const;
export type AnalyticsTab = (typeof ANALYTICS_TABS)[number];

export const TAB_QUERY_KEY = "tab";
export const ATTENDANCE_MONTH_QUERY_KEY = "attendance.month";
/** Every URL update replaces the current history entry, so Back leaves the page rather than stepping through filters. */
export const ANALYTICS_URL_OPTIONS = { history: "replace" } as const;

export const tabParser = parseAsStringLiteral(ANALYTICS_TABS).withDefault("leads").withOptions(ANALYTICS_URL_OPTIONS);

type DetailKey = keyof ReportDetailFilters;

// Short, readable URL names for each detail filter.
const DETAIL_URL_NAME: Record<DetailKey, string> = {
  telecallerProfileUuid: "telecaller",
  leadSource: "source",
  callStatus: "call",
  interest: "interest",
  leadStatus: "status",
  loanStatus: "loan",
  loanTypeId: "product",
  bankId: "bank",
  dealStatus: "deal",
  propertyCity: "city",
  propertyCategory: "category",
  propertySubtype: "type",
  amountMin: "min",
  amountMax: "max",
};
const DETAIL_KEYS = Object.keys(DETAIL_URL_NAME) as DetailKey[];

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const isUuid = (value: string) => UUID.test(value);
const oneOf = (labels: Readonly<Record<string, string>>) => (value: string) => Object.hasOwn(labels, value);

/** What each multi-value filter may hold; anything else in a link is dropped, never sent. */
const VALID_DETAIL_VALUE: Record<MultiDetailKey, (value: string) => boolean> = {
  telecallerProfileUuid: isUuid,
  leadSource: oneOf(REFERRER_SOURCE_LABEL),
  callStatus: oneOf(DISPOSITION_LABEL),
  interest: oneOf(INTEREST_LABEL),
  leadStatus: oneOf(STATUS_LABEL),
  loanStatus: oneOf(LOAN_STATUS_LABEL),
  loanTypeId: isUuid,
  bankId: isUuid,
  dealStatus: oneOf(DEAL_STATUS_LABEL),
  propertyCategory: oneOf(PROPERTY_CATEGORY_LABEL),
  propertySubtype: oneOf(PROPERTY_SUBTYPE_LABEL),
};

/** The valid, distinct values of one multi-value filter from the URL (at most 50). */
export function detailValuesFromQuery(key: MultiDetailKey, values: readonly string[] | null | undefined): string[] {
  const out: string[] = [];
  for (const raw of values ?? []) {
    const value = raw.trim();
    if (value && VALID_DETAIL_VALUE[key](value) && !out.includes(value)) out.push(value);
  }
  return out.slice(0, MAX_FILTER_VALUES);
}

const multi = parseAsArrayOf(parseAsString);

export const REPORT_QUERY_PARSERS = {
  from: parseAsString,
  to: parseAsString,
  bucket: parseAsStringLiteral(["week", "month"] as const),
  line: parseAsStringLiteral(["loans", "real_estate"] as const),
  agents: parseAsArrayOf(parseAsString),
  sort: parseAsString,
  dir: parseAsStringLiteral(["asc", "desc"] as const),
  page: parseAsInteger,
  telecallerProfileUuid: multi,
  leadSource: multi,
  callStatus: multi,
  interest: multi,
  leadStatus: multi,
  loanStatus: multi,
  loanTypeId: multi,
  bankId: multi,
  dealStatus: multi,
  propertyCity: parseAsString,
  propertyCategory: multi,
  propertySubtype: multi,
  amountMin: parseAsString,
  amountMax: parseAsString,
};

export type ReportQuery = Values<typeof REPORT_QUERY_PARSERS>;
type QueryKey = keyof typeof REPORT_QUERY_PARSERS;

function urlKeysFor(kind: ReportKind): UrlKeys<typeof REPORT_QUERY_PARSERS> {
  const names: Record<QueryKey, string> = {
    from: "from",
    to: "to",
    bucket: "bucket",
    line: "line",
    agents: "agents",
    sort: "sort",
    dir: "dir",
    page: "page",
    ...DETAIL_URL_NAME,
  };
  return Object.fromEntries(Object.entries(names).map(([key, name]) => [key, `${kind}.${name}`])) as UrlKeys<
    typeof REPORT_QUERY_PARSERS
  >;
}

/** The URL key of each report query value, e.g. leads.from, deals.city. Stable per kind. */
export const REPORT_URL_KEYS: Record<ReportKind, UrlKeys<typeof REPORT_QUERY_PARSERS>> = {
  leads: urlKeysFor("leads"),
  loans: urlKeysFor("loans"),
  deals: urlKeysFor("deals"),
  agents: urlKeysFor("agents"),
};

/** One report tab's filters plus its table sort and (1-based) page. */
export type ReportView = {
  filters: ReportFilterValue;
  sortBy: string | undefined;
  sortDir: SortDir;
  page: number;
};

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
const SORT_COLUMN = /^[a-z_]{1,40}$/;
const MAX_TEXT = 120;
const MAX_AGENTS = 100;
const MAX_PAGE = 10_000;

function isIsoDate(value: string | null | undefined): value is string {
  if (!value || !ISO_DATE.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

function text(value: string | null | undefined): string | undefined {
  const trimmed = value?.trim();
  return trimmed && trimmed.length <= MAX_TEXT ? trimmed : undefined;
}

/**
 * Reads one report tab from its URL values. Anything malformed (a hand-edited
 * or stale link) falls back to the default rather than reaching the API;
 * "both" or "all" as a department means every department.
 */
export function reportViewFromQuery(
  kind: ReportKind,
  query: Partial<ReportQuery>,
  defaults: ReportFilterValue,
): ReportView {
  let dateFrom = isIsoDate(query.from) ? query.from : defaults.dateFrom;
  let dateTo = isIsoDate(query.to) ? query.to : defaults.dateTo;
  if (dateFrom > dateTo) {
    dateFrom = defaults.dateFrom;
    dateTo = defaults.dateTo;
  }

  const agentProfileUuids = [...new Set((query.agents ?? []).filter((id) => UUID.test(id)))].slice(0, MAX_AGENTS);

  const detail: ReportDetailFilters = {};
  // The Agents report has no per-report filters.
  if (kind !== "agents") {
    for (const key of MULTI_DETAIL_KEYS) {
      const values = detailValuesFromQuery(key, query[key]);
      if (values.length > 0) (detail as Record<MultiDetailKey, string[]>)[key] = values;
    }
    for (const key of ["propertyCity", "amountMin", "amountMax"] as const) {
      const value = text(query[key]);
      if (value !== undefined) detail[key] = value;
    }
  }

  const sortBy = query.sort && SORT_COLUMN.test(query.sort) ? query.sort : undefined;
  const page = query.page && Number.isInteger(query.page) && query.page > 1 ? Math.min(query.page, MAX_PAGE) : 1;

  return {
    filters: {
      dateFrom,
      dateTo,
      bucket: query.bucket === "month" ? "month" : defaults.bucket,
      businessLine: businessLineFilter(query.line),
      agentProfileUuids,
      detail,
    },
    sortBy,
    sortDir: sortBy && query.dir === "asc" ? "asc" : "desc",
    page,
  };
}

/** The URL values for one report tab: null (left out of the URL) wherever the default applies. */
export function reportViewToQuery(view: ReportView, defaults: ReportFilterValue): ReportQuery {
  const { filters } = view;
  const query: ReportQuery = {
    from: filters.dateFrom !== defaults.dateFrom ? filters.dateFrom : null,
    to: filters.dateTo !== defaults.dateTo ? filters.dateTo : null,
    bucket: filters.bucket !== defaults.bucket ? filters.bucket : null,
    line: businessLineFilter(filters.businessLine) ?? null,
    agents: filters.agentProfileUuids.length > 0 ? filters.agentProfileUuids : null,
    sort: view.sortBy ?? null,
    dir: view.sortBy && view.sortDir === "asc" ? "asc" : null,
    page: view.page > 1 ? view.page : null,
    telecallerProfileUuid: null,
    leadSource: null,
    callStatus: null,
    interest: null,
    leadStatus: null,
    loanStatus: null,
    loanTypeId: null,
    bankId: null,
    dealStatus: null,
    propertyCity: null,
    propertyCategory: null,
    propertySubtype: null,
    amountMin: null,
    amountMax: null,
  };
  for (const key of DETAIL_KEYS) {
    const value = filters.detail[key];
    if (isMultiDetailKey(key)) {
      const values = detailValuesFromQuery(key, value as string[] | undefined);
      if (values.length > 0) (query as Record<MultiDetailKey, string[] | null>)[key] = values;
      continue;
    }
    const trimmed = (value as string | undefined)?.trim();
    if (trimmed) (query as Record<"propertyCity" | "amountMin" | "amountMax", string | null>)[key] = trimmed;
  }
  return query;
}

const MONTH = /^\d{4}-(0[1-9]|1[0-2])$/;

/** The attendance month from the URL, or last month when it is missing, malformed or outside 2000-01..this month. */
export function attendanceMonthFromQuery(value: string | null | undefined, now = new Date()): string {
  const fallback = previousMonth(now);
  if (!value || !MONTH.test(value)) return fallback;
  const current = istDay(now).slice(0, 7);
  return value >= "2000-01" && value <= current ? value : fallback;
}
