"use client";

import { Badge } from "@/components/ui/badge";
import { DashboardPanel, type PanelHeadingLevel } from "@/features/dashboard/dashboard-ui";
import { RecordRefText } from "@/features/dashboard/record-ref";
import { FormAnswerSummary } from "@/features/loans/form-answer-summary";
import { LoanIntake } from "@/features/loans/loan-intake";
import { LoanSummary } from "@/features/loans/loan-summary";
import { LoanProgressForm } from "@/features/loans/loan-progress-form";
import type { ApiResponse } from "@/lib/api/client";
import { formatDate as formatDay, formatINR } from "@/lib/format";
import type {
  LoanApplicationProgressUpdate,
  LoanTxnCreate,
  TelecallerLoanApplication,
} from "@/lib/telecaller-api";

import { AddTxnDialog } from "./telecaller-add-txn-dialog";

const STATUS_LABEL: Record<string, string> = {
  new: "New",
  assigned: "Assigned",
  contacted: "Contacted",
  docs_collected: "Docs collected",
  submitted_to_bank: "Submitted to bank",
  under_review: "Under review",
  sanctioned: "Approved",
  agreement_collected: "Agreement collected",
  agreement_submitted_to_bank: "Agreement submitted to bank",
  disbursed: "Disbursed",
  closed: "Closed",
  rejected: "Rejected",
  on_hold: "On hold",
};

function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(`${iso}T00:00:00`);
  return Number.isNaN(d.getTime())
    ? "—"
    : d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

const FEE_OUTCOME_LABEL: Record<string, string> = {
  waived: "Fee waived",
  cashback: "Fee cashback",
  none: "No fee benefit",
};

function money(value: string | number | null | undefined): string {
  return value != null && value !== "" ? formatINR(Number(value)) : "—";
}

/** Recorded lending terms, read-only (a manager's view of the application). */
function ApplicationTerms({ application }: { application: TelecallerLoanApplication }) {
  const rows: { label: string; value: string }[] = [
    { label: "Approved amount", value: money(application.amount_sanctioned) },
    {
      label: "Interest rate",
      value: application.interest_rate != null ? `${Number(application.interest_rate)}%` : "—",
    },
    { label: "Processing fee", value: money(application.processing_fee) },
    {
      label: "Fee outcome",
      value: application.fee_outcome ? (FEE_OUTCOME_LABEL[application.fee_outcome] ?? "—") : "—",
    },
    { label: "Opened", value: formatDay(application.opened_at) },
    { label: "Closed", value: application.closed_at ? formatDay(application.closed_at) : "—" },
  ];
  return (
    <div className="space-y-3">
      <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
        {rows.map((row) => (
          <div key={row.label} className="min-w-0">
            <dt className="text-xs text-text-secondary">{row.label}</dt>
            <dd className="mt-0.5 tabular-nums text-text-primary">{row.value}</dd>
          </div>
        ))}
      </dl>
      {application.status_reason ? (
        <p className="whitespace-pre-line break-words text-sm text-text-secondary">
          <span className="font-medium text-text-primary">Reason: </span>
          {application.status_reason}
        </p>
      ) : null}
    </div>
  );
}

