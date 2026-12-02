"use client";
import * as React from "react";
import { simulatePayoutGateway, type SimulatedGatewayEvent } from "@/lib/payouts-api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { formatPaise } from "@/lib/format";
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

type Selection = FinanceSchema["Selection"];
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
  const editable = run.mine && run.state === "draft" && prepare;
  React.useEffect(() => {
    let live = true;
    if (editable)
      finance<Candidate[]>("/runs/" + run.id + "/eligible")
        .then((v) => {
          if (live) setOptions(v);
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
    select(
      Object.fromEntries(
        detail.items.map((i) => [
          i.key,
          {
            key: i.key,
            incentives: i.incentives,
            deductions: i.deductions,
            reason: i.adjustment_reason ?? "",
          },
        ]),
      ),
    );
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
  const rows = editable
    ? options
    : detail.items.filter(
        (item) =>
          run.state !== "approved" ||
          transferFilter === "all" ||
          transferState(item) === transferFilter,
      );
  const eligibleRows = options.filter((item) => !item.issue);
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
          · {formatPaise(run.total_paise)} · {recipients} recipients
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
                  {formatPaise(
                    editable && selection[item.key]
                      ? item.amount_paise +
                          Object.values(selection[item.key].incentives ?? {}).reduce(
                            (a, b) => a + b,
                            0,
                          ) -
                          Object.values(selection[item.key].deductions ?? {}).reduce(
                            (a, b) => a + b,
                            0,
                          )
                      : item.amount_paise,
                  )}
                </strong>
              </div>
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
                  {item.corrects_payslip && (
                    <p>
                      Adjustment to issued payslip {item.corrects_payslip}. Enter the difference and
                      a reason.
                    </p>
                  )}
                  <p>
                    {item.employment_days} eligible calendar days · {(item.loss_units ?? 0) / 4}{" "}
                    days loss of pay
                  </p>
                  {Object.entries(item.fixed ?? {}).map(([k, v]) => (
                    <p key={k}>
                      {k}: {formatPaise(v)}
                    </p>
                  ))}
                  {Object.entries(item.earned_awards ?? {}).map(([k, v]) => (
                    <p key={k}>Earned contest prize: {formatPaise(v)}</p>
                  ))}
                  {(["incentives", "deductions"] as const).map((kind) => (
                    <div key={kind}>
                      <strong className="capitalize">{kind}</strong>
                      {Object.entries(
                        (editable ? selection[item.key]?.[kind] : item[kind]) ?? {},
                      ).map(([k, v]) => (
                        <p key={k}>
                          {k}: {formatPaise(v)}
                        </p>
                      ))}
                      {editable && selection[item.key] && (
                        <Adjustment
                          label={kind}
                          apply={(k, v) => {
                            const row = selection[item.key];
                            select({
                              ...selection,
                              [item.key]: { ...row, [kind]: { ...row[kind], [k]: v } },
                            });
                            setDirty(true);
                          }}
                        />
                      )}
                    </div>
                  ))}
                  {editable && selection[item.key] && (
                    <label>
                      Adjustment reason
                      <Input
                        value={selection[item.key].reason ?? ""}
                        onChange={(e) => {
                          select({
                            ...selection,
                            [item.key]: { ...selection[item.key], reason: e.target.value },
                          });
                          setDirty(true);
                        }}
                      />
                    </label>
                  )}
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
            <Button disabled={busy} onClick={() => void action("save")}>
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
function Adjustment({ label, apply }: { label: string; apply: (k: string, v: number) => void }) {
  const [name, setName] = React.useState("");
  const [rupees, setRupees] = React.useState("");
  return (
    <div className="my-2 flex flex-wrap items-end gap-2">
      <label>
        Name
        <Input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} />
      </label>
      <label>
        Amount (₹)
        <Input
          type="number"
          min="0"
          step=".01"
          value={rupees}
          onChange={(e) => setRupees(e.target.value)}
        />
      </label>
      <Button
        size="sm"
        variant="outline"
        disabled={!name.trim() || !rupees || Number(rupees) < 0}
        onClick={() => {
          apply(name.trim(), Math.round(Number(rupees) * 100));
          setName("");
          setRupees("");
        }}
      >
        Add to {label}
      </Button>
    </div>
  );
}
