"use client";

import * as React from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import type { ApiResponse } from "@/lib/api/client";
import { focusFirstInvalidField } from "@/lib/form-validation";
import { LoanField, loanFieldIssue } from "./loan-field";
import { debtTotals, loanIssues, type Intake, type Update, type Details } from "./loan-information";

const grid = "grid gap-3 sm:grid-cols-2";
const group = "min-w-0 space-y-3 border-t border-border pt-3";
const types = {
  pl: "Personal loan",
  bl: "Business loan",
  hl: "Home loan",
  lap: "Loan against property",
  el: "Education loan",
  vehicle: "Vehicle loan",
  cc: "Credit card",
  other: "Other",
};
const salaried = {
  kind: "salaried",
  employer: "",
  total_months: 0,
  employer_months: 0,
  net_monthly_salary: "",
  work_mode: "office",
  location: "",
  pin: "",
} as const;
function newBusiness(): Intake["employment"] {
  return {
    kind: "self_employed",
    business_name: "",
    nature: "",
    firm_months: 0,
    annual_turnover: "",
    profit: "",
    profit_period: "",
    location: "",
    pin: "",
    gst_turnover: Array(6).fill(""),
    itr_income: ["", ""],
  };
}
function debt(kind: Intake["debts"][number]["kind"]): Intake["debts"][number] {
  const base = { bank: "", emi: "", outstanding: "" };
  return kind === "cc"
    ? { ...base, kind }
    : {
        ...base,
        kind,
        disbursed_on: "",
        amount: "",
        tenure_months: 0,
        rate: "",
        emis_paid: 0,
        emis_remaining: 0,
      };
}

type Props = {
  details?: Details | null;
  requested?: string | null;
  save?: (payload: Update) => Promise<ApiResponse<unknown>>;
};

