import { getReport, type ReportFilters, type ReportKind } from "@/lib/reports-api";

import { useReportRequest } from "./report-cache";
import { reportRequestKey, type ReportFilterInput, type ReportResponse } from "./use-report";

// The API caps a report page at 500 rows. Journey charts read every bucket
// of the filtered period in time order; the Agents chart only needs the top
// ten by leads (the summary and line totals cover everyone).
export const CHART_LIMIT = 500;
export const TOP_AGENTS = 10;

/**
 * A second, chart-only read of the same report. It shares the table's
 * filters but not its sort or page, so the chart always shows the whole
 * filtered period. Reads already made on this page are reused (see
 * useReportRequest), so switching back to a tab does not flash the charts.
 */
export function useReportChart(kind: ReportKind, filters: ReportFilterInput) {
  const agents = kind === "agents";
  const request: ReportFilters = {
    dateFrom: filters.dateFrom,
    dateTo: filters.dateTo,
    bucket: filters.bucket,
    businessLine: filters.businessLine,
    agentProfileUuids: filters.agentProfileUuids,
    detail: filters.detail,
    sortBy: agents ? "leads_total" : "bucket_start",
    sortDir: agents ? "desc" : "asc",
    limit: agents ? TOP_AGENTS : CHART_LIMIT,
    offset: 0,
  };
  const { data, loading, error, reload } = useReportRequest<ReportResponse>(
    reportRequestKey(kind, request),
    () => getReport(kind, request),
  );
  return { data, loading, error, reload };
}
