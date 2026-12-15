"use client";

import { useWorkspaceRead } from "@/lib/use-workspace-read";

import type { ApiResponse } from "@/lib/api/client";

import type { EligibilitySummary, IntakeAttemptList } from "./eligibility";

/**
 * The eligibility summary and the "Not accepted" attempts for one panel
 * (CS-024). The loaders are module-level API functions, so they are stable
 * across renders. A failure here never blocks the page's own list: each part
 * reports its own error.
 */
export function useEligibility(
  loadSummary: () => Promise<ApiResponse<EligibilitySummary>>,
  loadAttempts: () => Promise<ApiResponse<IntakeAttemptList>>,
) {
  const summary = useWorkspaceRead(loadSummary, [loadSummary]);
  const attempts = useWorkspaceRead(loadAttempts, [loadAttempts]);
  return {
    summary: summary.data, attempts: attempts.data?.attempts ?? [], total: attempts.data?.total ?? 0,
    loading: summary.status === "loading" || attempts.status === "loading",
    summaryError: summary.error, attemptsError: attempts.error,
    reload: () => Promise.all([summary.retry(), attempts.retry()]),
  };
}
