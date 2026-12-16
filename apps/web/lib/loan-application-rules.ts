// Client-side mirrors of the loan-application rules the API enforces. These
// only shape the dashboard; the API (and its partial unique index) remains the
// authority and answers a duplicate with 409.

import type { LoanApplication, LoanStatus } from "@/lib/loans";

// A Client may hold one active application per loan type. A disbursed loan
// counts as finished, alongside closed and rejected (client feedback round 5).
const FINISHED_STATUSES: ReadonlySet<LoanStatus> = new Set<LoanStatus>(["closed", "rejected", "disbursed"]);

// The API accepts new loan media on any application that is not closed or
// rejected, so a disbursed loan can still receive documents.
const MEDIA_CLOSED_STATUSES: ReadonlySet<LoanStatus> = new Set<LoanStatus>(["closed", "rejected"]);

function newestFirst(applications: readonly LoanApplication[]): LoanApplication[] {
  return [...applications].sort(
    (left, right) => right.openedOn.localeCompare(left.openedOn) || left.id.localeCompare(right.id),
  );
}

/** Whether the application still holds its loan type (not closed, rejected or disbursed). */
export function isLoanApplicationInProgress(status: LoanStatus): boolean {
  return !FINISHED_STATUSES.has(status);
}

/** The Client's newest in-progress application of this loan type, which blocks a new one. */
export function findInProgressApplicationOfType(
  applications: readonly LoanApplication[],
  loanTypeId: string,
): LoanApplication | null {
  return (
    newestFirst(applications).find(
      (application) => application.loanTypeId === loanTypeId && isLoanApplicationInProgress(application.status),
    ) ?? null
  );
}

/** Applications that accept new loan media, newest first. */
export function mediaTargetApplications(applications: readonly LoanApplication[]): LoanApplication[] {
  return newestFirst(applications).filter((application) => !MEDIA_CLOSED_STATUSES.has(application.status));
}

/** The chosen upload target when it is still open, else the newest open application. */
export function resolveMediaTarget(
  targets: readonly LoanApplication[],
  selectedId: string | null,
): LoanApplication | null {
  return targets.find((application) => application.id === selectedId) ?? targets[0] ?? null;
}
