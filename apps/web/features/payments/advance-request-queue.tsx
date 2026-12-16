"use client";

import * as React from "react";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { ContextHelp } from "@/components/ui/context-help";
import { Input } from "@/components/ui/input";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { formatPaise } from "@/lib/format";
import { monthText } from "./advance-request-math";
import { finance, message, type FinanceSchema, type Line } from "./finance-client";
import { REQUEST_STATUS, type AdvanceRequest } from "./my-advance-requests";

type Decision = FinanceSchema["AdvanceRequestDecision"];

/** Today’s limit (one month’s pay) still covers the amount. */
export function withinLimitNow(request: AdvanceRequest): boolean {
  return request.limit_now_paise != null && request.amount_paise <= request.limit_now_paise;
}

/** A rejection needs a note; an approval may carry one. */
export function canDecide(note: string, approve: boolean): boolean {
  return approve || note.trim().length > 0;
}

/** The approve / reject controls for one pending request. */
export function DecisionControls({
  request,
  note,
  busy,
  approvable = true,
  onNote,
  onDecide,
}: {
  request: AdvanceRequest;
  note: string;
  busy: boolean;
  /** False when today's limit no longer covers the amount (the API refuses too). */
  approvable?: boolean;
  onNote: (note: string) => void;
  onDecide: (approve: boolean) => void;
}) {
  if (request.mine)
    return (
      <p className="text-sm text-muted-foreground">
        This is your own request. Another Account Manager or an Admin decides it.
      </p>
    );
  const noteId = `advance-note-${request.id}`;
  return (
    <div className="flex flex-wrap items-end gap-2">
      <div className="grid gap-1 text-sm">
        <label htmlFor={noteId}>Note (required to reject)</label>
        <Input
          id={noteId}
          maxLength={240}
          value={note}
          onChange={(e) => onNote(e.target.value)}
          className="min-w-56"
        />
      </div>
      <Button
        size="sm"
        disabled={busy || !approvable || !canDecide(note, true)}
        onClick={() => onDecide(true)}
      >
        Approve
      </Button>
      <Button
        size="sm"
        variant="outline"
        disabled={busy || !canDecide(note, false)}
        onClick={() => onDecide(false)}
      >
        Reject
      </Button>
    </div>
  );
}

/** One pending request: who, how much, over how long, why, and the limits. */
export function PendingRequest({
  request,
  children,
}: {
  request: AdvanceRequest;
  children: React.ReactNode;
}) {
  const overNow = !withinLimitNow(request);
  return (
    <li className="space-y-2 py-3">
      <p>
        <strong>{request.name}</strong> · {request.staff_code}
      </p>
      <p className="text-sm">
        {formatPaise(request.amount_paise)} over {request.months}{" "}
        {request.months === 1 ? "month" : "months"} · {formatPaise(request.installment_paise)} a
        month · asked {new Date(request.created_at).toLocaleDateString("en-IN")}
      </p>
      <p className="break-words text-sm">{request.reason}</p>
      <p className="text-sm text-muted-foreground">
        Limit when asked {formatPaise(request.limit_paise)} · limit today{" "}
        {request.limit_now_paise == null ? "no salary set" : formatPaise(request.limit_now_paise)}
      </p>
      {overNow && (
        <p role="note" className="text-sm text-destructive">
          Today&rsquo;s limit does not cover this amount, so it cannot be approved. Reject it
          with a note.
        </p>
      )}
      {children}
    </li>
  );
}

/**
 * Account Manager queue for staff salary advance requests (round 5, item 1).
 * Approval pays the advance with the next open payroll and recovers it from
 * the month after; the API picks the months and re-checks every rule.
 */
