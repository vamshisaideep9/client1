/**
 * Earnings statement periods (round 4 slice 10), matching the API exactly:
 * an ISO week runs Monday to Sunday, a month is a calendar month and a year is
 * the Indian financial year from 1 April to 31 March ("FY 2026-27"). Days are
 * ISO strings ("2026-11-30") in India Standard Time.
 */

export type StatementPeriod = "week" | "month" | "year";

export const STATEMENT_PERIODS: Record<StatementPeriod, string> = {
  week: "Week",
  month: "Month",
  year: "Year",
};

/** The API refuses statements that start before this day. */
export const EARLIEST_STATEMENT_DAY = "2000-01-01";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const LONG_MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

function parts(day: string): [number, number, number] {
  const [year, month, date] = day.split("-").map(Number);
  return [year, month, date];
}

function toDay(value: Date): string {
  return value.toISOString().slice(0, 10);
}

function utc(day: string): Date {
  const [year, month, date] = parts(day);
  return new Date(Date.UTC(year, month - 1, date));
}

/** Today's date in India, whatever the browser's time zone. */
export function todayIst(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
}

/** The first day of the period that contains ``day``. */
export function periodStart(period: StatementPeriod, day: string): string {
  const [year, month, date] = parts(day);
  if (period === "month") return toDay(new Date(Date.UTC(year, month - 1, 1)));
  if (period === "year") return toDay(new Date(Date.UTC(month >= 4 ? year : year - 1, 3, 1)));
  const value = new Date(Date.UTC(year, month - 1, date));
  const sinceMonday = (value.getUTCDay() + 6) % 7;
  value.setUTCDate(value.getUTCDate() - sinceMonday);
  return toDay(value);
}

/** The start of the period ``steps`` periods after (or before) ``start``. */
export function shiftPeriod(period: StatementPeriod, start: string, steps: number): string {
  const [year, month, date] = parts(start);
  if (period === "week") return toDay(new Date(Date.UTC(year, month - 1, date + 7 * steps)));
  if (period === "month") return toDay(new Date(Date.UTC(year, month - 1 + steps, 1)));
  return toDay(new Date(Date.UTC(year + steps, 3, 1)));
}

/** The last day of the period that starts on ``start``. */
export function periodEnd(period: StatementPeriod, start: string): string {
  const next = utc(shiftPeriod(period, start, 1));
  next.setUTCDate(next.getUTCDate() - 1);
  return toDay(next);
}

/** ISO 8601 week number and week-year of a day. */
export function isoWeek(day: string): { week: number; year: number } {
  const value = utc(day);
  // The Thursday of this week decides the week-year.
  value.setUTCDate(value.getUTCDate() + 3 - ((value.getUTCDay() + 6) % 7));
  const year = value.getUTCFullYear();
  const firstThursday = new Date(Date.UTC(year, 0, 4));
  firstThursday.setUTCDate(firstThursday.getUTCDate() + 3 - ((firstThursday.getUTCDay() + 6) % 7));
  return { week: 1 + Math.round((value.getTime() - firstThursday.getTime()) / 604_800_000), year };
}

/** "FY 2026-27" for any day from 1 April 2026 to 31 March 2027. */
export function financialYearLabel(day: string): string {
  const [first] = parts(periodStart("year", day));
  return `FY ${first}-${String((first + 1) % 100).padStart(2, "0")}`;
}

function shortDay(day: string): string {
  const [year, month, date] = parts(day);
  return `${date} ${MONTHS[month - 1]} ${year}`;
}

/** "Week 49, 2026 (30 Nov 2026 – 6 Dec 2026)", "November 2026" or "FY 2026-27". */
export function periodLabel(period: StatementPeriod, start: string): string {
  if (period === "year") return financialYearLabel(start);
  const [year, month] = parts(start);
  if (period === "month") return `${LONG_MONTHS[month - 1]} ${year}`;
  const { week, year: weekYear } = isoWeek(start);
  return `Week ${week}, ${weekYear} (${shortDay(start)} – ${shortDay(periodEnd("week", start))})`;
}

/** True when the period has not started on ``today`` (the API refuses it). */
export function isFuturePeriod(start: string, today: string): boolean {
  return start > today;
}

/** True when the API accepts a statement starting on ``start``. */
export function isAvailablePeriod(start: string, today: string): boolean {
  return start >= EARLIEST_STATEMENT_DAY && !isFuturePeriod(start, today);
}
