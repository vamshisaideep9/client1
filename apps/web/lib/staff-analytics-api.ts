// Personal analytics for Telecallers, Employees, Agents and Sub Admins.
// The server decides the role and scope from the session; the client chooses
// the period (a calendar range) and optional role filters. The business line
// is the dashboard's active line, sent as the X-Business-Line header.

import type { components, operations } from "@contracts/generated/schema";

import { apiRequest, type ApiResponse } from "@/lib/api/client";

type Schemas = components["schemas"];

export type StaffAnalytics = Schemas["StaffAnalyticsResponse"];
export type AnalyticsKpi = Schemas["AnalyticsKpi"];
export type AnalyticsTrend = Schemas["AnalyticsTrend"];
export type AnalyticsBreakdown = Schemas["AnalyticsBreakdown"];
export type AnalyticsFunnel = Schemas["AnalyticsFunnel"];
export type AnalyticsUnit = AnalyticsKpi["unit"];

// Legacy fixed periods, still accepted by the API (`?days=`).
export const ANALYTICS_RANGES = [7, 30, 90] as const;
export type AnalyticsRange = (typeof ANALYTICS_RANGES)[number];

export function getMyAnalytics(days: AnalyticsRange): Promise<ApiResponse<StaffAnalytics>> {
  return apiRequest<StaffAnalytics>(`/api/v1/me/analytics?days=${days}`);
}

type AnalyticsQuery = NonNullable<operations["my_analytics_api_v1_me_analytics_get"]["parameters"]["query"]>;
type FilterKey =
  | "call_status"
  | "interest"
  | "loan_status"
  | "lead_source"
  | "lead_status"
  | "task_type"
  | "loan_type_id"
  | "bank_id"
  | "deal_status"
  | "property_category"
  | "property_subtype"
  | "commission_status"
  | "amount_min"
  | "amount_max"
  | "content_type"
  | "content_status"
  | "placement"
  | "banner_type"
  | "discount_type";

/**
 * Optional role filters; the API rejects a filter that doesn't apply to the
 * caller's role or line, or one the Admin's field rules hide (CS-023). Amounts
 * are rupees as typed. Lead, product and status filters are lists (the
 * contract's repeatable parameters): values of one filter are alternatives.
 */
export type StaffAnalyticsFilterValues = {
  [K in FilterKey]?: K extends "amount_min" | "amount_max" ? string : NonNullable<AnalyticsQuery[K]>;
};

/** Adds each filter; a list becomes one repeated parameter per distinct value. */
export function appendAnalyticsFilters(params: URLSearchParams, filters: StaffAnalyticsFilterValues): void {
  for (const [key, value] of Object.entries(filters) as [string, string | readonly string[] | undefined][]) {
    if (Array.isArray(value)) {
      for (const item of new Set(value)) if (item) params.append(key, item);
    } else if (value) {
      params.set(key, String(value));
    }
  }
}

export function buildMyAnalyticsQuery(
  range: { dateFrom: string; dateTo: string },
  filters: StaffAnalyticsFilterValues = {},
): string {
  const params = new URLSearchParams({ date_from: range.dateFrom, date_to: range.dateTo });
  appendAnalyticsFilters(params, filters);
  return params.toString();
}

export function getMyAnalyticsForRange(
  range: { dateFrom: string; dateTo: string },
  filters: StaffAnalyticsFilterValues = {},
): Promise<ApiResponse<StaffAnalytics>> {
  return apiRequest<StaffAnalytics>(`/api/v1/me/analytics?${buildMyAnalyticsQuery(range, filters)}`);
}
