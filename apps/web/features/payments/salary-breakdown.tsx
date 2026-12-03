"use client";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatPaise } from "@/lib/format";
import {
  INCENTIVE_KINDS,
  STATUTORY_DEDUCTIONS,
  TDS_KEY,
  deductionLabel,
  formatRate,
  incentiveKindsFor,
  incentiveLabel,
  paiseToRupeesText,
  payrollTotals,
  percentToBps,
  rupeesToPaise,
  type StatutoryDeduction,
} from "@/lib/payroll";
import type { Candidate, FinanceSchema } from "./finance-client";

export type Selection = FinanceSchema["Selection"];

function withoutTds(values: Record<string, number> | undefined): Record<string, number> {
  const { [TDS_KEY]: _tds, ...rest } = values ?? {};
  return rest;
}

/** The values a row is reviewed with: its edits, or the run's pre-filled defaults. */
export function effectiveRow(item: Candidate, row?: Selection) {
  return {
    incentives: row?.incentives ?? item.incentives ?? {},
    deductions: row?.deductions ?? item.standard_deductions ?? {},
    tdsBps: row?.tds_bps ?? item.standard_tds_bps ?? 0,
  };
}

export function selectionTotals(item: Candidate, row?: Selection) {
  const values = effectiveRow(item, row);
  return payrollTotals({
    fixed: item.fixed,
    awards: item.earned_awards,
    incentives: values.incentives,
    deductions: values.deductions,
    tdsBps: values.tdsBps,
  });
}

/** A saved item becomes an editable row without its computed TDS amount. */
export function rowFromItem(item: Candidate): Selection {
  return {
    key: item.key,
    incentives: item.incentives ?? {},
    deductions: withoutTds(item.deductions),
    tds_bps: item.tds_bps ?? 0,
    reason: item.adjustment_reason ?? "",
  };
}

function MoneyField({
  id,
  label,
  paise,
  disabled,
  onCommit,
}: {
  id: string;
  label: string;
  paise: number | undefined;
  disabled: boolean;
  onCommit: (paise: number) => void;
}) {
  const [text, setText] = React.useState(paiseToRupeesText(paise));
  const invalid = rupeesToPaise(text) === null;
  return (
    <label className="grid gap-1 text-sm" htmlFor={id}>
      {label} (₹)
      <Input
        id={id}
        type="number"
        inputMode="decimal"
        min="0"
        step=".01"
        value={text}
        disabled={disabled}
        aria-invalid={invalid}
        onChange={(e) => {
          setText(e.target.value);
          const value = rupeesToPaise(e.target.value);
          if (value !== null) onCommit(value);
        }}
      />
    </label>
  );
}

function FreeLabel({ label, apply }: { label: string; apply: (k: string, v: number) => void }) {
  const [name, setName] = React.useState("");
  const [rupees, setRupees] = React.useState("");
  const paise = rupeesToPaise(rupees);
  return (
    <div className="flex flex-wrap items-end gap-2">
      <label className="grid gap-1 text-sm">
        {label} name
        <Input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} />
      </label>
      <label className="grid gap-1 text-sm">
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
        disabled={!name.trim() || !rupees || !paise}
        onClick={() => {
          apply(name.trim(), paise ?? 0);
          setName("");
          setRupees("");
        }}
      >
        Add {label.toLowerCase()}
      </Button>
    </div>
  );
}

