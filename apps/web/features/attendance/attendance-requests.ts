import type { AttendanceAdjustment, AttendanceDay, AttendanceLeaveType, AttendanceMine } from "@/lib/attendance-api";
import type { FieldErrors } from "@/lib/form-validation";
import { leaveLabel } from "./attendance-display";

/**
 * Which requests a staff member can start, and from which day. These mirror
 * the API's rules (`services/attendance_requests.py` and
 * `attendance_adjustments.py`) only to offer sensible choices: the API still
 * decides, and its 409/422 message is shown when it refuses.
 */
export type RequestKind = "leave" | AttendanceAdjustment["adjustment_type"];
/** The "Request leave", "Attendance Regularization" and "Work on holiday" buttons. */
export type RequestEntry = "leave" | "regularization" | "holiday_work";

export const REQUEST_KIND_LABELS: Record<RequestKind, string> = {
  missed_punch: "Missed/wrong punch",
  comp_off: "Comp-off",
  holiday_work: "Work on holiday",
  late_waiver: "Late waiver",
  early_exit: "Early exit",
  leave: "Leave",
  on_duty: "On duty",
};

/**
 * Attendance Regularization request types, in the order the dialog lists
 * them. A missed or wrong punch (day and reason only) replaced the punch
 * correction in client feedback round 5; it also covers days under the
 * earlier clock, while the others need the session clock.
 */
export const REGULARIZATION_KINDS = ["missed_punch", "late_waiver", "early_exit", "on_duty", "holiday_work", "comp_off"] as const satisfies readonly RequestKind[];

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
 * a holiday or weekly off), work on a holiday for any holiday or weekly off
 * (also ahead, since client feedback round 6), a missed/wrong punch for a
 * past or current working day that is not already present (no full-day
 * leave, no open login), the other regularizations for past or current days,
 * on duty also for future working days, and leave for current or future
 * working days.
 */
export function requestKindsForDay(context: DayRequestContext): RequestKind[] {
  const { date, today, calendar, day, sessionClock } = context;
  if ((context.employmentStart && date < context.employmentStart) || (context.employmentEnd && date > context.employmentEnd)) return [];
  const future = date > today;
  const has = (adjustment: AttendanceAdjustment["adjustment_type"]) => Boolean(day?.adjustments?.includes(adjustment));
  const kinds: RequestKind[] = [];
  if (context.compOffDays.includes(date)) kinds.push("comp_off");
  if (sessionClock && calendar !== "working" && !has("holiday_work")) kinds.push("holiday_work");
  if (missedPunchFits(context)) kinds.push("missed_punch");
  if (sessionClock && !future && day?.late && !has("late_waiver")) kinds.push("late_waiver");
  if (sessionClock && !future && day?.early_exit && !has("early_exit")) kinds.push("early_exit");
  if (!(date < today) && calendar === "working" && context.canRequestLeave) kinds.push("leave");
  if (sessionClock && calendar === "working" && !has("on_duty") && !has("missed_punch")) kinds.push("on_duty");
  return kinds;
}

/**
 * The API's missed/wrong punch rule for one day: today or earlier, a scheduled
 * working day, not already present, no full-day leave, not logged in now and
 * no approved missed punch yet.
 */
export function missedPunchFits({ date, today, calendar, day }: DayRequestContext): boolean {
  if (date > today || calendar !== "working") return false;
  if (!day) return true;
  if (day.status === "present" || day.leave_units >= 2 || day.adjustments?.includes("missed_punch")) return false;
  return !(day.status === "checked_in" && date === today);
}

/**
 * The choices behind the "Request leave", "Attendance Regularization" and
 * "Work on holiday" buttons, which do not start from a day. Without the
 * session clock only a missed/wrong punch can be requested.
 */
export function requestKindsForEntry(entry: RequestEntry, compOffDays: readonly string[], sessionClock = true): RequestKind[] {
  if (entry === "holiday_work") return sessionClock ? ["holiday_work"] : [];
  if (entry !== "regularization") return [entry];
  if (!sessionClock) return ["missed_punch"];
  return REGULARIZATION_KINDS.filter((kind) => kind !== "comp_off" || compOffDays.length > 0);
}

export type HolidayWorkDateContext = {
  date: string;
  /** The date's calendar day, or null while that month's calendar is unknown. */
  calendar: DayCalendar | null;
  day?: AttendanceDay;
  employmentStart?: string | null;
  employmentEnd?: string | null;
};

/**
 * Why a date cannot take a work-on-holiday request, shown under the date
 * field: it must be a holiday or weekly off (past, today or ahead) inside the
 * employment period, without approved work on it yet. With an unknown
 * calendar the API decides.
 */
export function holidayWorkDateProblem({ date, calendar, day, employmentStart, employmentEnd }: HolidayWorkDateContext): string | null {
  if (!date) return "Choose the holiday or weekly off.";
  if ((employmentStart && date < employmentStart) || (employmentEnd && date > employmentEnd)) return "Choose a date within your employment period.";
  if (calendar === "working") return "This is a working day. Choose a holiday or weekly off.";
  if (day?.adjustments?.includes("holiday_work")) return "Work on this day is already approved.";
  return null;
}

/** The dialog's inputs that can hold an error, in the order they appear. */
export type RequestField = "leave_type" | "start" | "end" | "session" | "day" | "end_day" | "reason";

export type RequestInputs = Record<Exclude<RequestField, "leave_type" | "session">, string> & { halfDay: boolean };

export const MAX_LEAVE_DAYS = 31;

/** Field errors before sending; the API re-checks every rule. */
export function requestFieldErrors(kind: RequestKind, inputs: RequestInputs, today: string): FieldErrors<RequestField> {
  const errors: FieldErrors<RequestField> = {};
  const { start, end, day } = inputs;
  if (kind === "leave") {
    if (!start) errors.start = "Choose the first day of leave.";
    else if (start < today) errors.start = "Choose today or a later date.";
    if (!end) errors.end = "Choose the last day of leave.";
    else if (start && end < start) errors.end = "The last day cannot be before the first day.";
    else if (start && end > addDays(start, MAX_LEAVE_DAYS - 1)) errors.end = `Request up to ${MAX_LEAVE_DAYS} days at a time.`;
    else if (start && inputs.halfDay && end !== start) errors.session = "Half-day leave must be within one day.";
  } else if (!day) {
    errors.day = "Choose the work date.";
  } else if (day > today && kind !== "on_duty" && kind !== "holiday_work") {
    errors.day = "Choose today or an earlier date.";
  } else if (kind === "comp_off" && inputs.end_day
    && (inputs.end_day <= day || inputs.end_day > addDays(day, COMP_OFF_WINDOW_DAYS))) {
    errors.end_day = `Choose a day off within ${COMP_OFF_WINDOW_DAYS} days after the holiday worked.`;
  }
  if (inputs.reason.trim().length < 3) errors.reason = "Enter a reason of at least three characters.";
  return errors;
}

/** Where each request field the API can refuse is shown for this kind of request. */
export function requestServerFields(kind: RequestKind): Record<string, RequestField> {
  if (kind === "leave") {
    return {
      leave_type: "leave_type", start_day: "start", end_day: "end", half_day: "session", leave_session: "session", reason: "reason",
    };
  }
  return { day: "day", reason: "reason", ...(kind === "comp_off" ? { end_day: "end_day" } : {}) };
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
