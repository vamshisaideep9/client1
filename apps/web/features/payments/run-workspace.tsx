"use client";

import * as React from "react";
import Link from "next/link";
import { useAuth } from "@/components/auth/session-provider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useMe } from "@/features/dashboard/me-provider";
import { DashboardHeader, DashboardPage, DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { formatPaise } from "@/lib/format";
import { ACCESS_LINES, assignedLines } from "@/lib/sub-admin-access";
import {
  categories,
  finance,
  message,
  selectClass,
  type Category,
  type Detail,
  type Line,
  type Run,
} from "./finance-client";
import { AttendanceMonthPanel } from "./attendance-month";
import { RunReview } from "./run-review";
import { StatementWorkspace } from "./statement";
import { TeamRequestsPanel } from "./team-requests";
import { FinanceSetup } from "./setup";
import { TransferDemo } from "./transfer-demo";

function lastMonth() {
  const today = new Date();
  const istMonth = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
  }).formatToParts(today);
  const year = Number(istMonth.find((part) => part.type === "year")?.value);
  const month = Number(istMonth.find((part) => part.type === "month")?.value);
  const day = new Date(Date.UTC(year, month - 2, 1));
  return day.toISOString().slice(0, 7);
}
export function RunWorkspace() {
  const { session, isLoading } = useAuth();
  const { me, status } = useMe();
  const admin = session?.role === "admin";
  const access = me?.subAdminAccess;
  const lines: Line[] = admin
    ? ["loans", "real_estate"]
    : assignedLines(access, "account_manager", "view");
  const [chosen, setLine] = React.useState<Line>();
  const line = chosen && lines.includes(chosen) ? chosen : lines[0];
  const salary = admin || assignedLines(access, "account_manager", "payroll").includes(line);
  const prepare = admin || assignedLines(access, "account_manager", "prepare").includes(line);
  if (isLoading || status === "loading")
    return <p role="status">Loading your payment permissions…</p>;
  if (!line)
    return (
      <DashboardPage>
        <DashboardHeader title="Payments" />
        <p>You need a Finance assignment to open this workspace.</p>
        <Link href="/dashboard/my-pay">View my pay and payments</Link>
      </DashboardPage>
    );
  return (
    <PaymentWorkspace
      key={line + salary + prepare + admin}
      {...{ line, lines, salary, prepare, admin }}
      onLine={setLine}
    />
  );
}

type Area = "home" | "salary" | "bulk" | "setup" | "demo" | "statements";

