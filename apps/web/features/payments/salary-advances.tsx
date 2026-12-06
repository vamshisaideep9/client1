"use client";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ContextHelp } from "@/components/ui/context-help";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { formatPaise } from "@/lib/format";
import { rupeesToPaise } from "@/lib/payroll";
import { finance, message, selectClass, type FinanceSchema, type Line } from "./finance-client";

type Advance = FinanceSchema["SalaryAdvanceRead"];
type Person = FinanceSchema["PayrollEmployee"];

const STATUS: Record<Advance["status"], string> = {
  scheduled: "Scheduled",
  recovering: "Paid · recovering",
  recovered: "Recovered",
  cancelled: "Cancelled",
};

function monthText(day: string) {
  return new Date(day.slice(0, 7) + "-01T00:00:00Z").toLocaleDateString("en-IN", {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

function CancelAdvance({ advance, onDone }: { advance: Advance; onDone: (text: string) => void }) {
  const [open, setOpen] = React.useState(false);
  const [note, setNote] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  if (!open)
    return (
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
        Cancel advance
      </Button>
    );
  return (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        try {
          await finance("/advances/" + advance.id + "/cancel", {
            method: "POST",
            body: { note: note.trim() },
          });
          onDone("Advance cancelled.");
        } catch (err) {
          onDone(message(err));
        } finally {
          setBusy(false);
        }
      }}
    >
      <label className="grid gap-1 text-sm">
        Reason for cancelling
        <Input required maxLength={240} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <Button size="sm" disabled={busy || !note.trim()}>
        Confirm cancel
      </Button>
      <Button type="button" size="sm" variant="ghost" onClick={() => setOpen(false)}>
        Keep advance
      </Button>
    </form>
  );
}

/**
 * Account Manager salary advances: paid once as an "Advance" earning in the paid
 * month's payroll, then recovered by a fixed monthly installment, never more
 * than what is outstanding. The balance falls only when a payroll is approved.
 */
export function SalaryAdvancesPanel({ line, people }: { line: Line; people: Person[] }) {
  const [rows, setRows] = React.useState<Advance[]>();
  const [staff, setStaff] = React.useState("");
  const [amount, setAmount] = React.useState("");
  const [installment, setInstallment] = React.useState("");
  const [paidMonth, setPaidMonth] = React.useState("");
  const [startMonth, setStartMonth] = React.useState("");
  const [note, setNote] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [feedback, setFeedback] = React.useState("");
  const [refresh, reload] = React.useReducer((x) => x + 1, 0);
  React.useEffect(() => {
    let live = true;
    finance<Advance[]>("/advances?line=" + line)
      .then((data) => {
        if (live) setRows(data);
      })
      .catch((e) => {
        if (live) setFeedback(message(e));
      });
    return () => {
      live = false;
    };
  }, [line, refresh]);
  const amountPaise = rupeesToPaise(amount);
  const installmentPaise = rupeesToPaise(installment);
  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (!amountPaise || !installmentPaise) {
      setFeedback("Enter the advance and the monthly recovery in rupees.");
      return;
    }
    setBusy(true);
    try {
      await finance("/advances?line=" + line, {
        method: "POST",
        body: {
          staff_id: staff,
          amount_paise: amountPaise,
          paid_month: paidMonth + "-01",
          recovery_start_month: startMonth + "-01",
          installment_paise: installmentPaise,
          note: note.trim(),
        },
      });
      setAmount("");
      setInstallment("");
      setNote("");
      setFeedback("Advance recorded. It is paid with that month's payroll.");
      reload();
    } catch (err) {
      setFeedback(message(err));
    } finally {
      setBusy(false);
    }
  }
  const months =
    amountPaise && installmentPaise ? Math.ceil(amountPaise / installmentPaise) : undefined;
  return (
    <DashboardPanel
      title="Salary advances"
      action={
        <ContextHelp label="salary advances">
          Select the month to pay the advance, when recovery begins and the monthly instalment.
          Payroll tracks how much the employee still owes.
        </ContextHelp>
      }
      description="Paid as an Advance earning in the chosen month's payroll and recovered monthly from the next payroll on."
    >
      <form onSubmit={create} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label className="grid gap-1">
          Employee
          <select
            className={selectClass}
            required
            value={staff}
            onChange={(e) => setStaff(e.target.value)}
          >
            <option value="">Choose an enrolled employee</option>
            {people.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} · {p.staff_code}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1">
          Advance amount (₹)
          <Input
            type="number"
            min="1"
            step=".01"
            required
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
          />
        </label>
        <label className="grid gap-1">
          Paid with payroll of
          <Input
            type="month"
            required
            value={paidMonth}
            onChange={(e) => setPaidMonth(e.target.value)}
          />
        </label>
        <label className="grid gap-1">
          Recover from payroll of
          <Input
            type="month"
            required
            min={paidMonth || undefined}
            value={startMonth}
            onChange={(e) => setStartMonth(e.target.value)}
          />
        </label>
        <label className="grid gap-1">
          Monthly recovery (₹)
          <Input
            type="number"
            min="1"
            step=".01"
            required
            value={installment}
            onChange={(e) => setInstallment(e.target.value)}
          />
        </label>
        <label className="grid gap-1">
          Note
          <Input required maxLength={240} value={note} onChange={(e) => setNote(e.target.value)} />
        </label>
        <div className="flex flex-wrap items-center gap-3 sm:col-span-2 lg:col-span-3">
          {months && <span>Recovered over {months} monthly payroll(s).</span>}
          <Button disabled={busy}>Record advance</Button>
        </div>
      </form>
      {rows === undefined ? (
        <p role="status">Loading advances…</p>
      ) : !rows.length ? (
        <p className="mt-3">No salary advances in this department.</p>
      ) : (
        <ul className="mt-3 divide-y" aria-label="Salary advances">
          {rows.map((a) => (
            <li key={a.id} className="flex flex-wrap items-start justify-between gap-2 py-3">
              <div>
                <strong>
                  {a.name} · {formatPaise(a.amount_paise)}
                </strong>
                <p>
                  Paid {monthText(a.paid_month)} · recovery {formatPaise(a.installment_paise)} a
                  month from {monthText(a.recovery_start_month)}
                </p>
                <p>
                  {STATUS[a.status]} · outstanding {formatPaise(a.outstanding_paise)} · recovered{" "}
                  {formatPaise(a.recovered_paise)}
                </p>
                <p className="text-sm text-muted-foreground">{a.cancel_note ?? a.note}</p>
              </div>
              {a.status === "scheduled" && (
                <CancelAdvance
                  advance={a}
                  onDone={(text) => {
                    setFeedback(text);
                    reload();
                  }}
                />
              )}
            </li>
          ))}
        </ul>
      )}
      {feedback && <p role="status">{feedback}</p>}
    </DashboardPanel>
  );
}
