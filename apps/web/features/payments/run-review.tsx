"use client";
import * as React from "react";
import { simulatePayoutGateway, type SimulatedGatewayEvent } from "@/lib/payouts-api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { formatPaise } from "@/lib/format";
import { rebaseRequested } from "@/lib/payroll";
import { IncomeSplit } from "./income-split";
import { ACCESS_LINES } from "@/lib/sub-admin-access";
import {
  categories,
  finance,
  message,
  selectClass,
  type Candidate,
  type Detail,
  type FinanceSchema,
} from "./finance-client";
import { SalaryBreakdown, rowFromItem, selectionTotals, type Selection } from "./salary-breakdown";

export function RunReview({
  initial,
  admin,
  prepare,
  back,
}: {
  initial: Detail;
  admin: boolean;
  prepare: boolean;
  back: () => void;
}) {
  const [detail, setDetail] = React.useState(initial);
  const run = detail.run;
  const [options, setOptions] = React.useState<Candidate[]>([]);
  const [selection, select] = React.useState<Record<string, Selection>>({});
  const [reason, setReason] = React.useState("");
  const [owner, setOwner] = React.useState("");
  const [managers, setManagers] = React.useState<FinanceSchema["FinancePerson"][]>([]);
  const [error, setError] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [dirty, setDirty] = React.useState(false);
  const [transferFilter, setTransferFilter] = React.useState("all");
  const [teamFilter, setTeamFilter] = React.useState("all");
  const [requestsChanged, setRequestsChanged] = React.useState<string[]>([]);
  const editable = run.mine && run.state === "draft" && prepare;
  React.useEffect(() => {
    let live = true;
    if (editable)
      finance<Candidate[]>("/runs/" + run.id + "/eligible")
        .then((v) => {
          if (!live) return;
          setOptions(v);
          // CS-033: fold newly accepted Team Manager requests into saved rows.
          const current = Object.fromEntries(v.map((option) => [option.key, option]));
          const changed = detail.items.filter(
            (item) =>
              current[item.key] &&
              JSON.stringify(current[item.key].requested ?? {}) !==
                JSON.stringify(item.requested ?? {}),
          );
          if (changed.length) {
            select((previous) => {
              const next = { ...previous };
              for (const item of changed) {
                const row = next[item.key];
                if (!row) continue;
                next[item.key] = {
                  ...row,
                  incentives: rebaseRequested(
                    row.incentives ?? {},
                    item.requested ?? {},
                    current[item.key].requested ?? {},
                  ),
                };
              }
              return next;
            });
            setRequestsChanged(changed.map((item) => item.name));
          }
        })
        .catch((e) => {
          if (live) setError(message(e));
        });
    if (admin && run.state === "draft")
      finance<FinanceSchema["FinancePerson"][]>(
        "/managers?line=" + run.business_line + "&payroll=" + (run.category === "salary"),
      )
        .then((v) => {
          if (live) setManagers(v);
        })
        .catch((e) => {
          if (live) setError(message(e));
        });
    select(Object.fromEntries(detail.items.map((i) => [i.key, rowFromItem(i)])));
    setDirty(false);
    return () => {
      live = false;
    };
  }, [detail, editable, admin, run]);
  async function action(verb: string) {
    setBusy(true);
    setError("");
    try {
      let data: Detail;
      if (verb.startsWith("simulate/")) {
        const [, id, ev] = verb.split("/");
        const outcome = await simulatePayoutGateway(id, ev as SimulatedGatewayEvent);
        if (!outcome.ok) throw new Error(outcome.error);
        data = await finance<Detail>("/runs/" + run.id);
      } else if (verb.startsWith("retry/")) {
        data = await finance<Detail>("/runs/" + run.id + "/" + verb, {
          method: "POST",
          body: { version: run.version },
        });
      } else
        data =
          verb === "refresh"
            ? await finance<Detail>("/runs/" + run.id)
            : verb === "save"
              ? await finance<Detail>("/runs/" + run.id + "/items", {
                  method: "PUT",
                  body: { version: run.version, rows: Object.values(selection) },
                })
              : await finance<Detail>("/runs/" + run.id + "/actions/" + verb, {
                  method: "POST",
                  body: { version: run.version, reason, owner_id: owner || null },
                });
      setDetail(data);
      setReason("");
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  const transferState = (item: Candidate) =>
    item.transfer_status || (item.amount_paise === 0 ? "zero net" : "awaiting release");
  const statusCounts = detail.items.reduce<Record<string, number>>((counts, item) => {
    const status = transferState(item);
    counts[status] = (counts[status] ?? 0) + 1;
    return counts;
  }, {});
  const teams = Array.from(
    new Set((editable ? options : detail.items).map((item) => item.team ?? "")),
  ).sort();
  const rows = (
    editable
      ? options
      : detail.items.filter(
          (item) =>
            run.state !== "approved" ||
            transferFilter === "all" ||
            transferState(item) === transferFilter,
        )
  ).filter((item) => teamFilter === "all" || (item.team ?? "") === teamFilter);
  const eligibleRows = options.filter((item) => !item.issue);
  const salary = run.category === "salary";
  const negative = salary
    ? options.filter(
        (item) => selection[item.key] && selectionTotals(item, selection[item.key]).net < 0,
      )
    : [];
  const recipients = new Set(detail.items.map((i) => i.recipient_id)).size;
  return (
    <>
      <div className="flex gap-3">
        <Button variant="outline" onClick={back}>
          Back to payments
        </Button>
        <Button disabled={busy} variant="outline" onClick={() => void action("refresh")}>
          Refresh run
        </Button>
      </div>
      {detail.demo && (
        <p role="status" className="rounded-md border p-3 font-semibold">
          Demo · No real money
        </p>
      )}
      <DashboardPanel
        title={categories[run.category] + " · " + run.month.slice(0, 7)}
        description={ACCESS_LINES[run.business_line] + " · Owner: " + run.owner_name}
      >
        <p>
          <strong>
            {run.state === "draft"
              ? "Draft"
              : run.state === "submitted"
                ? "Awaiting independent Admin approval"
                : "Approved for release"}
          </strong>{" "}
          · {salary ? "Net Salary total " : ""}
          {formatPaise(run.total_paise)} · {recipients} recipients
        </p>
        <p>
          {run.state === "draft"
            ? "Next: the draft owner reviews recipients and submits."
            : run.state === "submitted"
              ? "Next: an independent Admin reviews the saved amounts and destinations."
              : "Follow each transfer below. Electronic payments are dispatched by the scheduler."}
        </p>
      </DashboardPanel>
      <DashboardPanel title={editable ? "Select eligible payments" : "Reviewed payments"}>
        {editable && eligibleRows.length > 0 && (
          <Button
            variant="outline"
            disabled={busy}
            onClick={() => {
              const allSelected = eligibleRows.every((item) => selection[item.key]);
              select(
                allSelected
                  ? {}
                  : Object.fromEntries(
                      eligibleRows
                        .slice(0, 200)
                        .map((item) => [
                          item.key,
                          selection[item.key] ?? { key: item.key, reason: "" },
                        ]),
                    ),
              );
              setDirty(true);
            }}
          >
            {eligibleRows.every((item) => selection[item.key])
              ? "Clear selection"
              : "Select eligible payments (up to 200)"}
          </Button>
        )}
        {run.state === "approved" && (
          <fieldset className="mb-4 flex flex-wrap gap-2">
            <legend className="mb-2 font-semibold">Transfer status</legend>
            {Object.entries({ all: detail.items.length, ...statusCounts }).map(
              ([status, count]) => (
                <Button
                  key={status}
                  size="sm"
                  aria-pressed={transferFilter === status}
                  variant={transferFilter === status ? "default" : "outline"}
                  onClick={() => setTransferFilter(status)}
                >
                  {status.replaceAll("_", " ")} ({count})
                </Button>
              ),
            )}
          </fieldset>
        )}
        {run.category === "salary" && teams.some(Boolean) && (
          <label className="mb-4 grid max-w-xs gap-1 text-sm">
            Team
            <select
              className={selectClass}
              value={teamFilter}
              onChange={(e) => setTeamFilter(e.target.value)}
            >
              <option value="all">All teams</option>
              {teams.map((name) => (
                <option key={name || "none"} value={name}>
                  {name || "No team"}
                </option>
              ))}
            </select>
          </label>
        )}
        {requestsChanged.length > 0 && (
          <p role="status" className="mb-3 rounded-md border p-3">
            Accepted Team Manager requests were added for {requestsChanged.join(", ")}. Save the
            selection before submitting.
          </p>
        )}
        {rows.length === 0 && <p>No eligible payments are available in this view.</p>}
        <ul className="divide-y">
          {rows.map((item) => (
            <li key={item.key} className="space-y-2 py-3">
              <div className="flex flex-wrap justify-between gap-2">
                <label>
                  {editable && (
                    <input
                      type="checkbox"
                      aria-label={"Include " + item.name}
                      checked={Boolean(selection[item.key])}
                      disabled={busy || Boolean(item.issue)}
                      onChange={(e) => {
                        const next = { ...selection };
                        if (e.target.checked) next[item.key] = { key: item.key, reason: "" };
                        else delete next[item.key];
                        select(next);
                        setDirty(true);
                      }}
                    />
                  )}{" "}
                  <strong>{item.name}</strong>
                </label>
                <strong>
                  {salary ? "Net Salary " : "Net Income "}
                  {formatPaise(
                    salary && editable && selection[item.key]
                      ? selectionTotals(item, selection[item.key]).net
                      : item.amount_paise,
                  )}
                </strong>
              </div>
              {!salary && (
                <IncomeSplit
                  gross={item.gross_paise || item.amount_paise}
                  tds={item.deductions?.tds ?? 0}
                  bps={item.tds_bps}
                  gst={item.deductions?.gst ?? 0}
                  gstBps={item.gst_bps}
                  net={item.amount_paise}
                />
              )}
              <p>
                {item.issue || item.destination || "No transfer required"}
                {item.transfer_status ? " · " + item.transfer_status.replaceAll("_", " ") : ""}
              </p>
              {item.retryable && admin && item.payout_id && (
                <Button
                  disabled={busy || Boolean(detail.approval_blocked_reason)}
                  variant="outline"
                  onClick={() => void action("retry/" + item.payout_id)}
                >
                  Retry {formatPaise(item.amount_paise)} to {item.name}
                </Button>
              )}
              {admin && detail.demo && !!item.simulate_events?.length && (
                <details>
                  <summary>RazorpayX demo outcome</summary>
                  <div className="flex flex-wrap gap-2">
                    {item.simulate_events.map((ev) => (
                      <Button
                        disabled={busy}
                        key={ev}
                        size="sm"
                        variant="outline"
                        onClick={() => void action("simulate/" + item.payout_id + "/" + ev)}
                      >
                        {
                          (
                            {
                              "payout.processed": "Settle transfer",
                              "payout.failed": "Fail transfer",
                              "payout.rejected": "Bank rejects transfer",
                              "payout.reversed": "Reverse settlement",
                            } as Record<string, string>
                          )[ev]
                        }
                      </Button>
                    ))}
                  </div>
                </details>
              )}
              {run.category === "salary" && (
                <details>
                  <summary>Salary calculation</summary>
                  <SalaryBreakdown
                    item={item}
                    row={selection[item.key]}
                    editable={editable}
                    period={{ line: run.business_line, month: run.month }}
                    onChange={(row) => {
                      select({ ...selection, [item.key]: row });
                      setDirty(true);
                    }}
                  />
                </details>
              )}
            </li>
          ))}
        </ul>
        {editable && (
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <span>
              {Object.keys(selection).length} selected ·{" "}
              {rows.filter((r) => !selection[r.key]).length} excluded
            </span>
            {negative.length > 0 && (
              <p role="alert" className="w-full text-destructive">
                Net Salary is below zero for {negative.map((item) => item.name).join(", ")}.
              </p>
            )}
            <Button disabled={busy || negative.length > 0} onClick={() => void action("save")}>
              Save reviewed selection
            </Button>
            <Button
              variant="outline"
              disabled={busy || dirty || !run.count}
              onClick={() => void action("submit")}
            >
              Send for approval
            </Button>
          </div>
        )}
      </DashboardPanel>
      {admin && run.state === "submitted" && (
        <DashboardPanel title="Release decision">
          {detail.approval_blocked_reason && <p>{detail.approval_blocked_reason}</p>}
          <Button
            disabled={busy || Boolean(detail.approval_blocked_reason)}
            onClick={() => void action("approve")}
          >
            Approve and release {formatPaise(run.total_paise)} to {recipients} recipients
          </Button>
          <label className="mt-4 grid gap-1">
            Reason for returning this run
            <Input value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
          <Button
            variant="outline"
            disabled={busy || !reason.trim()}
            onClick={() => void action("return")}
          >
            Return to owner
          </Button>
        </DashboardPanel>
      )}
      {admin && run.state === "draft" && (
        <DashboardPanel title="Reassign draft">
          <div className="flex flex-wrap items-end gap-2">
            <label className="grid">
              New owner
              <select
                className={selectClass}
                value={owner}
                onChange={(e) => setOwner(e.target.value)}
              >
                <option value="">Choose manager</option>
                {managers
                  .filter((m) => m.id !== run.owner_id)
                  .map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Handoff reason
              <Input value={reason} onChange={(e) => setReason(e.target.value)} />
            </label>
            <Button
              disabled={busy || !owner || !reason.trim()}
              onClick={() => void action("handoff")}
            >
              Reassign draft
            </Button>
          </div>
        </DashboardPanel>
      )}
      <DashboardPanel title="Run history">
        <ol>
          {detail.history.map((h, i) => (
            <li key={i}>
              {new Date(h.at).toLocaleString("en-IN")} · {h.actor_name} · {h.action}
              {h.note ? " · " + h.note : ""}
            </li>
          ))}
        </ol>
      </DashboardPanel>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