export function LoanIntake({ details, requested, save }: Props) {
  const [info, setInfo] = React.useState<Intake>(
    () =>
      details?.information ?? {
        gender: "",
        marital_status: "",
        qualification: "",
        address: "",
        dob: "",
        pin: "",
        employment: salaried,
        debts: [],
        no_running_loans: false,
        amount_requested: requested ?? "",
      },
  );
  const [errors, setErrors] = React.useState<Record<string, string>>({});
  const [saving, setSaving] = React.useState(false);
  const form = React.useRef<HTMLFormElement>(null);
  const employment = info.employment;
  const sums = debtTotals(info.debts);

  if (!save && !details?.information) return null;
  function patch(change: Partial<Intake>) {
    setInfo((current) => ({ ...current, ...change }));
  }
  function field(
    key: string,
    label: string,
    type: "text" | "number" | "date" = "text",
    options?: Record<string, string>,
  ) {
    const path = key.split(".");
    const name = "information." + key;
    const value = path.reduce<unknown>((obj, part) => (obj as Record<string, unknown>)[part], info);
    const whole = /(_months|emis_paid|emis_remaining)$/.test(key);
    return (
      <LoanField
        key={key}
        value={value as string | number}
        type={type}
        name={name}
        label={label}
        options={options}
        step={whole ? "1" : key.endsWith(".rate") ? "0.001" : undefined}
        error={errors[name]}
        onChange={(v) => {
          const next = structuredClone(info);
          const target = path
            .slice(0, -1)
            .reduce<unknown>((obj, part) => (obj as Record<string, unknown>)[part], next);
          (target as Record<string, unknown>)[path.at(-1)!] = whole && v !== "" ? Number(v) : v;
          setInfo(next);
          setErrors((current) => ({ ...current, [name]: "" }));
        }}
      />
    );
  }
  function experience(key: "total_months" | "employer_months", label: string) {
    if (employment.kind !== "salaried") return null;
    const months = employment[key] % 12;
    const years = Math.floor(employment[key] / 12);
    const name = "information.employment." + key;
    const update = (total: number) => patch({ employment: { ...employment, [key]: total } });
    return (
      <fieldset className="grid min-w-0 grid-cols-2 gap-2">
        <legend className="mb-1 text-sm font-medium">{label}</legend>
        <LoanField
          name={name}
          label="Years"
          type="number"
          step="1"
          max={60}
          value={years}
          onChange={(v) => update(Number(v) * 12 + months)}
          error={errors[name]}
        />
        <LoanField
          name={name + ".months"}
          label="Months"
          type="number"
          step="1"
          options={Object.fromEntries(Array.from({ length: 12 }, (_, i) => [i, String(i)]))}
          value={months}
          onChange={(v) => update(years * 12 + Number(v))}
          error={errors[name + ".months"]}
        />
      </fieldset>
    );
  }
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!save || saving) return;
    const issues: Record<string, string> = {};
    for (const node of e.currentTarget.elements) {
      if (node instanceof HTMLInputElement || node instanceof HTMLSelectElement) {
        const message = loanFieldIssue(node);
        if (message) issues[node.name] = message;
      }
    }
    if (!info.debts.length && !info.no_running_loans)
      issues.information = "Add a loan or card, or select No running loans.";
    if (!Object.keys(issues).length) {
      setSaving(true);
      const response = await save({ information: info });
      setSaving(false);
      if (response.ok) {
        setErrors({});
        toast.success("Loan information saved");
        return;
      }
      Object.assign(issues, loanIssues(response.issues));
      if (!Object.keys(issues).length) issues.information = response.error;
    }
    setErrors(issues);
    requestAnimationFrame(() => {
      if (form.current) focusFirstInvalidField(form.current);
    });
  }
  const problem = (key: string) =>
    errors[key] ? (
      <p className="text-sm text-destructive" role="alert" tabIndex={-1} aria-invalid="true">
        {errors[key]}
      </p>
    ) : null;
  return (
    <details className="rounded-xl border border-border p-4">
      <summary className="cursor-pointer text-sm font-semibold focus-visible:ring-2 focus-visible:ring-ring">
        Loan information ·{" "}
        {save ? (details?.information ? "Edit" : "Complete before advancing") : "Read only"}
      </summary>
      <form ref={form} className="mt-4 space-y-4" onSubmit={submit} noValidate>
        <fieldset disabled={!save || saving} className="min-w-0 space-y-4">
          <legend className="mb-3 text-sm font-semibold">Applicant</legend>
          <div className={grid}>
            {field("gender", "Gender")}
            {field("marital_status", "Marital status")}
            {field("qualification", "Educational qualification")}
            {field("dob", "Date of birth", "date")}
            {field("address", "Residential address")}
            {field("pin", "Residential PIN code")}
            {field("amount_requested", "Loan requirement (₹)", "number")}
            {details?.age != null && info.dob === details.information?.dob && (
              <p className="self-end text-sm">Age {details.age} years</p>
            )}
          </div>
          <fieldset className={group}>
            <legend className="text-sm font-semibold">Employment and income</legend>
            <LoanField
              name="information.employment.kind"
              label="Employment type"
              value={employment.kind}
              options={{ salaried: "Salaried", self_employed: "Self-employed" }}
              onChange={(v) => patch({ employment: v === "salaried" ? salaried : newBusiness() })}
            />
            <div className={grid}>
              {employment.kind === "salaried" ? (
                <>
                  {field("employment.employer", "Current employer")}
                  {field("employment.net_monthly_salary", "Monthly net salary (₹)", "number")}
                  {experience("total_months", "Total work experience")}
                  {experience("employer_months", "Time with current employer")}
                  {field("employment.work_mode", "Work mode", "text", {
                    home: "Home",
                    office: "Office",
                    hybrid: "Hybrid",
                  })}
                </>
              ) : (
                <>
                  {field("employment.business_name", "Business name")}
                  {field("employment.nature", "Nature of business")}
                  {field("employment.firm_months", "Age of firm in months", "number")}
                  {field("employment.annual_turnover", "Annual turnover (₹)", "number")}
                  {field("employment.profit", "Profit (₹)", "number")}
                  {field("employment.profit_period", "Period covered by profit")}
                  {employment.gst_turnover.map((_, i) =>
                    field(
                      "employment.gst_turnover." + i,
                      "GST turnover (₹), " + (i + 1) + " month" + (i ? "s" : "") + " ago",
                      "number",
                    ),
                  )}
                  {employment.itr_income.map((_, i) =>
                    field(
                      "employment.itr_income." + i,
                      i ? "Previous ITR income (₹)" : "Latest ITR income (₹)",
                      "number",
                    ),
                  )}
                </>
              )}
              {field("employment.location", "Work location")}
              {field("employment.pin", "Work PIN code")}
            </div>
            {problem("information.employment")}
          </fieldset>
          <fieldset className={group}>
            <legend className="text-sm font-semibold">Running loans and credit cards</legend>
            {!info.debts.length && (
              <label className="flex min-h-11 items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={info.no_running_loans}
                  onChange={(e) => patch({ no_running_loans: e.target.checked })}
                />
                No running loans or cards
              </label>
            )}
            {info.debts.map((row, index) => {
              const prefix = "debts." + index + ".";
              const change = (value: Intake["debts"][number]) =>
                patch({ debts: info.debts.map((item, i) => (i === index ? value : item)) });
              return (
                <fieldset className={group} key={index}>
                  <legend className="text-sm font-medium">Account {index + 1}</legend>
                  <div className={grid}>
                    <LoanField
                      label="Loan or card type"
                      name={"information." + prefix + "kind"}
                      options={types}
                      value={row.kind}
                      onChange={(v) => {
                        if (Object.hasOwn(types, v))
                          change({
                            ...debt(v as keyof typeof types),
                            bank: row.bank,
                            emi: row.emi,
                            outstanding: row.outstanding,
                          });
                      }}
                    />
                    {field(prefix + "bank", "Bank name")}
                    {row.kind !== "cc" && (
                      <>
                        {field(prefix + "disbursed_on", "Original disbursement date", "date")}
                        {field(prefix + "amount", "Original amount (₹)", "number")}
                        {field(prefix + "tenure_months", "Tenure in months", "number")}
                        {field(prefix + "rate", "Annual interest (%)", "number")}
                        {field(prefix + "emis_paid", "EMIs paid", "number")}
                        {field(prefix + "emis_remaining", "EMIs remaining", "number")}
                      </>
                    )}
                    {field(prefix + "outstanding", "Outstanding amount (₹)", "number")}
                    {field(prefix + "emi", "Monthly EMI (₹)", "number")}
                  </div>
                  {problem("information.debts." + index)}
                  {save && (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => patch({ debts: info.debts.filter((_, i) => i !== index) })}
                    >
                      Remove account {index + 1}
                    </Button>
                  )}
                </fieldset>
              );
            })}
            {save && !info.no_running_loans && info.debts.length < 20 && (
              <Button
                type="button"
                variant="outline"
                onClick={() => patch({ debts: [...info.debts, debt("pl")] })}
              >
                Add loan or card
              </Button>
            )}
            {problem("information.debts")}
            <p className="text-sm font-medium">
              Outstanding ₹{sums.outstanding} · Monthly EMI ₹{sums.emi}
            </p>
          </fieldset>
          {problem("information")}
          {save && <Button type="submit">{saving ? "Saving…" : "Save loan information"}</Button>}
        </fieldset>
      </form>
    </details>
  );
}
