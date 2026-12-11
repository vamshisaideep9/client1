import { formatPaise } from "@/lib/format";

/** Staff repay an advance over 1 to 12 months (client feedback round 5, item 1). */
export const MAX_ADVANCE_MONTHS = 12;
export const ADVANCE_MONTH_CHOICES = Array.from({ length: MAX_ADVANCE_MONTHS }, (_, i) => i + 1);

/** The monthly salary cut: ceil(amount / months) in paise, as the API computes it. */
export function installmentFor(amountPaise: number, months: number): number {
  if (!(amountPaise > 0) || !Number.isInteger(months) || months < 1 || months > MAX_ADVANCE_MONTHS)
    return 0;
  return Math.ceil(amountPaise / months);
}

/** How many monthly cuts repay the advance; the last is whatever is still owed. */
export function installmentCount(amountPaise: number, installmentPaise: number): number {
  return amountPaise > 0 && installmentPaise > 0 ? Math.ceil(amountPaise / installmentPaise) : 0;
}

/** "2026-12-01" plus a number of months, as the first day of that month. */
export function addMonths(day: string, count: number): string {
  const [year, month] = day.slice(0, 7).split("-").map(Number);
  const next = new Date(Date.UTC(year, month - 1 + count, 1));
  return next.toISOString().slice(0, 10);
}

/** "2026-12-01" as "December 2026". */
export function monthText(day: string): string {
  return new Date(day.slice(0, 7) + "-01T00:00:00Z").toLocaleDateString("en-IN", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

/**
 * The live preview under the request form: how much is cut each month, for
 * how long and from which month (the month after the advance is paid).
 */
export function advancePreview(
  amountPaise: number,
  months: number,
  recoveryStartMonth?: string | null,
): string {
  const installment = installmentFor(amountPaise, months);
  if (!installment) return "";
  const count = installmentCount(amountPaise, installment);
  const last = amountPaise - installment * (count - 1);
  const start = recoveryStartMonth ? `, starting ${monthText(recoveryStartMonth)}` : "";
  const tail = last !== installment ? ` The last cut is ${formatPaise(last)}.` : "";
  return (
    `${formatPaise(installment)} will be deducted from your salary each month for ` +
    `${count} ${count === 1 ? "month" : "months"}${start}.${tail}`
  );
}
