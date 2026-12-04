"use client";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatPaise } from "@/lib/format";
import {
  COMPUTED_DEDUCTIONS,
  ENTERED_DEDUCTIONS,
  ESI_KEY,
  INCENTIVE_KINDS,
  SPECIAL_ALLOWANCES,
  componentLabel,
  deductionLabel,
  formatRate,
  incentiveLabel,
  isSpecialAllowance,
  orderedDeductions,
  paiseToRupeesText,
  payrollTotals,
  percentToBps,
  rupeesToPaise,
  type EnteredDeduction,
  type IncentiveKind,
} from "@/lib/payroll";
import { AttendanceBreakdownDialog } from "./attendance-breakdown";
import type { Candidate, FinanceSchema, Line } from "./finance-client";

export type Selection = FinanceSchema["Selection"];

/** Saved deductions without the lines the API calculates (and ESI when it is a rate). */
function enteredDeductions(
  values: Record<string, number> | undefined,
  esiBps: number,
): Record<string, number> {
  return Object.fromEntries(
    Object.entries(values ?? {}).filter(
      ([key]) => !COMPUTED_DEDUCTIONS.has(key) && !(key === ESI_KEY && esiBps),
    ),
  );
}

/** The values a row is reviewed with: its edits, or the run's pre-filled defaults. */
export function effectiveRow(item: Candidate, row?: Selection) {
  return {
    incentives: row?.incentives ?? item.incentives ?? {},
    deductions: row?.deductions ?? item.standard_deductions ?? {},
    tdsBps: row?.tds_bps ?? item.standard_tds_bps ?? 0,
    esiBps: row?.esi_bps ?? item.standard_esi_bps ?? 0,
    gstBps: row?.gst_bps ?? item.standard_gst_bps ?? 0,
  };
}

function totalsFor(item: Candidate, values: ReturnType<typeof effectiveRow>) {
  return payrollTotals({
    fixed: item.fixed,
    awards: item.earned_awards,
    incentives: values.incentives,
    deductions: values.deductions,
    advances: item.advances,
    recoveries: item.recoveries,
    tdsBps: values.tdsBps,
    esiBps: values.esiBps,
    gstBps: values.gstBps,
  });
}

export function selectionTotals(item: Candidate, row?: Selection) {
  return totalsFor(item, effectiveRow(item, row));
}

