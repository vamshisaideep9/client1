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
  const [area, setArea] = React.useState<"bulk" | "salary" | "setup" | "demo">("bulk");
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
  const tab = area === "salary" && !salary ? "bulk" : area;
  return (
    <DashboardPage>
      <DashboardHeader
        title="Payments"
        description="Prepare payment runs, review approvals and follow each transfer."
        actions={<Link href="/dashboard/my-pay">My pay and payments</Link>}
      />
      <div className="flex flex-wrap items-end gap-3">
        <label className="grid gap-1 text-sm">
          Department
          <select
            className={selectClass}
            value={line}
            onChange={(e) => setLine(e.target.value as Line)}
          >
            {lines.map((l) => (
              <option key={l} value={l}>
                {ACCESS_LINES[l]}
              </option>
            ))}
          </select>
        </label>
        {(["bulk", "salary", "setup", "demo"] as const)
          .filter((t) => t === "bulk" || t === "demo" || (t === "salary" ? salary : prepare))
          .map((t) => (
            <Button
              key={t}
              variant={tab === t ? "default" : "outline"}
              aria-pressed={tab === t}
              onClick={() => setArea(t)}
            >
              {t === "bulk"
                ? "Bulk payments"
                : t === "salary"
                  ? "Payroll"
                  : t === "demo"
                    ? "Transfer demo"
                    : "Payment setup"}
            </Button>
          ))}
      </div>
      {tab === "demo" ? (
        <TransferDemo />
      ) : tab === "setup" ? (
        <FinanceSetup key={line} line={line} salary={salary} />
      ) : (
        <Queue
          key={line + tab}
          line={line}
          payroll={tab === "salary"}
          admin={admin}
          prepare={prepare}
        />
      )}
    </DashboardPage>
  );
}
function Queue({
  line,
  payroll,
  admin,
  prepare,
}: {
  line: Line;
  payroll: boolean;
  admin: boolean;
  prepare: boolean;
}) {
  const [list, setList] = React.useState<Run[]>([]);
  const [detail, setDetail] = React.useState<Detail>();
  const [category, setCategory] = React.useState<Category>(payroll ? "salary" : "commission");
  const [month, setMonth] = React.useState(lastMonth);
  const [filter, setFilter] = React.useState<"all" | "mine" | "review">("all");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState("");
  const [revision, setRevision] = React.useState(0);
  const [loading, setLoading] = React.useState(true);
  React.useEffect(() => {
    let live = true;
    setLoading(true);
    finance<Run[]>("/runs?line=" + line + "&payroll=" + payroll)
      .then((v) => {
        if (live) setList(v);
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
  }, [line, payroll, revision]);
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
                : { category, business_line: line, month: month + "-01", supplemental },
            }),
      );
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  if (detail)
    return (
      <RunReview
        key={detail.run.id}
        initial={detail}
        admin={admin}
        prepare={prepare}
        back={() => {
          setDetail(undefined);
          setRevision((x) => x + 1);
        }}
      />
    );
  const visible = list.filter(
    (r) =>
      filter === "all" ||
      (filter === "mine"
        ? (r.mine || !r.owner_id) && r.state === "draft"
        : r.state === "submitted"),
  );
  return (
    <>
      {payroll && prepare && (
        <AttendanceMonthPanel month={month} onChanged={() => setRevision((x) => x + 1)} />
      )}
      {payroll && prepare && (
        <TeamRequestsPanel line={line} month={month} onChanged={() => setRevision((x) => x + 1)} />
      )}
      {prepare && (
        <DashboardPanel
          title="Available to claim"
          description={
            payroll
              ? "Choose a completed attendance month. A generated draft becomes yours when you claim it; an owned run opens with its current owner."
              : "Choose the earning category and accounting period. A shared draft opens with its current owner."
          }
        >
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              void open();
            }}
          >
            {!payroll && (
              <label className="grid gap-1">
                Category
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
            <label className="grid gap-1">
              Pay month
              <Input
                type="month"
                required
                value={month}
                onChange={(e) => setMonth(e.target.value)}
              />
            </label>
            <Button disabled={busy} type="submit">
              Claim or open run
            </Button>
            {payroll && list.some((r) => r.month === month + "-01" && r.state === "approved") && (
              <Button
                type="button"
                variant="outline"
                disabled={busy}
                onClick={() => void open(undefined, true)}
              >
                Open supplemental payroll
              </Button>
            )}
          </form>
        </DashboardPanel>
      )}
      <DashboardPanel title="Payment runs">
        <div className="mb-4 flex flex-wrap gap-2">
          {(["mine", "review", "all"] as const).map((v) => (
            <Button
              size="sm"
              variant={filter === v ? "default" : "outline"}
              key={v}
              onClick={() => setFilter(v)}
            >
              {v === "mine" ? "My drafts" : v === "review" ? "Awaiting approval" : "Team activity"}
            </Button>
          ))}
        </div>
        {loading ? (
          <p role="status">Loading payment runs…</p>
        ) : !visible.length ? (
          <p>No runs in this queue.</p>
        ) : (
          <ul className="divide-y">
            {visible.map((run) => (
              <li className="flex flex-wrap items-center justify-between gap-3 py-3" key={run.id}>
                <div>
                  <strong>
                    {categories[run.category]} · {run.month.slice(0, 7)}
                  </strong>
                  <p>
                    {run.owner_name} ·{" "}
                    {run.state === "submitted"
                      ? "Awaiting Admin approval"
                      : run.state === "approved"
                        ? "Authorized for release"
                        : run.owner_id
                          ? "Draft"
                          : "Generated draft awaiting a manager"}
                  </p>
                  <small>
                    {run.count} payment items · {formatPaise(run.total_paise)}
                  </small>
                </div>
                <div className="flex flex-wrap gap-2">
                  {prepare && !run.owner_id && run.state === "draft" && (
                    <Button disabled={busy} onClick={() => void open(run, false, true)}>
                      Claim draft
                    </Button>
                  )}
                  <Button variant="outline" disabled={busy} onClick={() => void open(run)}>
                    View run
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </DashboardPanel>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
