"use client";
import * as React from "react";
import { ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { formatPaise } from "@/lib/format";
import { finance, message, type FinanceSchema, type Line } from "./finance-client";

export type AttendanceBreakdown = FinanceSchema["AttendanceBreakdown"];

/** Own month without ``userId``; another person's needs the department's payroll grant. */
export function breakdownPath(line: Line | null, month: string, userId?: string, payslipId?: string): string {
  const query = new URLSearchParams();
  if (line) query.set("line", line);
  query.set("month", month.slice(0, 7) + "-01");
  if (userId) query.set("user_id", userId);
  if (payslipId) query.set("payslip_id", payslipId);
  return "/attendance-breakdown?" + query.toString();
}

function days(value: number): string {
  return String(Number(value.toFixed(2)));
}

function dayLabel(day: string): string {
  return new Date(day + "T00:00:00Z").toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
}

function lossText(units: number | null | undefined): string {
  if (units == null) return "Not recorded";
  if (!units) return "0 days";
  return `${days(units / 4)} day (${units} of 4 quarters)`;
}

/** The figures behind the prorated base salary and allowances for one month. */
export function AttendanceBreakdownView({ breakdown }: { breakdown: AttendanceBreakdown }) {
  const b = breakdown;
  const employed = (b.days ?? []).filter((d) => d.employed);
  const components = b.components ?? [];
  const changesRate = components.some((component) => (component.periods?.length ?? 0) > 1);
  const archivedTotalsOnly = Boolean(b.payslip_id && !employed.length);
  return (
    <div className="space-y-4 text-sm">
      <p className="font-medium">{b.payslip_id ? `Issued payslip PAY-${b.payslip_id}` : b.closed ? "Closed attendance month" : "Provisional attendance month"}</p>
      {Boolean(b.summary?.length) && <section aria-label="Monthly totals by attendance code" className="divide-y rounded-md border px-3">
        {b.summary?.map((row) => (
          <details key={row.code + row.label} className="py-2">
            <summary className="cursor-pointer rounded-sm py-1 focus-visible:outline-ring">
              <strong>{row.code}</strong> · {row.label} · {row.dates?.length ?? 0} dates · {days((row.lop_units ?? 0) / 4)} days LOP
            </summary>
            <div className="space-y-1 pb-1 pl-4 text-muted-foreground">
              <p>{row.rule}</p>
              <p>Monthly allowance: {row.allowance == null ? "No monthly quota" : row.allowance} · Used: {row.used ?? 0} {row.unit}
                {row.allowance != null && <> · Remaining: {Math.max(0, row.allowance - (row.used ?? 0))}</>}
              </p>
              <p>Dates: {row.dates?.length ? row.dates.map(dayLabel).join(", ") : "0"}</p>
            </div>
          </details>
        ))}
      </section>}
      {!archivedTotalsOnly && <div className="max-h-72 overflow-y-auto rounded-md border">
        <table className="w-full text-left">
          <caption className="sr-only">Attendance by day</caption>
          <thead className="sticky top-0 bg-background">
            <tr>
              <th scope="col" className="px-2 py-1">
                Day
              </th>
              <th scope="col" className="px-2 py-1">
                Code
              </th>
              <th scope="col" className="px-2 py-1">
                Loss of pay
              </th>
            </tr>
          </thead>
          <tbody>
            {employed.map((d) => (
              <tr key={d.day} className={d.sunday ? "text-muted-foreground" : undefined}>
                <th scope="row" className="px-2 py-1 font-normal">
                  {dayLabel(d.day)}
                </th>
                <td className="px-2 py-1">{d.codes?.length ? d.codes.join(", ") : "Not recorded"}
                  {d.explanation && <small className="block text-muted-foreground">{d.explanation}</small>}</td>
                <td className="px-2 py-1">{lossText(d.lop_units)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>}
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">
        <div>
          <dt className="text-muted-foreground">Working days</dt>
          <dd className="font-semibold">{archivedTotalsOnly && !b.working_days ? "Not recorded" : b.working_days}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Payable days</dt>
          <dd className="font-semibold">{archivedTotalsOnly && !b.working_days ? "Not recorded" : b.payable_days}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Loss of pay</dt>
          <dd className="font-semibold">{days(b.lop_days)} days</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Paid days</dt>
          <dd className="font-semibold">{archivedTotalsOnly && !b.working_days ? "Not recorded" : days(b.paid_days)}</dd>
        </div>
      </dl>
      {!archivedTotalsOnly && (changesRate ? <p>
        Each salary rate applies to its own dates. Add the amounts for those dates and round the
        component total to the nearest paisa. Sundays are outside the working days.
      </p> : <p>
        Paid amount = monthly amount × ({b.payable_days} payable days × 4 − {b.lop_units}{" "}
        loss-of-pay quarters) ÷ ({b.working_days} working days × 4), rounded to the nearest paisa.
        Sundays are outside the working days.
      </p>)}
      {b.issue && (
        <p role="alert" className="text-destructive">
          {b.issue}
        </p>
      )}
      {components.length > 0 && (
        <table className="w-full text-left">
          <caption className="sr-only">Prorated salary components</caption>
          <thead>
            <tr>
              <th scope="col">Component</th>
              {!archivedTotalsOnly && <th scope="col" className="text-right">
                Monthly
              </th>}
              <th scope="col" className="text-right">
                Paid this month
              </th>
            </tr>
          </thead>
          <tbody>
            {components.map((c) => (
              <tr key={c.key}>
                <th scope="row" className="font-normal">
                  {c.label}
                </th>
                {!archivedTotalsOnly && <td className="text-right">{formatPaise(c.monthly_paise)}</td>}
                <td className="text-right">{b.issue && !b.closed ? "Pending" : formatPaise(c.paid_paise)}
                  {Boolean(c.periods?.length) && <small className="block text-muted-foreground">
                    {c.periods?.map((period) =>
                      `${dayLabel(period.start)}–${dayLabel(period.end)}: ${formatPaise(period.monthly_paise)} × ${days(period.paid_quarters / 4)} ÷ ${b.working_days}`
                    ).join(" + ")}
                  </small>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

/**
 * "View attendance calculation": loads the month on open. Reused by the payroll
 * review (another person, with ``userId``) and the staff member's own pay.
 */
export function AttendanceBreakdownDialog({
  line,
  month,
  userId,
  payslipId,
  name,
  children = "View attendance calculation",
  triggerClassName = "h-auto p-0",
  triggerLabel,
}: {
  line: Line | null;
  month: string;
  userId?: string;
  payslipId?: string;
  name?: string;
  /** Trigger content; the payslip uses its base salary label. */
  children?: React.ReactNode;
  triggerClassName?: string;
  /** Accessible name when the trigger shows a bare label. */
  triggerLabel?: string;
}) {
  const [open, setOpen] = React.useState(false);
  const [data, setData] = React.useState<AttendanceBreakdown>();
  const [error, setError] = React.useState("");
  React.useEffect(() => {
    if (!open) return;
    let live = true;
    setData(undefined);
    setError("");
    finance<AttendanceBreakdown>(breakdownPath(line, month, userId, payslipId))
      .then((result) => {
        if (live) setData(result);
      })
      .catch((e) => {
        if (live) setError(message(e));
      });
    return () => {
      live = false;
    };
  }, [open, line, month, userId, payslipId]);
  const who = name ?? data?.name;
  const period = new Date(month.slice(0, 7) + "-01T00:00:00Z").toLocaleDateString("en-IN", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
  return (
    // DialogTrigger gives the dialog its trigger, so focus returns to it on close.
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button
          type="button"
          size="sm"
          variant="link"
          className={triggerClassName}
          aria-label={triggerLabel}
        >
          {children}
          <ChevronRight aria-hidden className="size-4" />
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-[min(64rem,calc(100vw-3rem))]">
        <DialogHeader>
          <DialogTitle>Attendance calculation · {period}</DialogTitle>
          <DialogDescription>
            {who && <span className="block font-medium text-foreground">{who}</span>}
            {payslipId ? "The attendance and salary figures saved with this payslip." :
              "How attendance and loss of pay set this month’s base salary and prorated allowances."}
          </DialogDescription>
        </DialogHeader>
        {error ? (
          <p role="alert" className="text-destructive">
            {error}
          </p>
        ) : data ? (
          <AttendanceBreakdownView breakdown={data} />
        ) : (
          <p role="status">Loading attendance…</p>
        )}
      </DialogContent>
    </Dialog>
  );
}
