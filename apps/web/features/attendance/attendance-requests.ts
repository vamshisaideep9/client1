import type { AttendanceAdjustment, AttendanceDay, AttendanceLeaveType, AttendanceMine } from "@/lib/attendance-api";
import { leaveLabel } from "./attendance-display";

/**
 * Which requests a staff member can start, and from which day. These mirror
 * the API's rules (`services/attendance_requests.py` and
 * `attendance_adjustments.py`) only to offer sensible choices: the API still
 * decides, and its 409/422 message is shown when it refuses.
 */
export type RequestKind = "leave" | "correction" | AttendanceAdjustment["adjustment_type"];
export type RequestEntry = "leave" | "correction" | "regularization";

export const REQUEST_KIND_LABELS: Record<RequestKind, string> = {
  comp_off: "Comp-off",
  holiday_work: "Work on holiday",
  correction: "Attendance correction",
  late_waiver: "Late waiver",
  early_exit: "Early exit",
  leave: "Leave",
  on_duty: "On duty",
};

export const COMP_OFF_WINDOW_DAYS = 30;
export const LOP_LEAVE_TYPE = "lop";

export type DayCalendar = "working" | "holiday" | "week_off";

export function addDays(day: string, count: number): string {
  const value = new Date(`${day}T00:00:00Z`);
  value.setUTCDate(value.getUTCDate() + count);
  return value.toISOString().slice(0, 10);
}

/** Python's `date.weekday()` (Monday 0 … Sunday 6), as the policy's `weekly_off` uses. */
export const policyWeekday = (day: string) => (new Date(`${day}T12:00:00Z`).getUTCDay() + 6) % 7;

/** Whether a date is a working day, a holiday or a weekly day off for this person. */
export function dayCalendar(date: string, payload: Pick<AttendanceMine, "days" | "holidays" | "policy">): DayCalendar {
  const row = payload.days.find((day) => day.day === date);
  const recorded = row?.calendar_status ?? (row?.status === "holiday" || row?.status === "week_off" ? row.status : null);
  if (recorded === "holiday" || recorded === "week_off") return recorded;
  if (recorded === "absent") return "working";
  if (payload.holidays.some((holiday) => holiday.day === date)) return "holiday";
  return payload.policy?.weekly_off?.includes(policyWeekday(date)) ? "week_off" : "working";
}

export type DayRequestContext = {
  date: string;
  today: string;
  calendar: DayCalendar;
  day?: AttendanceDay;
  compOffDays: readonly string[];
  sessionClock: boolean;
  canRequestLeave: boolean;
  employmentStart?: string | null;
  employmentEnd?: string | null;
};

/**
 * The requests that make sense for one calendar day, most likely first:
 * comp-off only for a day the API lists in `comp_off_days` (approved work on
 * a holiday or weekly off), work on a holiday for past or current days off,
 * corrections and regularizations for past or current days, on duty also for
 * future working days, and leave for current or future working days.
 */
export function requestKindsForDay(context: DayRequestContext): RequestKind[] {
  const { date, today, calendar, day, sessionClock } = context;
  if ((context.employmentStart && date < context.employmentStart) || (context.employmentEnd && date > context.employmentEnd)) return [];
  const future = date > today;
  const has = (adjustment: AttendanceAdjustment["adjustment_type"]) => Boolean(day?.adjustments?.includes(adjustment));
  const kinds: RequestKind[] = [];
  if (context.compOffDays.includes(date)) kinds.push("comp_off");
  if (sessionClock && !future && calendar !== "working" && !has("holiday_work")) kinds.push("holiday_work");
  if (!future) kinds.push("correction");
  if (sessionClock && !future && day?.late && !has("late_waiver")) kinds.push("late_waiver");
  if (sessionClock && !future && day?.early_exit && !has("early_exit")) kinds.push("early_exit");
  if (!(date < today) && calendar === "working" && context.canRequestLeave) kinds.push("leave");
  if (sessionClock && calendar === "working" && !has("on_duty")) kinds.push("on_duty");
  return kinds;
}

/** The choices behind the "Request …" buttons, which do not start from a day. */
export function requestKindsForEntry(entry: RequestEntry, compOffDays: readonly string[]): RequestKind[] {
  if (entry !== "regularization") return [entry];
  const kinds: RequestKind[] = ["late_waiver", "early_exit", "on_duty", "holiday_work"];
  return compOffDays.length ? [...kinds, "comp_off"] : kinds;
}

export type LeaveOption = Pick<AttendanceLeaveType, "leave_type" | "label" | "paid">;

/**
 * Leave types split into paid leave (with balances) and loss of pay. `/me`
 * lists `leave_types` (paid types, then `lop`); an older response falls back
 * to the policy's quotas, all paid.
 */
export function leaveGroups(payload: Pick<AttendanceMine, "leave_types" | "policy">): { paid: LeaveOption[]; unpaid: LeaveOption[] } {
  const types: LeaveOption[] = payload.leave_types?.length
    ? payload.leave_types
    : Object.keys(payload.policy?.leave_quotas ?? {}).map((type) => ({ leave_type: type, label: leaveLabel(type), paid: true }));
  return {
    paid: types.filter((type) => type.paid && type.leave_type !== LOP_LEAVE_TYPE),
    unpaid: types.filter((type) => !type.paid || type.leave_type === LOP_LEAVE_TYPE),
  };
}

/** "3 days left of 4" for a paid leave type with a balance, else null. */
export function balanceText(payload: Pick<AttendanceMine, "balances">, leaveType: string): string | null {
  const balance = payload.balances.find((entry) => entry.leave_type === leaveType && entry.paid !== false);
  if (!balance) return null;
  const left = Math.max(0, balance.allocated_units - balance.used_units) / 2;
  return `${left} ${left === 1 ? "day" : "days"} left of ${balance.allocated_units / 2}`;
}