/** A saved item becomes an editable row without its calculated amounts. */
export function rowFromItem(item: Candidate): Selection {
  return {
    key: item.key,
    incentives: item.incentives ?? {},
    deductions: enteredDeductions(item.deductions, item.esi_bps ?? 0),
    tds_bps: item.tds_bps ?? 0,
    esi_bps: item.esi_bps ?? 0,
    gst_bps: item.gst_bps ?? 0,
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
        value={disabled ? "" : text}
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

function RateField({
  id,
  label,
  bps,
  onCommit,
}: {
  id: string;
  label: string;
  bps: number;
  onCommit: (bps: number) => void;
}) {
  const [text, setText] = React.useState(bps ? formatRate(bps) : "");
  return (
    <label className="grid gap-1 text-sm" htmlFor={id}>
      {label} (%)
      <Input
        id={id}
        type="number"
        inputMode="decimal"
        min="0"
        max="100"
        step=".01"
        value={text}
        aria-invalid={percentToBps(text) === null}
        onChange={(e) => {
          setText(e.target.value);
          const value = percentToBps(e.target.value);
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

const sumOf = (values: Record<string, number> | undefined) =>
  Object.values(values ?? {}).reduce((a, b) => a + b, 0);
const OTHER_INCENTIVES = ["performance_bonus", "allowance"] as const;

/**
 * Salary calculation: structure pay (base salary and prorated special
 * allowances), monthly entries, the contest prize and any advance; statutory
 * deductions, ESI, TDS, GST, income tax and advance recovery; Net Salary.
 */
export function SalaryBreakdown({
  item,
  row,
  editable,
  onChange,
  period,
}: {
  item: Candidate;
  row?: Selection;
  editable: boolean;
  onChange: (row: Selection) => void;
  /** The run's department and month, for "View attendance calculation". */
  period?: { line: Line; month: string };
}) {
  const reviewing = editable && Boolean(row);
  const values = reviewing
    ? effectiveRow(item, row)
    : {
        incentives: item.incentives ?? {},
        deductions: enteredDeductions(item.deductions, item.esi_bps ?? 0),
        tdsBps: item.tds_bps ?? 0,
        esiBps: item.esi_bps ?? 0,
        gstBps: item.gst_bps ?? 0,
      };
  const totals = totalsFor(item, values);
  const update = (patch: Partial<Selection>) =>
    onChange({
      key: item.key,
      incentives: values.incentives,
      deductions: values.deductions,
      tds_bps: values.tdsBps,
      esi_bps: values.esiBps,
      gst_bps: values.gstBps,
      reason: row?.reason ?? "",
      ...patch,
    });
  const fixed = item.fixed ?? {};
  const structureLines = Object.entries(fixed).filter(([k]) => !isSpecialAllowance(k));
  const freeIncentives = Object.entries(values.incentives).filter(([k]) => !(k in INCENTIVE_KINDS));
  const lossDays = (item.loss_units ?? 0) / 4;
  const prize = sumOf(item.earned_awards);
  const advance = sumOf(item.advances);
  const rates = { tdsBps: values.tdsBps, esiBps: values.esiBps, gstBps: values.gstBps };
  const changed =
    reviewing &&
    JSON.stringify([
      values.incentives,
      values.deductions,
      values.tdsBps,
      values.esiBps,
      values.gstBps,
    ]) !==
      JSON.stringify([
        item.incentives ?? {},
        item.standard_deductions ?? {},
        item.standard_tds_bps,
        item.standard_esi_bps ?? 0,
        item.standard_gst_bps ?? 0,
      ]);
  const actualOf = (k: string, v: number) =>
    item.actual?.[k] != null && item.actual[k] !== v ? ` of ${formatPaise(item.actual[k])}` : "";
  const deductionField = (key: EnteredDeduction) => (
    <MoneyField
      key={key}
      id={`${item.key}-${key}`}
      label={ENTERED_DEDUCTIONS[key]}
      paise={values.deductions[key]}
      disabled={key === ESI_KEY && values.esiBps > 0}
      onCommit={(paise) => update({ deductions: { ...values.deductions, [key]: paise } })}
    />
  );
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
          {structureLines.map(([k, v], index) => (
            <div key={k}>
              <p>
                {k}: {formatPaise(v)}
                {actualOf(k, v)}
              </p>
              {index === 0 && period && item.recipient_id && (
                <AttendanceBreakdownDialog
                  line={period.line}
                  month={period.month}
                  userId={item.recipient_id}
                  name={item.name}
                />
              )}
            </div>
          ))}
          {(Object.keys(SPECIAL_ALLOWANCES) as (keyof typeof SPECIAL_ALLOWANCES)[]).map((key) => {
            const structure = fixed[key] ?? 0;
            const entered = values.incentives[key] ?? 0;
            if (!reviewing && !structure && !entered) return null;
            return (
              <div key={key} className="space-y-1">
                {(structure > 0 || !reviewing) && (
                  <p>
                    {SPECIAL_ALLOWANCES[key]}: {formatPaise(structure + entered)}
                    {structure > 0 && actualOf(key, structure)}
                    {structure > 0 && entered > 0 ? ` (${formatPaise(entered)} entered)` : ""}
                  </p>
                )}
                {reviewing && (
                  <MoneyField
                    id={`${item.key}-${key}`}
                    label={structure > 0 ? `${SPECIAL_ALLOWANCES[key]} entry` : SPECIAL_ALLOWANCES[key]}
                    paise={values.incentives[key]}
                    disabled={false}
                    onCommit={(paise) =>
                      update({ incentives: { ...values.incentives, [key]: paise } })
                    }
                  />
                )}
              </div>
            );
          })}
          {reviewing ? (
            <div className="grid gap-2 sm:grid-cols-2">
              {OTHER_INCENTIVES.map((kind: IncentiveKind) => (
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
            OTHER_INCENTIVES.filter((k) => values.incentives[k]).map((k) => (
              <p key={k}>
                {incentiveLabel(k)}: {formatPaise(values.incentives[k])}
              </p>
            ))
          )}
          {prize > 0 && <p>Contest Prize: {formatPaise(prize)}</p>}
          {freeIncentives
            .filter(([, v]) => v)
            .map(([k, v]) => (
              <p key={k}>
                {componentLabel(k)}: {formatPaise(v)}
              </p>
            ))}
          {reviewing && (
            <FreeLabel
              label="Other earning"
              apply={(k, v) => update({ incentives: { ...values.incentives, [k]: v } })}
            />
          )}
          {advance > 0 && (
            <p>
              Advance: {formatPaise(advance)}{" "}
              <span className="text-muted-foreground">(from the advance schedule)</span>
            </p>
          )}
          <p className="font-semibold">Gross Salary: {formatPaise(totals.gross)}</p>
        </section>
        <section aria-label={`Deductions for ${item.name}`} className="space-y-1">
          <h4 className="font-semibold">Taxes and deductions</h4>
          {reviewing ? (
            <div className="grid gap-2 sm:grid-cols-2">
              {(["provident_fund", "gratuity", "professional_tax"] as const).map(deductionField)}
              {deductionField("income_tax")}
              {deductionField("esi")}
              <RateField
                id={`${item.key}-esi-rate`}
                label="ESI rate"
                bps={values.esiBps}
                onCommit={(bps) => {
                  // A rate replaces any fixed ESI amount; the API refuses both.
                  const { [ESI_KEY]: _fixed, ...rest } = values.deductions;
                  update({ esi_bps: bps, deductions: bps ? rest : values.deductions });
                }}
              />
              <RateField
                id={`${item.key}-tds`}
                label="TDS rate"
                bps={values.tdsBps}
                onCommit={(bps) => update({ tds_bps: bps })}
              />
              <RateField
                id={`${item.key}-gst`}
                label="GST rate"
                bps={values.gstBps}
                onCommit={(bps) => update({ gst_bps: bps })}
              />
            </div>
          ) : null}
          {orderedDeductions(totals.deductions)
            .filter(
              ([k]) =>
                !reviewing ||
                COMPUTED_DEDUCTIONS.has(k) ||
                (k === ESI_KEY && values.esiBps > 0) ||
                !(k in ENTERED_DEDUCTIONS),
            )
            .map(([k, v]) => (
              <p key={k}>
                {deductionLabel(k, rates)}: {formatPaise(v)}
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
