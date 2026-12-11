"use client";

import * as React from "react";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { ContextHelp } from "@/components/ui/context-help";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { apiRequest, type ApiValidationIssue } from "@/lib/api/client";
import { formatPaise } from "@/lib/format";
import { rupeesToPaise } from "@/lib/payroll";
import { ADVANCE_MONTH_CHOICES, advancePreview, monthText } from "./advance-request-math";
import { finance, message, selectClass, type FinanceSchema } from "./finance-client";

export type Eligibility = FinanceSchema["AdvanceEligibility"];
export type AdvanceRequest = FinanceSchema["AdvanceRequestRead"];
type Advance = FinanceSchema["SalaryAdvanceRead"];
type Field = "amount" | "months" | "reason";
export type RequestValues = Record<Field, string>;
export type RequestErrors = Partial<Record<Field | "form", string>>;

const BASE = "/api/v1/finance/me/advance-requests";
const SERVER_FIELDS: Record<string, Field> = {
  amount_paise: "amount",
  months: "months",
  reason: "reason",
};
export const REQUEST_STATUS: Record<AdvanceRequest["status"], string> = {
  pending: "Waiting for a decision",
  approved: "Approved",
  rejected: "Not approved",
  cancelled: "Withdrawn",
};
const ADVANCE_STATUS: Record<Advance["status"], string> = {
  scheduled: "Paid with the next payroll",
  recovering: "Paid · being recovered",
  recovered: "Recovered",
  cancelled: "Cancelled",
};

/** Field errors before sending; the API re-checks every rule. */
export function requestErrors(values: RequestValues, limitPaise: number): RequestErrors {
  const errors: RequestErrors = {};
  const amount = rupeesToPaise(values.amount);
  if (!values.amount.trim() || !amount) errors.amount = "Enter the amount in rupees.";
  else if (limitPaise && amount > limitPaise)
    errors.amount = `You can request up to ${formatPaise(limitPaise)}.`;
  if (!values.months) errors.months = "Choose how many months to pay it back.";
  if (!values.reason.trim()) errors.reason = "Tell your Account Manager what it is for.";
  return errors;
}

/** Each 422 issue under its input; anything else is a form message. */
export function serverErrors(issues: ApiValidationIssue[] | undefined, fallback: string) {
  const errors: RequestErrors = {};
  for (const issue of issues ?? []) {
    const field = SERVER_FIELDS[issue.field];
    if (field) errors[field] ??= issue.message;
    else errors.form ??= issue.message;
  }
  if (!Object.keys(errors).length) errors.form = fallback;
  return errors;
}

/** The error under an input, announced when it appears. */
function ErrorText({ id, children }: { id: string; children: string | undefined }) {
  if (!children) return null;
  return (
    <p id={id} role="alert" className="text-sm text-destructive">
      {children}
    </p>
  );
}

/** Marks a required input for sighted and screen-reader users. */
function Required() {
  return (
    <>
      <span aria-hidden="true"> *</span>
      <span className="sr-only"> (required)</span>
    </>
  );
}

function invalid(error: string | undefined, id: string) {
  return error
    ? { "aria-invalid": true as const, "aria-describedby": id }
    : { "aria-invalid": undefined, "aria-describedby": undefined };
}

