/**
 * Payroll display rules shared by the run review, payment setup and payslips
 * (CS-031). The API calculates and enforces every amount; these helpers only
 * preview the same arithmetic and format it.
 */

export const INCENTIVE_KINDS = {
  performance_bonus: "Performance Bonus",
  allowance: "Allowance",
  petrol_allowance: "Petrol Allowance",
} as const;
export type IncentiveKind = keyof typeof INCENTIVE_KINDS;

export const STATUTORY_DEDUCTIONS = {
  provident_fund: "Provident Fund",
  gratuity: "Gratuity",
  professional_tax: "Professional Tax",
} as const;
export type StatutoryDeduction = keyof typeof STATUTORY_DEDUCTIONS;

export const TDS_KEY = "tds";

/** Petrol allowance is paid to Officers (the `employee` staff role) only. */
export function incentiveKindsFor(role: string | undefined): IncentiveKind[] {
  return (Object.keys(INCENTIVE_KINDS) as IncentiveKind[]).filter(
    (kind) => kind !== "petrol_allowance" || role === "employee",
  );
}

export function deductionLabel(key: string, tdsBps = 0): string {
  if (key === TDS_KEY) return `TDS (${formatRate(tdsBps)}%)`;
  return STATUTORY_DEDUCTIONS[key as StatutoryDeduction] ?? key;
}

export function incentiveLabel(key: string): string {
  return INCENTIVE_KINDS[key as IncentiveKind] ?? key;
}

export function formatRate(bps: number): string {
  return String(Number((bps / 100).toFixed(2)));
}

/** Half-up TDS on gross, in paise (matches `payroll_calculation.tds_amount`). */
export function tdsAmount(grossPaise: number, bps: number): number {
  if (grossPaise <= 0 || bps <= 0) return 0;
  return Math.floor((grossPaise * bps + 5_000) / 10_000);
}

function sum(values: Record<string, number> | undefined | null): number {
  return Object.values(values ?? {}).reduce((total, value) => total + value, 0);
}

export type PayrollTotals = {
  gross: number;
  deductions: Record<string, number>;
  totalDeductions: number;
  net: number;
};

export function payrollTotals(input: {
  fixed?: Record<string, number> | null;
  awards?: Record<string, number> | null;
  incentives?: Record<string, number> | null;
  deductions?: Record<string, number> | null;
  tdsBps?: number | null;
}): PayrollTotals {
  const gross = sum(input.fixed) + sum(input.awards) + sum(input.incentives);
  const deductions: Record<string, number> = {};
  for (const [key, value] of Object.entries(input.deductions ?? {})) {
    if (key !== TDS_KEY && value) deductions[key] = value;
  }
  const tds = tdsAmount(gross, input.tdsBps ?? 0);
  if (tds) deductions[TDS_KEY] = tds;
  const totalDeductions = sum(deductions);
  return { gross, deductions, totalDeductions, net: gross - totalDeductions };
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

/** "One Lakh Twenty Thousand Eight Hundred and Ninety Six Rupees only". */
export function amountInWords(paise: number): string {
  const sign = paise < 0 ? "Minus " : "";
  const absolute = Math.abs(Math.round(paise));
  const rupees = Math.floor(absolute / 100);
  const remainder = absolute % 100;
  const unit = rupees === 1 ? "Rupee" : "Rupees";
  const main = `${sign}${indianWords(rupees)} ${unit}`;
  return remainder ? `${main} and ${indianWords(remainder)} Paise only` : `${main} only`;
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
