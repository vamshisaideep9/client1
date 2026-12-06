"use client";
import * as React from "react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { ContextHelp } from "@/components/ui/context-help";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { formatPaise } from "@/lib/format";
import { SPECIAL_ALLOWANCES, percentToBps, rupeesToPaise, type SpecialAllowance } from "@/lib/payroll";
import { finance, message, selectClass, type FinanceSchema, type Line } from "./finance-client";
import { SalaryAdvancesPanel } from "./salary-advances";
import { StatutoryDetailsPanel } from "./statutory-details";
import { TdsSettingsPanel } from "./tds-settings";

const ROLE_LABELS: Record<string, string> = {
  employee: "Officer",
  telecaller: "Telecaller",
  sub_admin: "Sub Admin",
};
const STANDING_FIELDS = [
  ["provident_fund_paise", "Provident Fund"],
  ["gratuity_paise", "Gratuity"],
  ["professional_tax_paise", "Professional Tax"],
  ["esi_paise", "ESI (fixed amount)"],
] as const;
type StandingKey = (typeof STANDING_FIELDS)[number][0];
const ALLOWANCE_KEYS = Object.keys(SPECIAL_ALLOWANCES) as SpecialAllowance[];
const NO_ALLOWANCES = Object.fromEntries(ALLOWANCE_KEYS.map((k) => [k, ""])) as Record<
  SpecialAllowance,
  string
>;

