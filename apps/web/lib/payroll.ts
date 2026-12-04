/**
 * Payroll display rules shared by the run review, payment setup and payslips
 * (CS-031, client feedback round 4). The API calculates and enforces every
 * amount; these helpers only preview the same arithmetic and format it.
 */

/** Special allowances: a salary structure component and/or a monthly entry. */
export const SPECIAL_ALLOWANCES = {
  house_rent_allowance: "House Rent Allowance",
  mobile_allowance: "Mobile Allowance",
  petrol_allowance: "Petrol Allowance",
} as const;
export type SpecialAllowance = keyof typeof SPECIAL_ALLOWANCES;

export const INCENTIVE_KINDS = {
  performance_bonus: "Performance Bonus",
  allowance: "Allowance",
  ...SPECIAL_ALLOWANCES,
} as const;
export type IncentiveKind = keyof typeof INCENTIVE_KINDS;

/** What a Team Manager may request for a team member (every payroll role). */
export const REQUEST_KINDS = ["performance_bonus", "allowance", "petrol_allowance"] as const;

export const STATUTORY_DEDUCTIONS = {
  provident_fund: "Provident Fund",
  gratuity: "Gratuity",
  professional_tax: "Professional Tax",
} as const;
export type StatutoryDeduction = keyof typeof STATUTORY_DEDUCTIONS;

export const TDS_KEY = "tds";
export const ESI_KEY = "esi";
export const GST_KEY = "gst";
export const INCOME_TAX_KEY = "income_tax";
export const ADVANCE_KEY = "advance";
export const ADVANCE_RECOVERY_KEY = "advance_recovery";

/** Deductions the Account Manager enters as amounts in a payroll run. */
export const ENTERED_DEDUCTIONS = {
  ...STATUTORY_DEDUCTIONS,
  esi: "ESI",
  income_tax: "Income Tax",
} as const;
export type EnteredDeduction = keyof typeof ENTERED_DEDUCTIONS;

/** Calculated by the API from a rate or the advance schedule, never entered. */
export const COMPUTED_DEDUCTIONS: ReadonlySet<string> = new Set([
  TDS_KEY,
  GST_KEY,
  ADVANCE_RECOVERY_KEY,
]);

export const DEDUCTION_LABELS: Record<string, string> = {
  ...ENTERED_DEDUCTIONS,
  tds: "TDS",
  gst: "GST",
  advance_recovery: "Advance Recovery",
};

/**
 * Payslip order of the named deductions (client feedback round 4): Professional
 * Tax, PF, Gratuity, ESI, TDS, GST, Advance Recovery, Income Tax; others follow.
 */
export const DEDUCTION_ORDER: string[] = [
  "professional_tax",
  "provident_fund",
  "gratuity",
  ESI_KEY,
  TDS_KEY,
  GST_KEY,
  ADVANCE_RECOVERY_KEY,
  INCOME_TAX_KEY,
];

/** A special allowance line, grouped under "Special allowance" on the payslip. */
export function isSpecialAllowanceLine(line: { key: string; group?: string | null }): boolean {
  return line.group === "special_allowance" || isSpecialAllowance(line.key);
}

/** Where a payslip earning line sits in the client's order (CS-031, round 4). */
function earningRank(line: { key: string; group?: string | null }): number {
  if (line.key.startsWith("salary:")) return 0;
  if (isSpecialAllowanceLine(line)) return 1;
  if (line.key === "allowance") return 2;
  if (line.key.startsWith("other:")) return 3;
  if (line.key === "performance_bonus") return 4;
  if (line.key === "contest_prize") return 5;
  if (line.key === ADVANCE_KEY) return 7;
  return 6;
}

/**
 * Payslip earnings: the base salary and other structure components, the
 * special allowances, incentives, the performance bonus, the contest prize and
 * the advance last. The API's order is kept inside each rank; zero lines other
 * than the base salary are dropped.
 */
export function payslipEarnings<T extends { key: string; paid: number; group?: string | null }>(
  lines: readonly T[],
): T[] {
  const firstSalary = lines.find((line) => line.key.startsWith("salary:"));
  return lines
    .map((line, index) => ({ line, index }))
    .filter(({ line }) => line.paid !== 0 || line === firstSalary)
    .sort((a, b) => earningRank(a.line) - earningRank(b.line) || a.index - b.index)
    .map(({ line }) => line);
}

