"use client";
import * as React from "react";
import { ContextHelp } from "@/components/ui/context-help";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { formatPaise } from "@/lib/format";
import { incentiveLabel, rupeesToPaise } from "@/lib/payroll";
import { finance, message, type FinanceSchema, type Line } from "./finance-client";

type Request = FinanceSchema["PayrollRequestRead"];

function Decision({ request, onDone }: { request: Request; onDone: (text: string) => void }) {
  const [rupees, setRupees] = React.useState(String(request.amount_paise / 100));
  const [note, setNote] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const amount = rupeesToPaise(rupees);
  const changed = amount !== request.amount_paise;
  async function decide(decision: "accept" | "reject") {
    setBusy(true);
    try {
      await finance("/requests/" + request.id + "/decision", {
        method: "POST",
        body: {
          decision,
          amount_paise: decision === "accept" && amount ? amount : null,
          note: note.trim(),
        },
      });
      onDone(decision === "accept" ? "Request accepted." : "Request rejected.");
    } catch (error) {
      onDone(message(error));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-wrap items-end gap-2">
      <label className="grid gap-1 text-sm">
        Amount (₹)
        <Input
          type="number"
          inputMode="decimal"
          min="1"
          step=".01"
          value={rupees}
          onChange={(e) => setRupees(e.target.value)}
        />
      </label>
      <label className="grid gap-1 text-sm">
        Note{changed ? " (required for a changed amount)" : ""}
        <Input maxLength={240} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <Button
        size="sm"
        disabled={busy || !amount || (changed && !note.trim())}
        onClick={() => void decide("accept")}
      >
        Accept
      </Button>
      <Button
        size="sm"
        variant="outline"
        disabled={busy || !note.trim()}
        onClick={() => void decide("reject")}
      >
        Reject
      </Button>
    </div>
  );
}

/** Account Manager inbox for Team Manager payroll requests (CS-033). */
export function TeamRequestsPanel({
  line,
  month,
  onChanged,
}: {
  line: Line;
  month: string;
  onChanged: () => void;
}) {
  const [requests, setRequests] = React.useState<Request[]>();
  const [feedback, setFeedback] = React.useState("");
  const [revision, setRevision] = React.useState(0);
  React.useEffect(() => {
    let live = true;
    setRequests(undefined);
    // Last month's payroll can already be locked while the next month has pending requests.
    const currentMonth = new Intl.DateTimeFormat("sv-SE", {
      timeZone: "Asia/Kolkata",
      year: "numeric",
      month: "2-digit",
    }).format(new Date());
    const previousMonth = new Date(currentMonth + "-01T00:00:00Z");
    previousMonth.setUTCMonth(previousMonth.getUTCMonth() - 1);
    const periods = [finance<Request[]>(`/requests?line=${line}&month=${month}-01`)];
    if (month === previousMonth.toISOString().slice(0, 7)) {
      periods.push(
        finance<Request[]>(`/requests?line=${line}&month=${currentMonth}-01&status=pending`).then(
          (rows) => rows.filter((row) => row.month.slice(0, 7) === currentMonth),
        ),
      );
    }
    Promise.all(periods)
      .then((groups) => groups.flat())
      .then((rows) => {
        if (live) setRequests(rows);
      })
      .catch((error) => {
        if (live) setFeedback(message(error));
      });
    return () => {
      live = false;
    };
  }, [line, month, revision]);
  const pending = requests?.filter((request) => request.status === "pending") ?? [];
  const decided = requests?.filter((request) => request.status !== "pending") ?? [];
  return (
    <DashboardPanel
      id="team-requests"
      title="Team Manager requests"
      description="Review employee bonuses and allowances proposed by a Team Manager. Accepted amounts go into the employee’s salary draft."
      action={
        <ContextHelp label="Team Manager requests">
          Check the employee, amount and reason. You can accept the request, change the amount, or
          reject it. Give a reason for a change or rejection.
        </ContextHelp>
      }
    >
      {!requests && !feedback && <p role="status">Loading requests…</p>}
      {requests && !requests.length && <p>No requests for this month.</p>}
      {pending.length > 0 && (
        <ul className="divide-y" aria-label="Pending requests">
          {pending.map((request) => (
            <li key={request.id} className="space-y-2 py-3">
              <p>
                <strong>{request.member_name}</strong> · {request.staff_code}
                {request.team_name ? ` · ${request.team_name}` : ""}
              </p>
              <p className="text-sm">
                {incentiveLabel(request.kind)} · {formatPaise(request.amount_paise)} ·{" "}
                {request.month.slice(0, 7)} · {request.note} · requested by{" "}
                {request.requested_by_name}
              </p>
              <Decision
                request={request}
                onDone={(text) => {
                  setFeedback(text);
                  setRevision((value) => value + 1);
                  onChanged();
                }}
              />
            </li>
          ))}
        </ul>
      )}
      {decided.length > 0 && (
        <details className="mt-3">
          <summary>Decided and withdrawn ({decided.length})</summary>
          <ul className="mt-2 space-y-1 text-sm">
            {decided.map((request) => (
              <li key={request.id}>
                {request.member_name} · {incentiveLabel(request.kind)} ·{" "}
                {formatPaise(request.approved_paise ?? request.amount_paise)} · {request.status}
                {request.decided_by_name ? ` by ${request.decided_by_name}` : ""}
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
    </DashboardPanel>
  );
}