export function FinanceSetup({ line, salary }: { line: Line; salary: boolean }) {
  const [people, setPeople] = React.useState<FinanceSchema["PayrollEmployee"][]>([]);
  const [standing, setStanding] = React.useState<Record<StandingKey, string>>({
    provident_fund_paise: "",
    gratuity_paise: "",
    professional_tax_paise: "",
    esi_paise: "",
  });
  const [tdsRate, setTdsRate] = React.useState("");
  const [esiRate, setEsiRate] = React.useState("");
  const [gstRate, setGstRate] = React.useState("");
  const [allowances, setAllowances] = React.useState<Record<SpecialAllowance, string>>(NO_ALLOWANCES);
  const [designation, setDesignation] = React.useState("");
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
        ? finance<FinanceSchema["PayrollEmployee"][]>("/employees?line=" + line)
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
    const fixed = Object.fromEntries(
      STANDING_FIELDS.map(([key]) => [key, rupeesToPaise(standing[key])]),
    ) as Record<StandingKey, number | null>;
    const tds_bps = percentToBps(tdsRate);
    const esi_bps = percentToBps(esiRate);
    const gst_bps = percentToBps(gstRate);
    const allowancePaise = ALLOWANCE_KEYS.map((key) => [key, rupeesToPaise(allowances[key])] as const);
    if (
      Object.values(fixed).some((v) => v === null) ||
      allowancePaise.some(([, v]) => v === null) ||
      tds_bps === null ||
      esi_bps === null ||
      gst_bps === null
    ) {
      setFeedback("Enter amounts in rupees and rates between 0 and 100%.");
      return;
    }
    if (fixed.esi_paise && esi_bps) {
      setFeedback("Enter ESI as a rate or an amount, not both.");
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
          components: Object.fromEntries([
            ...parts.map((p) => [p.name.trim(), Math.round(Number(p.rupees) * 100)]),
            // Special allowances are prorated by attendance like the base salary.
            ...allowancePaise.filter(([, v]) => v),
          ]),
          ...fixed,
          tds_bps,
          esi_bps,
          gst_bps,
        },
      });
      setFeedback("Effective-dated salary structure saved.");
    } catch (err) {
      setFeedback(message(err));
    } finally {
      setBusy(false);
    }
  }
  const chosen = people.find((p) => p.id === staff);
  async function saveDesignation() {
    setBusy(true);
    try {
      await finance("/employees/" + staff + "/designation?line=" + line, {
        method: "PUT",
        body: { designation: designation.trim() || null },
      });
      setFeedback("Designation saved for payslips.");
      reload();
    } catch (err) {
      setFeedback(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <TdsSettingsPanel line={line} />
      {salary && (
        <DashboardPanel
          title="Employee salary structure"
          action={
            <ContextHelp label="salary structures">
              Select an employee and an effective month. Payroll uses these recurring earnings,
              allowances and deductions to prepare the monthly salary draft.
            </ContextHelp>
          }
        >
          <form onSubmit={save} className="space-y-3">
            <label className="grid gap-1">
              Employee
              <select
                className={selectClass}
                value={staff}
                required
                onChange={(e) => {
                  setStaff(e.target.value);
                  setDesignation(people.find((p) => p.id === e.target.value)?.designation ?? "");
                }}
              >
                <option value="">Choose an enrolled employee</option>
                {people.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} · {ROLE_LABELS[p.role] ?? p.role}
                  </option>
                ))}
              </select>
            </label>
            {chosen && (
              <div className="flex flex-wrap items-end gap-2">
                <label className="grid gap-1">
                  Designation on payslips
                  <Input
                    maxLength={80}
                    value={designation}
                    placeholder="For example, Senior Loan Officer"
                    onChange={(e) => setDesignation(e.target.value)}
                  />
                </label>
                <Button
                  type="button"
                  variant="outline"
                  disabled={busy || designation.trim() === (chosen.designation ?? "")}
                  onClick={() => void saveDesignation()}
                >
                  Save designation
                </Button>
              </div>
            )}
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
            <fieldset className="grid gap-3 sm:grid-cols-3">
              <legend className="mb-1 font-semibold">Special allowances</legend>
              {ALLOWANCE_KEYS.map((key) => (
                <label key={key} className="grid gap-1">
                  {SPECIAL_ALLOWANCES[key]} (₹ a month)
                  <Input
                    type="number"
                    min="0"
                    step=".01"
                    value={allowances[key]}
                    onChange={(e) => setAllowances({ ...allowances, [key]: e.target.value })}
                  />
                </label>
              ))}
              <p className="text-sm text-muted-foreground sm:col-span-3">
                Structure allowances are prorated by attendance like the base salary. A one-off
                amount for a month is entered in that month&apos;s payroll run instead.
              </p>
            </fieldset>
            <fieldset className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <legend className="mb-1 font-semibold">Standing monthly deductions</legend>
              {STANDING_FIELDS.map(([key, label]) => (
                <label key={key} className="grid gap-1">
                  {label} (₹)
                  <Input
                    type="number"
                    min="0"
                    step=".01"
                    value={standing[key]}
                    onChange={(e) => setStanding({ ...standing, [key]: e.target.value })}
                  />
                </label>
              ))}
              {(
                [
                  ["ESI (% of Gross Salary)", esiRate, setEsiRate],
                  ["TDS (% of Gross Salary)", tdsRate, setTdsRate],
                  ["GST (% of Gross Salary)", gstRate, setGstRate],
                ] as const
              ).map(([label, value, set]) => (
                <label key={label} className="grid gap-1">
                  {label}
                  <Input
                    type="number"
                    min="0"
                    max="100"
                    step=".01"
                    value={value}
                    onChange={(e) => set(e.target.value)}
                  />
                </label>
              ))}
              <p className="text-sm text-muted-foreground sm:col-span-2 lg:col-span-4">
                These amounts are pre-filled in every payroll run from this date. The Account
                Manager can change them in a run with a reason. ESI is a rate or a fixed amount
                (default 0); ESI, TDS and GST rates apply to Gross Salary without any advance.
                Net Salary = Gross Salary − PF − Gratuity − Professional Tax − ESI − TDS − GST −
                Income Tax − Advance Recovery.
              </p>
            </fieldset>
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
                {formatPaise(
                  parts.reduce((v, p) => v + Math.round(Number(p.rupees) * 100), 0) +
                    ALLOWANCE_KEYS.reduce((v, k) => v + (rupeesToPaise(allowances[k]) ?? 0), 0),
                )}
              </strong>
              <Button disabled={busy}>Save salary structure</Button>
            </div>
          </form>
        </DashboardPanel>
      )}
      {salary && <StatutoryDetailsPanel line={line} people={people} />}
      {salary && <SalaryAdvancesPanel line={line} people={people} />}
      <DashboardPanel
        title="Beneficiary verification"
        action={
          <ContextHelp label="beneficiary verification">
            A recipient submits their destination in Settings. Confirm the details against your
            approved records before the recipient can be included in a payment.
          </ContextHelp>
        }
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