/** Payslip deductions in `DEDUCTION_ORDER`, then other labels; zero lines dropped. */
export function payslipDeductions<T extends { key: string; paid: number }>(
  lines: readonly T[],
): T[] {
  const rank = (key: string) => {
    const index = DEDUCTION_ORDER.indexOf(key);
    return index === -1 ? DEDUCTION_ORDER.length : index;
  };
  return lines
    .map((line, index) => ({ line, index }))
    .filter(({ line }) => line.paid !== 0)
    .sort((a, b) => rank(a.line.key) - rank(b.line.key) || a.index - b.index)
    .map(({ line }) => line);
}

export type Rates = { tdsBps?: number | null; esiBps?: number | null; gstBps?: number | null };

/** TDS always shows its rate; ESI and GST only when they are rate-based. */
export function deductionLabel(key: string, rates: Rates | number = {}): string {
  const r = typeof rates === "number" ? { tdsBps: rates } : rates;
  const label = DEDUCTION_LABELS[key] ?? key;
  if (key === TDS_KEY) return `${label} (${formatRate(r.tdsBps ?? 0)}%)`;
  if (key === ESI_KEY && r.esiBps) return `${label} (${formatRate(r.esiBps)}%)`;
  if (key === GST_KEY && r.gstBps) return `${label} (${formatRate(r.gstBps)}%)`;
  return label;
}

/** Named deductions first in payslip order, then other labels as entered. */
export function orderedDeductions(values: Record<string, number>): [string, number][] {
  const named = DEDUCTION_ORDER.filter((key) => values[key]).map(
    (key) => [key, values[key]] as [string, number],
  );
  const other = Object.entries(values).filter(([key, v]) => v && !DEDUCTION_ORDER.includes(key));
  return [...named, ...other];
}

export function incentiveLabel(key: string): string {
  return INCENTIVE_KINDS[key as IncentiveKind] ?? key;
}

export function isSpecialAllowance(key: string): key is SpecialAllowance {
  return key in SPECIAL_ALLOWANCES;
}

/** A structure component label: the special allowance name, else as entered. */
export function componentLabel(key: string): string {
  return isSpecialAllowance(key) ? SPECIAL_ALLOWANCES[key] : key;
}

export function formatRate(bps: number): string {
  return String(Number((bps / 100).toFixed(2)));
}

/** Half-up rate amount in paise (matches `payroll_calculation.rate_amount`). */
export function rateAmount(basePaise: number, bps: number): number {
  if (basePaise <= 0 || bps <= 0) return 0;
  return Math.floor((basePaise * bps + 5_000) / 10_000);
}

/** Half-up TDS on gross, in paise (matches `payroll_calculation.tds_amount`). */
export function tdsAmount(grossPaise: number, bps: number): number {
  return rateAmount(grossPaise, bps);
}

function sum(values: Record<string, number> | undefined | null): number {
  return Object.values(values ?? {}).reduce((total, value) => total + value, 0);
}

export type PayrollTotals = {
  gross: number;
  /** Gross without the advance: the base for the TDS, ESI and GST rates. */
  rateBase: number;
  deductions: Record<string, number>;
  totalDeductions: number;
  net: number;
};

/** Mirrors `payroll_calculation.totals`: the advance is earned but never taxed. */
export function payrollTotals(input: {
  fixed?: Record<string, number> | null;
  awards?: Record<string, number> | null;
  incentives?: Record<string, number> | null;
  deductions?: Record<string, number> | null;
  advances?: Record<string, number> | null;
  recoveries?: Record<string, number> | null;
  tdsBps?: number | null;
  esiBps?: number | null;
  gstBps?: number | null;
}): PayrollTotals {
  const advance = sum(input.advances);
  const gross = sum(input.fixed) + sum(input.awards) + sum(input.incentives) + advance;
  const rateBase = gross - advance;
  const deductions: Record<string, number> = {};
  for (const [key, value] of Object.entries(input.deductions ?? {})) {
    if (!COMPUTED_DEDUCTIONS.has(key) && value) deductions[key] = value;
  }
  if (input.esiBps) {
    delete deductions[ESI_KEY];
    const esi = rateAmount(rateBase, input.esiBps);
    if (esi) deductions[ESI_KEY] = esi;
  }
  const tds = rateAmount(rateBase, input.tdsBps ?? 0);
  if (tds) deductions[TDS_KEY] = tds;
  const gst = rateAmount(rateBase, input.gstBps ?? 0);
  if (gst) deductions[GST_KEY] = gst;
  const recovered = sum(input.recoveries);
  if (recovered) deductions[ADVANCE_RECOVERY_KEY] = recovered;
  const totalDeductions = sum(deductions);
  return { gross, rateBase, deductions, totalDeductions, net: gross - totalDeductions };
}