/** The request form; disabled with the reason when the person cannot ask now. */
export function AdvanceRequestForm({
  eligibility,
  values,
  errors,
  busy,
  onChange,
  onSubmit,
}: {
  eligibility: Eligibility;
  values: RequestValues;
  errors: RequestErrors;
  busy: boolean;
  onChange: (field: Field, value: string) => void;
  onSubmit: (event: React.FormEvent<HTMLFormElement>) => void;
}) {
  const blocked = !eligibility.eligible;
  const amount = rupeesToPaise(values.amount) ?? 0;
  const months = Number(values.months);
  const preview =
    !blocked && amount > 0 && amount <= eligibility.limit_paise
      ? advancePreview(amount, months, eligibility.recovery_start_month)
      : "";
  return (
    <form noValidate onSubmit={onSubmit} className="grid gap-4" aria-label="Request an advance">
      {blocked ? (
        <p role="note" className="rounded-md border border-border bg-muted/40 px-3 py-2 text-sm">
          {eligibility.message}
        </p>
      ) : (
        <p className="text-sm">
          You can request up to <strong>{formatPaise(eligibility.limit_paise)}</strong>, one
          month&rsquo;s pay before deductions.
          {eligibility.paid_month && (
            <> If approved now, it is paid with the {monthText(eligibility.paid_month)} payroll.</>
          )}
        </p>
      )}
      <fieldset disabled={blocked || busy} className="grid gap-4 sm:grid-cols-2">
        <div className="grid gap-1">
          <label htmlFor="advance-amount" className="text-sm font-medium">
            Amount (₹)
            <Required />
          </label>
          <Input
            id="advance-amount"
            type="number"
            inputMode="decimal"
            min="1"
            step=".01"
            value={values.amount}
            onChange={(e) => onChange("amount", e.target.value)}
            {...invalid(errors.amount, "advance-amount-error")}
          />
          <ErrorText id="advance-amount-error">{errors.amount}</ErrorText>
        </div>
        <div className="grid gap-1">
          <label htmlFor="advance-months" className="text-sm font-medium">
            Pay back over
            <Required />
          </label>
          <select
            id="advance-months"
            className={selectClass}
            value={values.months}
            onChange={(e) => onChange("months", e.target.value)}
            {...invalid(errors.months, "advance-months-error")}
          >
            <option value="">Choose months</option>
            {ADVANCE_MONTH_CHOICES.map((n) => (
              <option key={n} value={n}>
                {n} {n === 1 ? "month" : "months"}
              </option>
            ))}
          </select>
          <ErrorText id="advance-months-error">{errors.months}</ErrorText>
        </div>
        <div className="grid gap-1 sm:col-span-2">
          <label htmlFor="advance-reason" className="text-sm font-medium">
            Reason
            <Required />
          </label>
          <Textarea
            id="advance-reason"
            maxLength={240}
            rows={2}
            value={values.reason}
            onChange={(e) => onChange("reason", e.target.value)}
            {...invalid(errors.reason, "advance-reason-error")}
          />
          <ErrorText id="advance-reason-error">{errors.reason}</ErrorText>
        </div>
      </fieldset>
      <p aria-live="polite" className="text-sm font-medium">
        {preview}
      </p>
      {errors.form && (
        <p role="alert" className="text-sm text-destructive">
          {errors.form}
        </p>
      )}
      <div>
        <Button type="submit" disabled={blocked || busy}>
          {busy ? "Sending…" : "Request advance"}
        </Button>
      </div>
    </form>
  );
}

function RequestItem({
  request,
  busy,
  onCancel,
}: {
  request: AdvanceRequest;
  busy: boolean;
  onCancel: (request: AdvanceRequest) => void;
}) {
  return (
    <li className="flex flex-wrap items-start justify-between gap-2 py-3">
      <div className="min-w-0 space-y-0.5">
        <p>
          <strong>{formatPaise(request.amount_paise)}</strong> over {request.months}{" "}
          {request.months === 1 ? "month" : "months"} · {formatPaise(request.installment_paise)} a
          month
        </p>
        <p className="text-sm">
          {REQUEST_STATUS[request.status]}
          {request.decided_by_name ? ` by ${request.decided_by_name}` : ""}
          {request.status === "approved" && request.paid_month && request.recovery_start_month
            ? ` · paid with the ${monthText(request.paid_month)} payroll, recovered from ${monthText(request.recovery_start_month)}`
            : ""}
        </p>
        <p className="break-words text-sm text-muted-foreground">{request.reason}</p>
        {request.decision_note && (
          <p className="break-words text-sm">Note: {request.decision_note}</p>
        )}
      </div>
      {request.status === "pending" && (
        <Button size="sm" variant="outline" disabled={busy} onClick={() => onCancel(request)}>
          Withdraw request
        </Button>
      )}
    </li>
  );
}

const EMPTY: RequestValues = { amount: "", months: "", reason: "" };

