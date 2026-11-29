"use client";
import * as React from "react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { formatPaise } from "@/lib/format";
import { finance, message, selectClass, type FinanceSchema, type Line } from "./finance-client";

export function FinanceSetup({ line, salary }: { line: Line; salary: boolean }) {
  const [people, setPeople] = React.useState<FinanceSchema["FinancePerson"][]>([]);
  const [destinations, setDest] = React.useState<FinanceSchema["BeneficiaryRead"][]>([]);
  const [staff, setStaff] = React.useState("");
  const [day, setDay] = React.useState("");
  const [opening, setOpening] = React.useState("");
  const [withheld, setWithheld] = React.useState("");
  const [parts, setParts] = React.useState<{ name: string; rupees: string }[]>([
    { name: "Basic", rupees: "" },
  ]);
  const [busy, setBusy] = React.useState(false);
  const [feedback, setFeedback] = React.useState("");
  const [refresh, reload] = React.useReducer((x) => x + 1, 0);
  React.useEffect(() => {
    let current = true;
    Promise.all([
      finance<FinanceSchema["BeneficiaryRead"][]>("/beneficiaries?line=" + line),
      salary
        ? finance<FinanceSchema["FinancePerson"][]>("/employees?line=" + line)
        : Promise.resolve([]),
    ])
      .then(([b, p]) => {
        if (current) {
          setPeople(p);
          setDest(b);
        }
      })
      .catch((e) => {
        if (current) setFeedback(message(e));
      });
    return () => {
      current = false;
    };
  }, [line, salary, refresh]);
  const [checking, setChecking] = React.useState<string>();
  const [confirmAccount, setConfirmAccount] = React.useState("");
  const [confirmIfsc, setConfirmIfsc] = React.useState("");
  async function verify(v: FinanceSchema["BeneficiaryRead"]) {
    setBusy(true);
    try {
      await finance("/beneficiaries/" + v.id + "/verify/" + v.version + "?line=" + line, {
        method: "POST",
        body: {
          method: v.method,
          destination:
            v.method === "bank_account"
              ? { account_number: confirmAccount, ifsc: confirmIfsc }
              : v.method === "vpa"
                ? { vpa: confirmAccount }
                : {},
        },
      });
      setConfirmAccount("");
      setConfirmIfsc("");
      setChecking(undefined);
      reload();
      setFeedback("Destination verified.");
    } catch (e) {
      setFeedback(message(e));
    } finally {
      setBusy(false);
    }
  }
  async function save(e: React.FormEvent) {
    e.preventDefault();
    const names = parts.map((p) => p.name.trim());
    if (new Set(names).size !== names.length) {
      setFeedback("Give each salary component a distinct name.");
      return;
    }
    setBusy(true);
    try {
      await finance("/salaries?line=" + line, {
        method: "POST",
        body: {
          staff_id: staff,
          effective_from: day,
          opening_earnings: opening ? Math.round(Number(opening) * 100) : null,
          opening_deductions: withheld ? Math.round(Number(withheld) * 100) : null,
          components: Object.fromEntries(
            parts.map((p) => [p.name.trim(), Math.round(Number(p.rupees) * 100)]),
          ),
        },
      });
      setFeedback("Effective-dated salary structure saved.");
    } catch (err) {
      setFeedback(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {salary && (
        <DashboardPanel title="Employee salary structure">
          <form onSubmit={save} className="space-y-3">
            <label className="grid gap-1">
              Employee
              <select
                className={selectClass}
                value={staff}
                required
                onChange={(e) => setStaff(e.target.value)}
              >
                <option value="">Choose an enrolled employee</option>
                {people.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="grid gap-1">
              Effective from
              <Input type="date" required value={day} onChange={(e) => setDay(e.target.value)} />
            </label>
            <details>
              <summary>Year-to-date opening balances</summary>
              <p>
                Enter accountant-reviewed totals earned before the first payroll of this financial
                year.
              </p>
              <label>
                Prior earnings (₹)
                <Input
                  type="number"
                  min="0"
                  step=".01"
                  value={opening}
                  onChange={(e) => setOpening(e.target.value)}
                />
              </label>
              <label>
                Prior deductions (₹)
                <Input
                  type="number"
                  min="0"
                  step=".01"
                  value={withheld}
                  onChange={(e) => setWithheld(e.target.value)}
                />
              </label>
            </details>
            {parts.map((part, i) => (
              <div className="flex flex-wrap gap-3" key={i}>
                <label>
                  Salary component
                  <Input
                    required
                    maxLength={60}
                    value={part.name}
                    onChange={(e) =>
                      setParts(parts.map((p, j) => (i === j ? { ...p, name: e.target.value } : p)))
                    }
                  />
                </label>
                <label>
                  Monthly amount (₹)
                  <Input
                    type="number"
                    min="0"
                    step=".01"
                    required
                    value={part.rupees}
                    onChange={(e) =>
                      setParts(
                        parts.map((p, j) => (i === j ? { ...p, rupees: e.target.value } : p)),
                      )
                    }
                  />
                </label>
                {parts.length > 1 && (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => setParts(parts.filter((_, j) => i !== j))}
                  >
                    Remove component
                  </Button>
                )}
              </div>
            ))}
            <div className="flex flex-wrap items-center gap-3">
              <Button
                type="button"
                variant="outline"
                onClick={() => setParts([...parts, { name: "", rupees: "" }])}
              >
                Add component
              </Button>
              <strong>
                Monthly total{" "}
                {formatPaise(parts.reduce((v, p) => v + Math.round(Number(p.rupees) * 100), 0))}
              </strong>
              <Button disabled={busy}>Save salary structure</Button>
            </div>
          </form>
        </DashboardPanel>
      )}
      <DashboardPanel
        title="Beneficiary verification"
        description="Verify the recipient and destination against Finance’s approved records before confirming."
      >
        {!destinations.length ? (
          <p>No submitted destinations in this department.</p>
        ) : (
          <ul className="divide-y">
            {destinations.map((v) => (
              <li key={v.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <div>
                  <strong>{v.name}</strong>
                  <p>{v.hint}</p>
                </div>
                {v.verified ? (
                  "Verified"
                ) : checking === v.version ? (
                  <form
                    className="grid gap-2"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void verify(v);
                    }}
                  >
                    {v.method !== "cheque" && (
                      <label>
                        {v.method === "vpa" ? "Verified UPI ID" : "Verified account number"}
                        <Input
                          autoComplete="off"
                          required
                          value={confirmAccount}
                          onChange={(e) => setConfirmAccount(e.target.value)}
                        />
                      </label>
                    )}
                    {v.method === "bank_account" && (
                      <label>
                        Verified IFSC
                        <Input
                          autoComplete="off"
                          required
                          value={confirmIfsc}
                          onChange={(e) => setConfirmIfsc(e.target.value)}
                        />
                      </label>
                    )}
                    <Button disabled={busy}>Confirm verified details</Button>
                  </form>
                ) : (
                  <Button
                    variant="outline"
                    disabled={busy}
                    onClick={() => {
                      setChecking(v.version);
                      setConfirmAccount("");
                      setConfirmIfsc("");
                    }}
                  >
                    Verify destination
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </DashboardPanel>
      {feedback && <p role="status">{feedback}</p>}
    </>
  );
}