/** Rupee input text to integer paise; blank is zero, invalid is null. */
export function rupeesToPaise(text: string): number | null {
  if (!text.trim()) return 0;
  const value = Number(text);
  if (!Number.isFinite(value) || value < 0) return null;
  return Math.round(value * 100);
}

export function paiseToRupeesText(paise: number | undefined): string {
  return paise ? String(paise / 100) : "";
}

/** Percentage input text to basis points (0–100%); invalid is null. */
export function percentToBps(text: string): number | null {
  if (!text.trim()) return 0;
  const value = Number(text);
  if (!Number.isFinite(value) || value < 0 || value > 100) return null;
  return Math.round(value * 100);
}

const grouped = new Intl.NumberFormat("en-IN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** Indian digit grouping with two decimals and no symbol: 13000000 -> "1,30,000.00". */
export function formatAmount(paise: number): string {
  return grouped.format(paise / 100);
}

const ONES = [
  "Zero",
  "One",
  "Two",
  "Three",
  "Four",
  "Five",
  "Six",
  "Seven",
  "Eight",
  "Nine",
  "Ten",
  "Eleven",
  "Twelve",
  "Thirteen",
  "Fourteen",
  "Fifteen",
  "Sixteen",
  "Seventeen",
  "Eighteen",
  "Nineteen",
];
const TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"];

function belowHundred(n: number): string {
  if (n < 20) return ONES[n];
  const tens = TENS[Math.floor(n / 10)];
  return n % 10 ? `${tens} ${ONES[n % 10]}` : tens;
}

/** Whole number in Indian English words (Crore, Lakh, Thousand, Hundred). */
export function indianWords(value: number): string {
  const n = Math.floor(Math.abs(value));
  if (n === 0) return "Zero";
  const parts: string[] = [];
  const crore = Math.floor(n / 10_000_000);
  const lakh = Math.floor((n % 10_000_000) / 100_000);
  const thousand = Math.floor((n % 100_000) / 1_000);
  const hundred = Math.floor((n % 1_000) / 100);
  const rest = n % 100;
  if (crore) parts.push(`${indianWords(crore)} Crore`);
  if (lakh) parts.push(`${belowHundred(lakh)} Lakh`);
  if (thousand) parts.push(`${belowHundred(thousand)} Thousand`);
  if (hundred) parts.push(`${ONES[hundred]} Hundred`);
  if (rest) parts.push(parts.length ? `and ${belowHundred(rest)}` : belowHundred(rest));
  return (value < 0 ? "Minus " : "") + parts.join(" ");
}

/**
 * Paise in Indian English words, as printed on payslips and receipts:
 * 12089650 -> "Rupees One Lakh Twenty Thousand Eight Hundred and Ninety Six and
 * Fifty Paise Only". Under one rupee only the paise are named ("Ninety Nine
 * Paise Only", "One Paisa Only"); zero is "Rupees Zero Only".
 */
export function amountInWords(paise: number): string {
  const sign = paise < 0 ? "Minus " : "";
  const absolute = Math.abs(Math.round(paise));
  const rupees = Math.floor(absolute / 100);
  const remainder = absolute % 100;
  const fraction = `${indianWords(remainder)} ${remainder === 1 ? "Paisa" : "Paise"}`;
  if (!rupees && remainder) return `${sign}${fraction} Only`;
  const main = `${sign}Rupees ${indianWords(rupees)}`;
  return remainder ? `${main} and ${fraction} Only` : `${main} Only`;
}

/**
 * Re-base a saved row's incentives on newly accepted Team Manager requests while
 * keeping the Account Manager's own changes: saved − previously requested +
 * currently requested, per incentive kind (CS-033).
 */
export function rebaseRequested(
  incentives: Record<string, number>,
  savedRequested: Record<string, number>,
  currentRequested: Record<string, number>,
): Record<string, number> {
  const result: Record<string, number> = { ...incentives };
  for (const key of new Set([...Object.keys(savedRequested), ...Object.keys(currentRequested)])) {
    const value = (result[key] ?? 0) - (savedRequested[key] ?? 0) + (currentRequested[key] ?? 0);
    if (value > 0) result[key] = value;
    else delete result[key];
  }
  return result;
}