/** A staff member's advance requests and advances on their Payroll page. */
export function MyAdvanceRequests() {
  const [eligibility, setEligibility] = React.useState<Eligibility>();
  const [requests, setRequests] = React.useState<AdvanceRequest[]>([]);
  const [advances, setAdvances] = React.useState<Advance[]>([]);
  const [loadError, setLoadError] = React.useState("");
  const [values, setValues] = React.useState<RequestValues>(EMPTY);
  const [errors, setErrors] = React.useState<RequestErrors>({});
  const [busy, setBusy] = React.useState(false);
  const [feedback, setFeedback] = React.useState("");
  const [revision, reload] = React.useReducer((x: number) => x + 1, 0);
  const { confirm, confirmDialog } = useConfirm();
  React.useEffect(() => {
    let live = true;
    Promise.all([
      finance<Eligibility>("/me/advance-requests/eligibility"),
      finance<AdvanceRequest[]>("/me/advance-requests"),
      finance<Advance[]>("/me/advances"),
    ])
      .then(([nextEligibility, nextRequests, nextAdvances]) => {
        if (!live) return;
        setEligibility(nextEligibility);
        setRequests(nextRequests);
        setAdvances(nextAdvances);
        setLoadError("");
      })
      .catch((error) => {
        if (live) setLoadError(message(error));
      });
    return () => {
      live = false;
    };
  }, [revision]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!eligibility?.eligible) return;
    const found = requestErrors(values, eligibility.limit_paise);
    setErrors(found);
    setFeedback("");
    if (Object.keys(found).length) return;
    setBusy(true);
    const result = await apiRequest<AdvanceRequest>(BASE, {
      method: "POST",
      body: {
        amount_paise: rupeesToPaise(values.amount) ?? 0,
        months: Number(values.months),
        reason: values.reason.trim(),
      } satisfies FinanceSchema["AdvanceRequestInput"],
    });
    setBusy(false);
    if (!result.ok) {
      setErrors(serverErrors(result.issues, result.error));
      return;
    }
    setValues(EMPTY);
    setFeedback("Request sent. Your Account Manager will approve or reject it.");
    reload();
  }

  async function cancel(request: AdvanceRequest) {
    const ok = await confirm({
      title: "Withdraw this advance request?",
      description: `Your request for ${formatPaise(request.amount_paise)} will be withdrawn. You can ask again afterwards.`,
      confirmLabel: "Withdraw request",
      cancelLabel: "Keep request",
    });
    if (!ok) return;
    setBusy(true);
    const result = await apiRequest<AdvanceRequest>(`${BASE}/${request.id}/cancel`, {
      method: "POST",
    });
    setBusy(false);
    setFeedback(result.ok ? "Request withdrawn." : result.error);
    reload();
  }

  return (
    <DashboardPanel
      id="advance-requests"
      tabIndex={-1}
      title="Salary advance"
      description="Ask for part of your salary early. It is paid with a payroll and cut from your salary in equal monthly parts."
      action={
        <ContextHelp label="salary advances">
          You can ask for up to one month&rsquo;s pay and repay it over 1 to 12 months. Your
          Account Manager approves or rejects the request. You can have one request or advance open
          at a time.
        </ContextHelp>
      }
    >
      {loadError ? (
        <p role="alert">
          {loadError}{" "}
          <Button variant="outline" size="sm" onClick={reload}>
            Try again
          </Button>
        </p>
      ) : !eligibility ? (
        <p role="status">Loading your advance details…</p>
      ) : (
        <div className="grid gap-6">
          <AdvanceRequestForm
            eligibility={eligibility}
            values={values}
            errors={errors}
            busy={busy}
            onChange={(field, value) => {
              setValues((current) => ({ ...current, [field]: value }));
              setErrors((current) => ({ ...current, [field]: undefined, form: undefined }));
            }}
            onSubmit={(event) => void submit(event)}
          />
          {feedback && <p role="status">{feedback}</p>}
          <section aria-labelledby="advance-history-title" className="grid gap-2">
            <h3 id="advance-history-title" className="font-semibold">
              Your requests
            </h3>
            {requests.length ? (
              <ul className="divide-y" aria-label="Your advance requests">
                {requests.map((request) => (
                  <RequestItem
                    key={request.id}
                    request={request}
                    busy={busy}
                    onCancel={(row) => void cancel(row)}
                  />
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">You have not asked for an advance.</p>
            )}
          </section>
          {advances.length > 0 && (
            <section aria-labelledby="advance-balance-title" className="grid gap-2">
              <h3 id="advance-balance-title" className="font-semibold">
                Your advances
              </h3>
              <ul className="divide-y" aria-label="Your advances">
                {advances.map((advance) => (
                  <li key={advance.id} className="py-3 text-sm">
                    <p>
                      <strong>{formatPaise(advance.amount_paise)}</strong> ·{" "}
                      {ADVANCE_STATUS[advance.status]}
                    </p>
                    <p>
                      Paid {monthText(advance.paid_month)} · {formatPaise(advance.installment_paise)}{" "}
                      a month from {monthText(advance.recovery_start_month)} · still owed{" "}
                      {formatPaise(advance.outstanding_paise)}
                    </p>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}
      {confirmDialog}
    </DashboardPanel>
  );
}