export function AdvanceRequestsPanel({ line, onChanged }: { line: Line; onChanged: () => void }) {
  const [rows, setRows] = React.useState<AdvanceRequest[]>();
  const [notes, setNotes] = React.useState<Record<string, string>>({});
  const [busy, setBusy] = React.useState(false);
  const [feedback, setFeedback] = React.useState("");
  const [loadError, setLoadError] = React.useState("");
  const [revision, reload] = React.useReducer((x: number) => x + 1, 0);
  const { confirm, confirmDialog } = useConfirm();
  React.useEffect(() => {
    let live = true;
    finance<AdvanceRequest[]>("/advance-requests?line=" + line)
      .then((data) => {
        if (!live) return;
        setRows(data);
        setLoadError("");
      })
      .catch((error) => {
        if (live) setLoadError(message(error));
      });
    return () => {
      live = false;
    };
  }, [line, revision]);

  async function decide(request: AdvanceRequest, approve: boolean) {
    const note = (notes[request.id] ?? "").trim();
    const ok = await confirm(
      approve
        ? {
            title: `Approve ${formatPaise(request.amount_paise)} for ${request.name}?`,
            description: `It is paid with the next open payroll and ${formatPaise(request.installment_paise)} is cut from their salary each month from the month after.`,
            confirmLabel: "Approve advance",
          }
        : {
            title: `Reject the advance request from ${request.name}?`,
            description: "They see your note on their Payroll page.",
            confirmLabel: "Reject request",
            destructive: true,
          },
    );
    if (!ok) return;
    setBusy(true);
    try {
      const body: Decision = { approve, note };
      const result = await finance<AdvanceRequest>(`/advance-requests/${request.id}/decision`, {
        method: "POST",
        body,
      });
      setFeedback(
        result.status === "approved" && result.paid_month && result.recovery_start_month
          ? `Approved. Paid with the ${monthText(result.paid_month)} payroll; recovery starts ${monthText(result.recovery_start_month)}.`
          : "Request rejected.",
      );
      setNotes((current) => ({ ...current, [request.id]: "" }));
      onChanged();
    } catch (error) {
      setFeedback(message(error));
    } finally {
      setBusy(false);
      reload();
    }
  }

  const pending = rows?.filter((row) => row.status === "pending") ?? [];
  const decided = rows?.filter((row) => row.status !== "pending") ?? [];
  return (
    <DashboardPanel
      id="advance-requests"
      tabIndex={-1}
      title="Advance requests"
      description="Staff ask for up to one month’s pay, repaid over 1 to 12 months. Approved advances are paid with the next open payroll and recovered from the month after."
      action={
        <ContextHelp label="advance requests">
          Check the amount, the payback period and the reason. Approve or reject it; a rejection
          needs a note. You cannot decide your own request.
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
      ) : !rows ? (
        <p role="status">Loading advance requests…</p>
      ) : !rows.length ? (
        <p>No advance requests in this department.</p>
      ) : null}
      {pending.length > 0 && (
        <ul className="divide-y" aria-label="Pending advance requests">
          {pending.map((request) => (
            <PendingRequest key={request.id} request={request}>
              <DecisionControls
                request={request}
                note={notes[request.id] ?? ""}
                busy={busy}
                approvable={withinLimitNow(request)}
                onNote={(note) => setNotes((current) => ({ ...current, [request.id]: note }))}
                onDecide={(approve) => void decide(request, approve)}
              />
            </PendingRequest>
          ))}
        </ul>
      )}
      {rows && rows.length > 0 && !pending.length && <p>No requests are waiting.</p>}
      {decided.length > 0 && (
        <details className="mt-3">
          <summary>Decided and withdrawn ({decided.length})</summary>
          <ul className="mt-2 space-y-1 text-sm">
            {decided.map((request) => (
              <li key={request.id}>
                {request.name} · {formatPaise(request.amount_paise)} over {request.months}{" "}
                {request.months === 1 ? "month" : "months"} · {REQUEST_STATUS[request.status]}
                {request.decided_by_name ? ` by ${request.decided_by_name}` : ""}
                {request.status === "approved" && request.paid_month
                  ? ` · paid ${monthText(request.paid_month)}`
                  : ""}
                {request.decision_note ? ` · ${request.decision_note}` : ""}
              </li>
            ))}
          </ul>
        </details>
      )}
      {feedback && (
        <p role="status" className="mt-3">
          {feedback}
        </p>
      )}
      {confirmDialog}
    </DashboardPanel>
  );
}