function TransactionHistory({ application }: { application: TelecallerLoanApplication }) {
  if (application.txns.length === 0) {
    return <p className="text-sm text-text-secondary">No transactions entered yet.</p>;
  }

  return (
    <>
      {/* Phones: one card per entry instead of a sideways-scrolling table. */}
      <ul className="space-y-2 sm:hidden">
        {application.txns.map((txn) => (
          <li key={txn.id} className="rounded-lg border border-border p-3">
            <div className="flex items-baseline justify-between gap-3">
              <span className="min-w-0 break-words font-medium text-text-primary">
                {txn.bank_name ?? "Not recorded"}
              </span>
              <span className="shrink-0 text-xs text-text-secondary">{formatDate(txn.txn_date)}</span>
            </div>
            <dl className="mt-2 grid grid-cols-2 gap-2 text-sm">
              <div>
                <dt className="text-xs text-text-secondary">Amount</dt>
                <dd className="tabular-nums text-text-primary">
                  {txn.amount != null ? formatINR(Number(txn.amount)) : "—"}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-text-secondary">Interest</dt>
                <dd className="tabular-nums text-text-primary">
                  {txn.interest_rate != null ? `${Number(txn.interest_rate)}%` : "—"}
                </dd>
              </div>
            </dl>
          </li>
        ))}
      </ul>
      <div className="hidden overflow-x-auto rounded-lg border border-border sm:block">
        <table className="w-full text-left text-sm">
          <thead className="bg-muted/50 text-xs uppercase tracking-wide text-text-secondary">
            <tr>
              <th scope="col" className="px-3 py-2.5 font-medium">Bank</th>
              <th scope="col" className="px-3 py-2.5 font-medium">Amount</th>
              <th scope="col" className="px-3 py-2.5 font-medium">Interest</th>
              <th scope="col" className="px-3 py-2.5 font-medium">Date</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {application.txns.map((txn) => (
              <tr key={txn.id}>
                <td className="px-3 py-3 font-medium text-text-primary">
                  {txn.bank_name ?? "Not recorded"}
                </td>
                <td className="px-3 py-3 tabular-nums text-text-primary">
                  {txn.amount != null ? formatINR(Number(txn.amount)) : "—"}
                </td>
                <td className="px-3 py-3 tabular-nums text-text-primary">
                  {txn.interest_rate != null ? `${Number(txn.interest_rate)}%` : "—"}
                </td>
                <td className="px-3 py-3 text-text-secondary">{formatDate(txn.txn_date)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function TelecallerLoanAppsSection({
  applications,
  intakeOpen = false,
  readOnly = false,
  onAddTxn,
  onUpdateApp,
  description,
  showTerms = false,
  headingLevel = 2,
}: {
  applications: TelecallerLoanApplication[];
  intakeOpen?: boolean;
  /** The lead is closed (or a manager is viewing): show the record, offer no progress or new entries. */
  readOnly?: boolean;
  /** Needed unless read-only. */
  onAddTxn?: (applicationId: string, payload: LoanTxnCreate) => Promise<ApiResponse<unknown>>;
  /** Needed unless read-only. */
  onUpdateApp?: (
    applicationId: string,
    payload: LoanApplicationProgressUpdate,
  ) => Promise<ApiResponse<unknown>>;
  /** Replaces the panel description (a manager's read-only view). */
  description?: string;
  /** Show the recorded lending terms as read-only values. */
  showTerms?: boolean;
  headingLevel?: PanelHeadingLevel;
}) {
  const Sub = `h${headingLevel + 1}` as "h3" | "h4" | "h5";
  if (applications.length === 0) {
    return (
      <DashboardPanel
        headingLevel={headingLevel}
        title="Loan application"
        description="Application details and financial progress will appear here."
      >
        <p className="text-sm text-text-secondary">No loan application on this lead yet.</p>
      </DashboardPanel>
    );
  }

  return (
    <DashboardPanel
      headingLevel={headingLevel}
      title={applications.length === 1 ? "Loan application" : "Loan applications"}
      description={
        description ??
        (readOnly
          ? "Application details and transaction history. This lead is closed."
          : "Review the application, update its progress, and record complete transaction history.")
      }
    >
      <div className="space-y-6">
        {applications.map((application) => (
          <article key={application.id} className="overflow-hidden rounded-xl border border-border">
            <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-muted/25 px-4 py-3.5 sm:px-5">
              <div>
                <Sub className="font-semibold text-text-primary">{application.loan_type_name}</Sub>
                <RecordRefText value={application.application_ref} className="block" />
                <p className="mt-0.5 text-sm text-text-secondary">
                  {application.bank_name ?? "Bank not assigned"}
                  {application.amount_requested
                    ? ` · ${formatINR(Number(application.amount_requested))} requested`
                    : ""}
                </p>
              </div>
              <Badge variant="secondary">
                {STATUS_LABEL[application.status] ?? application.status}
              </Badge>
            </header>

            <div className="space-y-6 p-4 sm:p-5">
              {application.form_schema_snapshot && application.form_answers ? (
                <details className="group rounded-xl border border-border bg-muted/15">
                  <summary className="cursor-pointer list-none px-4 py-3 text-sm font-medium text-text-primary outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring">
                    <span className="inline-flex items-center gap-2">
                      <span aria-hidden="true" className="text-text-secondary transition-transform group-open:rotate-90">›</span>
                      View submitted application details
                    </span>
                  </summary>
                  <div className="border-t border-border p-3">
                    <FormAnswerSummary
                      schema={application.form_schema_snapshot}
                      answers={application.form_answers}
                    />
                  </div>
                </details>
              ) : null}

              <LoanIntake key={application.id} details={application.details} requested={application.amount_requested}
                save={intakeOpen && !readOnly && onUpdateApp && application.amount_requested !== undefined &&
                  ["new","assigned","contacted"].includes(application.status)
                  ? payload => onUpdateApp(application.id, payload) : undefined} />
              <LoanSummary details={application.details} />

              {showTerms ? (
                <section aria-labelledby={`terms-heading-${application.id}`} className="space-y-3">
                  <Sub id={`terms-heading-${application.id}`} className="text-sm font-semibold text-text-primary">
                    Terms
                  </Sub>
                  <ApplicationTerms application={application} />
                </section>
              ) : null}

              {readOnly || !onUpdateApp ? null : (
                <section aria-labelledby={`progress-heading-${application.id}`} className="space-y-3">
                  <div>
                    <Sub id={`progress-heading-${application.id}`} className="text-sm font-semibold text-text-primary">
                      Application progress
                    </Sub>
                    <p className="mt-0.5 text-xs leading-5 text-text-secondary">
                      Move the application forward or record approved lending terms.
                    </p>
                  </div>
                  <LoanProgressForm
                    key={application.id + application.status}
                    application={{
                      details: application.details,
                      product: application.loan_type_name,
                      bankName: application.bank_name,
                      id: application.id,
                      loan_type_id: application.loan_type_id,
                      status: application.status,
                      status_reason: application.status_reason ?? null,
                      amount_sanctioned: application.amount_sanctioned ?? null,
                      bank_id: application.bank_id ?? null,
                      interest_rate: application.interest_rate ?? null,
                      processing_fee: application.processing_fee ?? null,
                      fee_outcome: application.fee_outcome ?? null,
                      closed_at: application.closed_at ?? null,
                    }}
                    onUpdate={onUpdateApp}
                  />
                </section>
              )}

              <section aria-labelledby={`history-heading-${application.id}`} className="space-y-3 border-t border-border pt-5">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <Sub id={`history-heading-${application.id}`} className="text-sm font-semibold text-text-primary">
                      Transaction history
                    </Sub>
                    <p className="mt-0.5 text-xs leading-5 text-text-secondary">
                      Immutable snapshots entered by the assigned Telecaller.
                    </p>
                  </div>
                  {readOnly || !onAddTxn ? null : (
                    <AddTxnDialog
                      applicationId={application.id}
                      loanTypeName={application.loan_type_name}
                      defaultBankName={application.bank_name}
                      onAdd={onAddTxn}
                    />
                  )}
                </div>
                <TransactionHistory application={application} />
              </section>
            </div>
          </article>
        ))}
      </div>
    </DashboardPanel>
  );
}