function PaymentWorkspace({
  line,
  lines,
  salary,
  prepare,
  admin,
  onLine,
}: {
  line: Line;
  lines: Line[];
  salary: boolean;
  prepare: boolean;
  admin: boolean;
  onLine: (line: Line) => void;
}) {
  const [area, setArea] = React.useState<Area>("home");
  const payroll = area === "salary";
  const [list, setList] = React.useState<Run[]>([]);
  const [detail, setDetail] = React.useState<Detail>();
  const [category, setCategory] = React.useState<Category>("commission");
  const [month, setMonth] = React.useState(lastMonth);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const [revision, setRevision] = React.useState(0);
  const [loading, setLoading] = React.useState(true);
  React.useEffect(() => {
    let live = true;
    setLoading(true);
    setError("");
    const fetchRuns = (payroll: boolean) =>
      finance<Run[]>("/runs?line=" + line + "&payroll=" + payroll);
    Promise.all(salary ? [fetchRuns(false), fetchRuns(true)] : [fetchRuns(false)])
      .then((groups) => {
        if (live)
          setList(
            groups.flat().sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at)),
          );
      })
      .catch((e) => {
        if (live) setError(message(e));
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, [line, salary, revision]);

  async function open(run?: Run, supplemental = false, claim = false) {
    setBusy(true);
    setError("");
    try {
      setDetail(
        run && !claim
          ? await finance<Detail>("/runs/" + run.id)
          : await finance<Detail>("/runs", {
              method: "POST",
              body: run
                ? {
                    category: run.category,
                    business_line: run.business_line,
                    month: run.month,
                    supplemental: run.supplemental,
                  }
                : {
                    category: payroll ? "salary" : category,
                    business_line: line,
                    month: month + "-01",
                    supplemental,
                  },
            }),
      );
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  function rows(items: Run[], review = false) {
    return (
      <ul className="divide-y">
        {items.map((run) => (
          <li key={run.id} className="flex flex-wrap items-center justify-between gap-3 py-4">
            <div>
              <p className="font-semibold">
                {categories[run.category]} ·{" "}
                {new Intl.DateTimeFormat("en-IN", {
                  month: "long",
                  year: "numeric",
                  timeZone: "UTC",
                }).format(new Date(run.month))}
              </p>
              <p className="text-sm text-muted-foreground">
                {formatPaise(run.total_paise)} · {run.count} payment{" "}
                {run.count === 1 ? "item" : "items"} ·{" "}
                {run.state === "draft"
                  ? run.owner_id
                    ? "Draft"
                    : "Generated draft awaiting a manager"
                  : run.state === "submitted"
                    ? "Waiting for approval"
                    : "Approved for release"}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {prepare && !run.owner_id && run.state === "draft" && (
                <Button disabled={busy} onClick={() => void open(run, false, true)}>
                  Claim draft
                </Button>
              )}
              <Button variant="outline" disabled={busy} onClick={() => void open(run)}>
                {review ? "Review" : "View details"}
              </Button>
            </div>
          </li>
        ))}
      </ul>
    );
  }
  const [showAll, setShowAll] = React.useState(false);
  const pending = list.filter((run) => run.state === "submitted" && !run.mine);
  const recent = admin ? list.filter((run) => run.state !== "submitted" || run.mine) : list;
  return (
    <DashboardPage>
      <DashboardHeader
        title="Payments"
        actions={
          <label className="flex items-center gap-2 text-sm">
            Department
            <select
              className={selectClass}
              value={line}
              disabled={busy}
              onChange={(e) => onLine(e.target.value as Line)}
            >
              {lines.map((l) => (
                <option key={l} value={l}>
                  {ACCESS_LINES[l]}
                </option>
              ))}
            </select>
          </label>
        }
      />
      {error && (
        <p role="alert">
          {error}{" "}
          <Button variant="outline" onClick={() => setRevision((x) => x + 1)}>
            Reload payments
          </Button>
        </p>
      )}
      {detail ? (
        <RunReview
          key={detail.run.id}
          initial={detail}
          admin={admin}
          prepare={prepare}
          back={() => {
            setDetail(undefined);
            setArea("home");
            setRevision((x) => x + 1);
          }}
        />
      ) : area === "home" ? (
        <>
          {prepare && (
            <div className="flex flex-wrap gap-3">
              {salary && (
                <Button disabled={busy} onClick={() => setArea("salary")}>
                  Prepare salaries
                </Button>
              )}
              <Button
                variant={salary ? "outline" : "default"}
                disabled={busy}
                onClick={() => setArea("bulk")}
              >
                Prepare other payments
              </Button>
            </div>
          )}
          {loading ? (
            <p role="status">Loading payments…</p>
          ) : (
            !error && (
              <>
                {admin && (
                  <DashboardPanel title="Needs your approval">
                    {pending.length ? rows(pending, true) : <p>No payments waiting for review.</p>}
                  </DashboardPanel>
                )}
                <DashboardPanel title="Recent payments">
                  {recent.length ? (
                    rows(showAll ? recent : recent.slice(0, 5))
                  ) : (
                    <p>No other payments yet.</p>
                  )}
                  {recent.length > 5 && (
                    <Button variant="outline" onClick={() => setShowAll(!showAll)}>
                      {showAll ? "Show fewer payments" : "Show all payments"}
                    </Button>
                  )}
                </DashboardPanel>
              </>
            )
          )}
          <div className="flex flex-wrap items-start gap-x-6 gap-y-3 text-sm">
            {prepare && (
              <button className="underline" disabled={busy} onClick={() => setArea("setup")}>
                Payment settings
              </button>
            )}
            <button className="underline" disabled={busy} onClick={() => setArea("statements")}>
              Earnings statements
            </button>
            <Link className="underline" href="/dashboard/my-pay">
              My pay and payments
            </Link>
            <details>
              <summary className="cursor-pointer">Help</summary>
              <button className="mt-3 underline" disabled={busy} onClick={() => setArea("demo")}>
                Practice a transfer
              </button>
            </details>
          </div>
        </>
      ) : (
        <>
          <div>
            <Button variant="outline" disabled={busy} onClick={() => setArea("home")}>
              Back to payments
            </Button>
          </div>
          {area === "setup" ? (
            <FinanceSetup line={line} salary={salary} />
          ) : area === "demo" ? (
            <TransferDemo />
          ) : area === "statements" ? (
            <DashboardPanel
              title="Agent and Client earnings statements"
              description="Settled commissions, referral rewards and contest prizes with the TDS and GST withheld, by week, month or financial year."
            >
              <StatementWorkspace line={line} />
            </DashboardPanel>
          ) : (
            <>
              {payroll && prepare && (
                <AttendanceMonthPanel month={month} onChanged={() => setRevision((x) => x + 1)} />
              )}
              {payroll && prepare && (
                <TeamRequestsPanel
                  line={line}
                  month={month}
                  onChanged={() => setRevision((x) => x + 1)}
                />
              )}
              <DashboardPanel title={payroll ? "Prepare salaries" : "Prepare other payments"}>
                <form
                  className="grid max-w-sm gap-5"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void open();
                  }}
                >
                  {!payroll && (
                    <label className="grid gap-2">
                      What are you paying?
                      <select
                        className={selectClass}
                        value={category}
                        onChange={(e) => setCategory(e.target.value as Category)}
                      >
                        {Object.entries(categories)
                          .filter(([v]) => v !== "salary")
                          .map(([v, label]) => (
                            <option key={v} value={v}>
                              {label}
                            </option>
                          ))}
                      </select>
                    </label>
                  )}
                  <label className="grid gap-2">
                    {payroll ? "Completed attendance month" : "Payment month"}
                    <Input
                      type="month"
                      required
                      value={month}
                      onChange={(e) => setMonth(e.target.value)}
                    />
                  </label>
                  <Button disabled={busy} type="submit">
                    Review payments
                  </Button>
                  {payroll &&
                    list.some(
                      (r) =>
                        r.category === "salary" &&
                        r.month === month + "-01" &&
                        r.state === "approved",
                    ) && (
                      <Button
                        type="button"
                        variant="outline"
                        disabled={busy}
                        onClick={() => void open(undefined, true)}
                      >
                        Prepare additional salaries
                      </Button>
                    )}
                </form>
              </DashboardPanel>
            </>
          )}
        </>
      )}
    </DashboardPage>
  );
}