/** Salary calculation: Gross Salary, standing deductions, TDS and Net Salary. */
export function SalaryBreakdown({
  item,
  row,
  editable,
  onChange,
}: {
  item: Candidate;
  row?: Selection;
  editable: boolean;
  onChange: (row: Selection) => void;
}) {
  const reviewing = editable && Boolean(row);
  const values = reviewing
    ? effectiveRow(item, row)
    : {
        incentives: item.incentives ?? {},
        deductions: withoutTds(item.deductions),
        tdsBps: item.tds_bps ?? 0,
      };
  const totals = payrollTotals({
    fixed: item.fixed,
    awards: item.earned_awards,
    incentives: values.incentives,
    deductions: values.deductions,
    tdsBps: values.tdsBps,
  });
  const update = (patch: Partial<Selection>) =>
    onChange({
      key: item.key,
      incentives: values.incentives,
      deductions: values.deductions,
      tds_bps: values.tdsBps,
      reason: row?.reason ?? "",
      ...patch,
    });
  const kinds = incentiveKindsFor(item.role);
  const freeIncentives = Object.entries(values.incentives).filter(([k]) => !(k in INCENTIVE_KINDS));
  const lossDays = (item.loss_units ?? 0) / 4;
  const [tdsText, setTdsText] = React.useState(formatRate(values.tdsBps));
  const changed =
    reviewing &&
    JSON.stringify([values.incentives, values.deductions, values.tdsBps]) !==
      JSON.stringify([
        item.incentives ?? {},
        item.standard_deductions ?? {},
        item.standard_tds_bps,
      ]);
  return (
    <div className="space-y-3">
      {item.corrects_payslip && (
        <p>
          Adjustment to issued payslip {item.corrects_payslip}. Enter the difference and a reason.
        </p>
      )}
      <p>
        {item.payable_days ?? 0} payable of {item.working_days ?? 0} working days ·{" "}
        {lossDays.toFixed(2)} days loss of pay
      </p>
      <div className="grid gap-3 md:grid-cols-2">
        <section aria-label={`Earnings for ${item.name}`} className="space-y-1">
          <h4 className="font-semibold">Earnings</h4>
          {Object.entries(item.fixed ?? {}).map(([k, v]) => (
            <p key={k}>
              {k}: {formatPaise(v)}
              {item.actual?.[k] != null && item.actual[k] !== v
                ? ` of ${formatPaise(item.actual[k])}`
                : ""}
            </p>
          ))}
          {Object.values(item.earned_awards ?? {}).length > 0 && (
            <p>
              Contest Prize:{" "}
              {formatPaise(Object.values(item.earned_awards ?? {}).reduce((a, b) => a + b, 0))}
            </p>
          )}
          {reviewing ? (
            <div className="grid gap-2 sm:grid-cols-2">
              {kinds.map((kind) => (
                <MoneyField
                  key={kind}
                  id={`${item.key}-${kind}`}
                  label={incentiveLabel(kind)}
                  paise={values.incentives[kind]}
                  disabled={false}
                  onCommit={(paise) =>
                    update({ incentives: { ...values.incentives, [kind]: paise } })
                  }
                />
              ))}
            </div>
          ) : (
            Object.entries(values.incentives)
              .filter(([, v]) => v)
              .map(([k, v]) => (
                <p key={k}>
                  {incentiveLabel(k)}: {formatPaise(v)}
                </p>
              ))
          )}
          {reviewing &&
            freeIncentives.map(([k, v]) => (
              <p key={k}>
                {k}: {formatPaise(v)}
              </p>
            ))}
          {reviewing && (
            <FreeLabel
              label="Other earning"
              apply={(k, v) => update({ incentives: { ...values.incentives, [k]: v } })}
            />
          )}
          <p className="font-semibold">Gross Salary: {formatPaise(totals.gross)}</p>
        </section>
        <section aria-label={`Deductions for ${item.name}`} className="space-y-1">
          <h4 className="font-semibold">Taxes and deductions</h4>
          {reviewing ? (
            <div className="grid gap-2 sm:grid-cols-2">
              {(Object.keys(STATUTORY_DEDUCTIONS) as StatutoryDeduction[]).map((key) => (
                <MoneyField
                  key={key}
                  id={`${item.key}-${key}`}
                  label={STATUTORY_DEDUCTIONS[key]}
                  paise={values.deductions[key]}
                  disabled={false}
                  onCommit={(paise) =>
                    update({ deductions: { ...values.deductions, [key]: paise } })
                  }
                />
              ))}
              <label className="grid gap-1 text-sm" htmlFor={`${item.key}-tds`}>
                TDS rate (%)
                <Input
                  id={`${item.key}-tds`}
                  type="number"
                  inputMode="decimal"
                  min="0"
                  max="100"
                  step=".01"
                  value={tdsText}
                  aria-invalid={percentToBps(tdsText) === null}
                  onChange={(e) => {
                    setTdsText(e.target.value);
                    const bps = percentToBps(e.target.value);
                    if (bps !== null) update({ tds_bps: bps });
                  }}
                />
              </label>
            </div>
          ) : null}
          {Object.entries(totals.deductions)
            .filter(([k]) => !reviewing || k === TDS_KEY || !(k in STATUTORY_DEDUCTIONS))
            .map(([k, v]) => (
              <p key={k}>
                {deductionLabel(k, values.tdsBps)}: {formatPaise(v)}
              </p>
            ))}
          {reviewing && (
            <FreeLabel
              label="Other deduction"
              apply={(k, v) => update({ deductions: { ...values.deductions, [k]: v } })}
            />
          )}
          <p className="font-semibold">Total deductions: {formatPaise(totals.totalDeductions)}</p>
        </section>
      </div>
      <p className="text-base font-semibold">Net Salary: {formatPaise(totals.net)}</p>
      {totals.net < 0 && (
        <p role="alert" className="text-destructive">
          Net Salary is below zero. Reduce deductions before saving.
        </p>
      )}
      {reviewing && (
        <label className="grid gap-1 text-sm">
          Adjustment reason{changed ? " (required for changed amounts)" : ""}
          <Input
            value={row?.reason ?? ""}
            maxLength={240}
            aria-invalid={changed && !(row?.reason ?? "").trim()}
            onChange={(e) => update({ reason: e.target.value })}
          />
        </label>
      )}
    </div>
  );
}
