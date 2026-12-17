"use client";
import { ContextHelp } from "@/components/ui/context-help";
import * as React from "react";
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
import {
  NO_SALARY_FILTERS,
  filterSalaryRows,
  salaryFilterOptions,
  salaryFiltersActive,
  salaryRowStatus,
  salaryViewSummary,
  sortSalaryRows,
  type Amounts,
} from "./salary-run-rows";
import { SalaryRunFilters, SalaryRunTable } from "./salary-run-table";

export function RunReview({
  initial,
  admin,
  prepare,
  backLabel,
  back,
}: {
  initial: Detail;
  admin: boolean;
  prepare: boolean;
  backLabel: string;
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
  const [salaryFilters, setSalaryFilters] = React.useState(NO_SALARY_FILTERS);
  const [eligible, setEligible] = React.useState<"loading" | "ready" | "error">("loading");
  const [eligibleError, setEligibleError] = React.useState("");
  const [requestsChanged, setRequestsChanged] = React.useState<string[]>([]);
  const editable = run.mine && run.state === "draft" && prepare;
  React.useEffect(() => {
    let live = true;
    if (editable) {
      setEligible("loading");
      setEligibleError("");
      finance<Candidate[]>("/runs/" + run.id + "/eligible")
        .then((v) => {
          if (!live) return;
          setOptions(v);
          setEligible("ready");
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
          if (!live) return;
          setEligibleError(message(e));
          setEligible("error");
        });
    }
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
      if (verb.startsWith("retry/")) {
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
  const salary = run.category === "salary";
  const viewRows = (
    editable
      ? options
      : detail.items.filter(
          (item) =>
            run.state !== "approved" ||
            transferFilter === "all" ||
            transferState(item) === transferFilter,
        )
  ).filter((item) => teamFilter === "all" || (item.team ?? "") === teamFilter);
  // Round 6: a salary run also filters by name or employee ID, department,
  // product and role, and lists employees alphabetically.
  const salaryBase = editable ? options : detail.items;
  const salaryOptions = salaryFilterOptions(salaryBase);
  const rows = salary ? sortSalaryRows(filterSalaryRows(viewRows, salaryFilters)) : viewRows;
  const amountsFor = (item: Candidate): Amounts => {
    if (salary && editable && selection[item.key]) {
      const totals = selectionTotals(item, selection[item.key]);
      return { gross: totals.gross, net: totals.net };
    }
    return { gross: item.gross_paise || item.amount_paise, net: item.amount_paise };
  };
  const salarySummary = salaryViewSummary({
    shown: rows.length,
    total: salaryBase.length,
    editable,
    counted: (editable ? rows.filter((item) => selection[item.key]) : rows).map(amountsFor),
  });
  const eligibleRows = options.filter((item) => !item.issue);
  const blockedRows = rows.filter((item) => item.issue);
  const blockedSelection = options.some((item) => item.issue && selection[item.key]);
  const negative = salary
    ? options.filter(
        (item) => selection[item.key] && selectionTotals(item, selection[item.key]).net < 0,
      )
    : [];
  const returnNote =
    run.state === "draft" &&
    [...detail.history].reverse().find((event) => event.action === "Returned")?.note;
  const recipients = run.recipient_count ?? new Set(detail.items.map((item) => item.recipient_id).filter(Boolean)).size;
  const includeBox = (item: Candidate) => (
    <input
      type="checkbox"
      aria-label={"Include " + item.name}
      checked={Boolean(selection[item.key])}
      aria-describedby={item.issue ? "issue-" + item.key : undefined}
      disabled={busy || (Boolean(item.issue) && !selection[item.key])}
      onChange={(e) => {
        const next = { ...selection };
        if (e.target.checked) next[item.key] = { key: item.key, reason: "" };
        else delete next[item.key];
        select(next);
        setDirty(true);
      }}
    />
  );
  // A row's block, split, destination, retry and salary calculation: under the
  // name in the list, and in the full-width row under a salary table row.
  const rowDetails = (item: Candidate) => (
    <>
      {item.issue && (
        <p
          id={"issue-" + item.key}
          className="break-words rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm"
        >
          <strong>Blocked</strong> —{" "}
          {item.issue === "Verify a payment destination." ? (
            <>
              The recipient has no verified payment destination.
              {editable &&
                " The recipient can submit details in Payroll under Payment destination. Finance can verify them in Payment settings. Then refresh this run."}
            </>
          ) : (
            item.issue
          )}
        </p>
      )}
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
      {salary
        ? !item.issue && (
            <p className="text-sm text-text-secondary">
              {item.destination ? "Paid to " + item.destination : "No transfer required"}
            </p>
          )
        : (!item.issue || item.transfer_status) && (
            <p>
              {!item.issue && (item.destination || "No transfer required")}
              {!item.issue && item.transfer_status && " · "}
              {item.transfer_status?.replaceAll("_", " ")}
            </p>
          )}
      {item.retryable && admin && item.payout_id && (
        <Button
          disabled={busy || Boolean(detail.approval_blocked_reason)}
          variant="outline"
          onClick={() => void action("retry/" + item.payout_id)}
        >
          Retry {formatPaise(item.amount_paise)} to {item.name}
        </Button>
      )}
      {salary && (
        <details>
          <summary className="cursor-pointer text-sm font-medium">Salary calculation</summary>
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
    </>
  );
  return (
    <>
      <div className="flex gap-3">
        <Button variant="outline" onClick={back}>
          {backLabel}
        </Button>
        <Button disabled={busy} variant="outline" onClick={() => void action("refresh")}>
          Refresh run
        </Button>
      </div>
      <DashboardPanel
        title={categories[run.category] + " · " + run.month.slice(0, 7)}
        description={ACCESS_LINES[run.business_line] + " · Assigned preparer: " + run.owner_name}
        action={
          <ContextHelp label="the assigned preparer">
            This person checks the recipients and amounts, saves the selection and sends the batch
            to an independent Admin for approval.
          </ContextHelp>
        }
      >
        <p>
          <strong>
            {run.state === "draft"
              ? "Draft"
              : run.state === "submitted"
                ? "Awaiting independent Admin approval"
                : "Approved for release"}
          </strong>{" "}
          · {salary ? "Net Salary total for the whole run " : ""}
          {formatPaise(run.total_paise)} · {recipients} {recipients === 1 ? "recipient" : "recipients"}
        </p>
        <p>
          {run.state === "draft"
            ? "Next: the assigned preparer reviews recipients and submits."
            : run.state === "submitted"
              ? "Next: an independent Admin reviews the saved amounts and destinations."
              : "Follow each transfer below. Electronic payments are dispatched by the scheduler."}
        </p>
        {returnNote && (
          <p>
            <strong>Reason for return</strong> · {returnNote}
          </p>
        )}
      </DashboardPanel>
      <DashboardPanel
        title={editable ? "Choose payments" : "Reviewed payments"}
        action={
          <ContextHelp label="payment amounts">
            Gross is the amount earned before deductions. Net is the amount due after deductions. A
            blocked row explains what needs attention before it can be paid.
          </ContextHelp>
        }
      >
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
        {editable && eligible === "loading" ? (
          <p role="status">Loading eligible payments…</p>
        ) : editable && eligible === "error" ? (
          <div role="alert" className="space-y-2">
            <p>Couldn’t load the eligible payments. {eligibleError}</p>
            <Button variant="outline" disabled={busy} onClick={() => void action("refresh")}>
              Try again
            </Button>
          </div>
        ) : salary ? (
          <>
            {salaryBase.length > 0 && (
              <>
                <SalaryRunFilters
                  value={salaryFilters}
                  onChange={setSalaryFilters}
                  options={salaryOptions}
                />
                <p role="status" className="mb-3 text-sm font-medium">
                  {salarySummary}
                </p>
              </>
            )}
            {rows.length > 0 ? (
              <SalaryRunTable
                rows={rows}
                caption={`Employees on the ${ACCESS_LINES[run.business_line]} payroll for ${run.month.slice(0, 7)}`}
                amounts={amountsFor}
                statusFor={(item) =>
                  salaryRowStatus(item, { state: run.state, editable }, Boolean(selection[item.key]))
                }
                nameCell={(item) =>
                  editable ? (
                    <label className="flex items-start gap-2">
                      {includeBox(item)}
                      <span>{item.name}</span>
                    </label>
                  ) : (
                    item.name
                  )
                }
                details={(item) => <div className="space-y-2">{rowDetails(item)}</div>}
              />
            ) : salaryBase.length > 0 ? (
              <div className="flex flex-wrap items-center gap-3">
                <p>No employees match these filters.</p>
                {(salaryFiltersActive(salaryFilters) ||
                  teamFilter !== "all" ||
                  transferFilter !== "all") && (
                  <Button
                    variant="outline"
                    onClick={() => {
                      setSalaryFilters(NO_SALARY_FILTERS);
                      setTeamFilter("all");
                      setTransferFilter("all");
                    }}
                  >
                    Show all employees
                  </Button>
                )}
              </div>
            ) : (
              <p>No eligible payments are available in this view.</p>
            )}
          </>
        ) : (
          <>
            {rows.length === 0 && <p>No eligible payments are available in this view.</p>}
            <ul className="divide-y">
              {rows.map((item) => (
                <li key={item.key} className="space-y-2 py-3">
                  <div className="flex flex-wrap justify-between gap-2">
                    <label>
                      {editable && includeBox(item)} <strong>{item.name}</strong>
                    </label>
                    <strong>Net Income {formatPaise(item.amount_paise)}</strong>
                  </div>
                  {rowDetails(item)}
                </li>
              ))}
            </ul>
          </>
        )}
        {editable && (
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <span>
              {Object.keys(selection).length} selected ·{" "}
              {rows.filter((r) => !r.issue && !selection[r.key]).length} available to select
              {blockedRows.length > 0 && ` · ${blockedRows.length} blocked`}
            </span>
            {blockedSelection && (
              <p role="status">Remove blocked payments before saving or submitting.</p>
            )}
            {negative.length > 0 && (
              <p role="alert" className="w-full text-destructive">
                Net Salary is below zero for {negative.map((item) => item.name).join(", ")}.
              </p>
            )}
            <Button
              disabled={busy || blockedSelection || negative.length > 0}
              onClick={() => void action("save")}
            >
              Save reviewed selection
            </Button>
            <Button
              variant="outline"
              disabled={busy || dirty || blockedSelection || !run.count}
              onClick={() => void action("submit")}
            >
              Send for approval
            </Button>
          </div>
        )}
      </DashboardPanel>
      {admin && run.state === "submitted" && (
        <DashboardPanel
          title="Release decision"
          action={
            <ContextHelp label="releasing payments">
              Approval authorizes release to the listed recipients. Check each transfer’s status to
              see when it settles.
            </ContextHelp>
          }
        >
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
            Return to preparer
          </Button>
        </DashboardPanel>
      )}
      {admin && run.state === "draft" && (
        <DashboardPanel
          title="Change preparer"
          action={
            <ContextHelp label="changing the preparer">
              Hand this draft to another eligible manager. Record why you are handing it over. The
              batch still needs independent approval.
            </ContextHelp>
          }
        >
          <div className="flex flex-wrap items-end gap-2">
            <label className="grid">
              New preparer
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
              Change preparer
            </Button>
          </div>
        </DashboardPanel>
      )}
      {error && <p role="alert">{error}</p>}
    </>
  );
}
