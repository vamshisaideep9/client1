import { buildReportParams, type ReportDetailFilters } from "@/lib/reports";
import {
  getReport,
  type AgentsReportResponse,
  type DealsReportResponse,
  type LeadsReportResponse,
  type LoansReportResponse,
  type ReportBucket,
  type ReportBusinessLine,
  type ReportFilters,
  type ReportKind,
  type SortDir,
} from "@/lib/reports-api";

import { useReportRequest } from "./report-cache";

export const REPORT_PAGE_SIZE = 25;

export type ReportResponse =
  | LeadsReportResponse
  | LoansReportResponse
  | DealsReportResponse
  | AgentsReportResponse;

export type ReportFilterInput = {
  dateFrom: string;
  dateTo: string;
  bucket?: ReportBucket;
  businessLine?: ReportBusinessLine;
  agentProfileUuids?: string[];
  detail?: ReportDetailFilters;
};

/** The table's sort and page, held by the caller (in the URL) so a tab switch keeps them. */
export type ReportTableView = {
  sortBy: string | undefined;
  sortDir: SortDir;
  offset: number;
};

/** The cache key of a report read: its kind plus the exact query string sent. */
export function reportRequestKey(kind: ReportKind, request: ReportFilters): string {
  return `${kind}?${buildReportParams(request).toString()}`;
}

// One generic hook parameterized by report kind rather than four
// near-duplicates (leads/loans/deals/agents share the same
// loading/sort/paginate shape), with server-side sort + offset pagination
// since FR-16.3 requires sorting over the FULL filtered set, not just the
// loaded page. The caller owns sort and page and resets the page itself when
// a filter or the sort changes, so one change is one request.
export function useReport(kind: ReportKind, filters: ReportFilterInput, view: ReportTableView) {
  const request: ReportFilters = {
    dateFrom: filters.dateFrom,
    dateTo: filters.dateTo,
    bucket: filters.bucket,
    businessLine: filters.businessLine,
    agentProfileUuids: filters.agentProfileUuids,
    detail: filters.detail,
    sortBy: view.sortBy,
    sortDir: view.sortDir,
    limit: REPORT_PAGE_SIZE,
    offset: view.offset,
  };
  const { data, current, loading, error, reload } = useReportRequest<ReportResponse>(
    reportRequestKey(kind, request),
    () => getReport(kind, request),
  );
  const total = data?.total ?? 0;

  return {
    data,
    /** True once `data` answers exactly this filter, sort and page. */
    current,
    rows: data?.rows ?? [],
    summary: data?.summary ?? null,
    total,
    loading,
    error,
    reload,
    pageSize: REPORT_PAGE_SIZE,
    hasNextPage: view.offset + REPORT_PAGE_SIZE < total,
    hasPrevPage: view.offset > 0,
  };
}
