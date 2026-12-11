"use client";
import * as React from "react";
import type { components } from "@contracts/generated/schema";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { apiRequest } from "@/lib/api/client";
import { formatPaise } from "@/lib/format";
import { REQUEST_KINDS, incentiveLabel, rupeesToPaise } from "@/lib/payroll";

type Schema = components["schemas"];
type Status = Schema["TeamPayrollStatus"];
type Member = Schema["TeamPayrollMember"];
type Kind = Schema["PayrollRequestInput"]["kind"];

const RUN_STATE: Record<Member["run_state"], string> = {
  not_started: "Not started",
  draft: "Being prepared",
  submitted: "Awaiting Admin approval",
  approved: "Approved for release",
};

function previousMonth() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
  }).formatToParts(new Date());
  const year = Number(parts.find((p) => p.type === "year")?.value);
  const month = Number(parts.find((p) => p.type === "month")?.value);
  return new Date(Date.UTC(year, month - 2, 1)).toISOString().slice(0, 7);
}

function RequestForm({
  member,
  line,
  month,
  onDone,
}: {
  member: Member;
  line: Schema["PayrollRequestInput"]["business_line"];
  month: string;
  onDone: (message: string) => void;
}) {
  // Round 4: every payroll role can receive any of the requestable kinds.
  const kinds: readonly Kind[] = REQUEST_KINDS;
  const [kind, setKind] = React.useState<Kind>(kinds[0] as Kind);
  const [rupees, setRupees] = React.useState("");
  const [note, setNote] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const amount = rupeesToPaise(rupees);
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!amount || !note.trim()) return;
    setBusy(true);
    const result = await apiRequest<Schema["PayrollRequestRead"]>(
      "/api/v1/manager/payroll/requests",
      {
        method: "POST",
        body: {
          staff_profile_id: member.staff_profile_id,
          business_line: line,
          month: month + "-01",
          kind,
          amount_paise: amount,
          note: note.trim(),
        },
      },
    );
    setBusy(false);
    if (!result.ok) return onDone(result.error);
    setRupees("");
    setNote("");
    onDone(`Request sent to the Account Managers for ${member.name}.`);
  }
  return (
    <form className="mt-2 flex flex-wrap items-end gap-2" onSubmit={submit}>
      <label className="grid gap-1 text-sm">
        Request
        <select
          className="rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground"
          value={kind}
          onChange={(e) => setKind(e.target.value as Kind)}
        >
          {kinds.map((value) => (
            <option key={value} value={value}>
              {incentiveLabel(value)}
            </option>
          ))}
        </select>
      </label>
      <label className="grid gap-1 text-sm">
        Amount (₹)
        <Input
          type="number"
          inputMode="decimal"
          min="1"
          step=".01"
          required
          value={rupees}
          onChange={(e) => setRupees(e.target.value)}
        />
      </label>
      <label className="grid gap-1 text-sm">
        Reason
        <Input required maxLength={240} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <Button type="submit" size="sm" disabled={busy || !amount || !note.trim()}>
        Request amount
      </Button>
    </form>
  );
}

/** A Team Manager's read-only team payroll and amount requests (CS-033). */
export function TeamPayrollPanel({ teamId }: { teamId: string }) {
  const [month, setMonth] = React.useState(previousMonth);
  const [status, setStatus] = React.useState<Status>();
  const [error, setError] = React.useState("");
  const [message, setMessage] = React.useState("");
  const [revision, setRevision] = React.useState(0);
  React.useEffect(() => {
    let live = true;
    setError("");
    apiRequest<Status>(`/api/v1/manager/payroll?month=${month}-01`).then((result) => {
      if (!live) return;
      if (result.ok) setStatus(result.data);
      else setError(result.error);
    });
    return () => {
      live = false;
    };
  }, [month, revision]);
  const team = status?.teams.find((candidate) => candidate.id === teamId);
  async function cancel(id: string) {
    const result = await apiRequest(`/api/v1/manager/payroll/requests/${id}/cancel`, {
      method: "POST",
    });
    setMessage(result.ok ? "Request withdrawn." : result.error);
    setRevision((value) => value + 1);
  }
  return (
    <DashboardPanel
      id="team-payroll"
      title="Team payroll"
      description="Read-only payroll progress for your team. Request a performance bonus, allowance or an Officer's petrol allowance; an Account Manager reviews each request."
    >
      <label className="mb-4 grid max-w-xs gap-1 text-sm">
        Pay month
        <Input type="month" value={month} onChange={(e) => setMonth(e.target.value)} />
      </label>
      {error && <p role="alert">{error}</p>}
      {!status && !error && <p role="status">Loading team payroll…</p>}
      {status && !team && <p>No payroll information for this team.</p>}
      {team && (
        <ul className="divide-y">
          {team.members.map((member) => (
            <li key={member.staff_profile_id} className="space-y-2 py-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <strong>{member.name}</strong>{" "}
                  <span className="text-sm text-text-secondary">· {member.staff_code}</span>
                  <p className="text-sm">
                    {RUN_STATE[member.run_state]}
                    {member.run_state !== "not_started" && !member.included
                      ? " · not yet in the run"
                      : ""}
                    {member.transfer_status
                      ? ` · transfer ${member.transfer_status.replaceAll("_", " ")}`
                      : ""}
                  </p>
                </div>
                <dl className="grid grid-cols-2 gap-x-4 text-sm">
                  <dt className="text-text-secondary">Gross Salary</dt>
                  <dd className="text-right tabular-nums">
                    {member.gross_paise == null ? "—" : formatPaise(member.gross_paise)}
                  </dd>
                  <dt className="text-text-secondary">Net Salary</dt>
                  <dd className="text-right tabular-nums">
                    {member.net_paise == null ? "—" : formatPaise(member.net_paise)}
                  </dd>
                </dl>
              </div>
              {(member.requests ?? []).length > 0 && (
                <ul className="space-y-1 text-sm" aria-label={`Requests for ${member.name}`}>
                  {(member.requests ?? []).map((request) => (
                    <li key={request.id} className="flex flex-wrap items-center gap-2">
                      <Badge variant="outline">{request.status}</Badge>
                      {incentiveLabel(request.kind)} · {formatPaise(request.amount_paise)}
                      {request.approved_paise != null &&
                      request.approved_paise !== request.amount_paise
                        ? ` (accepted ${formatPaise(request.approved_paise)})`
                        : ""}
                      {request.decision_note ? ` · ${request.decision_note}` : ""}
                      {request.status === "pending" && team.can_request && (
                        <Button size="sm" variant="outline" onClick={() => void cancel(request.id)}>
                          Withdraw
                        </Button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
              {team.can_request && (
                <RequestForm
                  member={member}
                  line={team.business_line}
                  month={month}
                  onDone={(text) => {
                    setMessage(text);
                    setRevision((value) => value + 1);
                  }}
                />
              )}
            </li>
          ))}
        </ul>
      )}
      {message && (
        <p role="status" className="mt-3">
          {message}
        </p>
      )}
    </DashboardPanel>
  );
}
