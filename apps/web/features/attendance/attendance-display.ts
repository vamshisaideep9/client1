import type {
  AttendanceAdjustment, AttendanceDay, AttendanceFixedCode, AttendanceLeaveType, AttendanceRequest,
} from "@/lib/attendance-api";

export const ATTENDANCE_STATUS: Record<AttendanceDay["status"], string> = {
  checked_in: "Logged in",
  present: "Present",
  half_day: "Half day",
  short_day: "Short day",
  absent: "Absent",
  missing_checkout: "Missing logout",
  on_leave: "On leave",
  holiday: "Holiday",
  week_off: "Weekly off",
};

const dateDisplay = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "Asia/Kolkata" });
const timeDisplay = new Intl.DateTimeFormat("en-IN", { timeStyle: "short", timeZone: "Asia/Kolkata" });
const dateKey = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" });

export const istDay = (value = new Date()) => dateKey.format(value);
export const attendanceDate = (day: string) => dateDisplay.format(new Date(`${day}T12:00:00+05:30`));
export const attendanceTime = (instant: string | null) => instant ? timeDisplay.format(new Date(instant)) : "—";
export const leaveLabel = (key: string) => key.replace(/_/g, " ").replace(/^./, (value) => value.toUpperCase());
export const duration = (minutes: number) => `${Math.floor(minutes / 60)}h ${minutes % 60}m`;

/** The current IST month as `YYYY-MM`, the default for a staff member's own attendance. */
export function currentMonth(now = new Date()): string {
  return istDay(now).slice(0, 7);
}

export function previousMonth(now = new Date()): string {
  const [year, month] = istDay(now).split("-").map(Number);
  return new Date(Date.UTC(year, month - 2, 1)).toISOString().slice(0, 7);
}

/** The first day of the current IST month, for the default From date. */
export function monthStart(now = new Date()): string {
  return `${istDay(now).slice(0, 8)}01`;
}

/** Every IST date from `start` to `end` inclusive (empty when reversed). */
export function datesBetween(start: string, end: string): string[] {
  const days: string[] = [];
  const cursor = new Date(`${start}T00:00:00Z`);
  const last = new Date(`${end}T00:00:00Z`);
  while (cursor <= last && days.length < 400) {
    days.push(cursor.toISOString().slice(0, 10));
    cursor.setUTCDate(cursor.getUTCDate() + 1);
  }
  return days;
}

/** The API's range rule: From on or before To, at most 31 days. */
export function rangeError(start: string, end: string): string | null {
  if (!start || !end) return "Choose a From and a To date.";
  if (start > end) return "From must be on or before To.";
  return datesBetween(start, end).length > 31 ? "Choose a range of up to 31 days." : null;
}

export type AttendanceBadge = { code: string; label: string; tone: string };

/**
 * The hue family behind each fixed code. No two codes share one (the unit
 * tests also treat red/rose, orange/amber, blue/sky/cyan, green/emerald,
 * violet/purple and fuchsia/pink as one family each).
 */
export const CODE_HUES = {
  P: "green",
  HD: "orange",
  LT: "yellow",
  EE: "violet",
  SD: "brown",
  A: "red",
  AL: "fuchsia",
  H: "blue",
  SUN: "slate",
  OD: "teal",
  WOH: "indigo",
  CO: "lime",
} as const satisfies Record<AttendanceFixedCode, string>;

/**
 * A light fill with near-black text of the same hue; in dark mode a deep fill
 * with pale text. Written out in full so Tailwind sees every class name.
 */
const FIXED_TONES: Record<AttendanceFixedCode, string> = {
  P: "bg-green-100 text-green-950 dark:bg-green-900 dark:text-green-100",
  HD: "bg-orange-100 text-orange-950 dark:bg-orange-900 dark:text-orange-100",
  LT: "bg-yellow-100 text-yellow-950 dark:bg-yellow-900 dark:text-yellow-100",
  SD: "bg-brown-100 text-brown-950 dark:bg-brown-900 dark:text-brown-100",
  EE: "bg-violet-100 text-violet-950 dark:bg-violet-900 dark:text-violet-100",
  A: "bg-red-100 text-red-950 dark:bg-red-900 dark:text-red-100",
  AL: "bg-fuchsia-100 text-fuchsia-950 dark:bg-fuchsia-900 dark:text-fuchsia-100",
  H: "bg-blue-100 text-blue-950 dark:bg-blue-900 dark:text-blue-100",
  SUN: "bg-slate-100 text-slate-950 dark:bg-slate-900 dark:text-slate-100",
  OD: "bg-teal-100 text-teal-950 dark:bg-teal-900 dark:text-teal-100",
  WOH: "bg-indigo-100 text-indigo-950 dark:bg-indigo-900 dark:text-indigo-100",
  CO: "bg-lime-100 text-lime-950 dark:bg-lime-900 dark:text-lime-100",
};

/** Meanings, matching `FIXED_CODES` in `services/attendance_codes.py`. */
const FIXED_LABELS: Record<AttendanceFixedCode, string> = {
  P: "Present",
  HD: "Half day",
  LT: "Late login",
  EE: "Approved early exit",
  SD: "Short day",
  A: "Absent",
  AL: "Auto logout",
  H: "Holiday",
  SUN: "Weekly off",
  OD: "On duty",
  WOH: "Work on holiday",
  CO: "Comp-off",
};

export const FIXED_CODE_ORDER = Object.keys(FIXED_LABELS) as AttendanceFixedCode[];

/** Every fixed day code, its meaning and its colour, in the API's legend order. */
export const ATTENDANCE_CODES = Object.fromEntries(
  FIXED_CODE_ORDER.map((code) => [code, { code, label: FIXED_LABELS[code], tone: FIXED_TONES[code] }]),
) as Record<AttendanceFixedCode, AttendanceBadge>;

export const isFixedCode = (code: string): code is AttendanceFixedCode => Object.hasOwn(FIXED_LABELS, code);

/**
 * Leave badges are outlined chips (fixed codes are filled) and rotate through
 * hues no fixed code uses. CL, SL and LOP keep their colour everywhere; any
 * other badge is coloured by its letters, so it also matches across screens.
 */
export const LEAVE_HUES = ["sky", "emerald", "rose", "amber", "purple", "cyan", "pink", "stone"] as const;
export type LeaveHue = (typeof LEAVE_HUES)[number];
const LEAVE_TONES: Record<LeaveHue, string> = {
  amber: "border border-amber-600 bg-white text-amber-900 dark:border-amber-400 dark:bg-slate-950 dark:text-amber-200",
  sky: "border border-sky-600 bg-white text-sky-900 dark:border-sky-400 dark:bg-slate-950 dark:text-sky-200",
  emerald: "border border-emerald-600 bg-white text-emerald-900 dark:border-emerald-400 dark:bg-slate-950 dark:text-emerald-200",
  rose: "border border-rose-600 bg-white text-rose-900 dark:border-rose-400 dark:bg-slate-950 dark:text-rose-200",
  purple: "border border-purple-600 bg-white text-purple-900 dark:border-purple-400 dark:bg-slate-950 dark:text-purple-200",
  cyan: "border border-cyan-600 bg-white text-cyan-900 dark:border-cyan-400 dark:bg-slate-950 dark:text-cyan-200",
  pink: "border border-pink-600 bg-white text-pink-900 dark:border-pink-400 dark:bg-slate-950 dark:text-pink-200",
  stone: "border border-stone-600 bg-white text-stone-900 dark:border-stone-400 dark:bg-slate-950 dark:text-stone-200",
};
const PINNED_LEAVE_HUES: Record<string, LeaveHue> = { CL: "sky", SL: "emerald", LOP: "rose" };
const ROTATING_LEAVE_HUES = LEAVE_HUES.filter((hue) => !Object.values(PINNED_LEAVE_HUES).includes(hue));

export function leaveHue(code: string): LeaveHue {
  const pinned = PINNED_LEAVE_HUES[code];
  if (pinned) return pinned;
  let hash = 0;
  for (const letter of code) hash = (hash * 31 + letter.charCodeAt(0)) % 9973;
  return ROTATING_LEAVE_HUES[hash % ROTATING_LEAVE_HUES.length];
}
export const leaveTone = (code: string) => LEAVE_TONES[leaveHue(code)];

export const LEAVE_LEGEND: AttendanceBadge[] = [
  { code: "CL", label: "Casual leave", tone: leaveTone("CL") },
  { code: "SL", label: "Sick leave", tone: leaveTone("SL") },
];

/**
 * The fixed code for a day read without `codes` (an older API response), by
 * the same priority as `services/attendance_codes.py`.
 */
export function fallbackCode(day: AttendanceDay): AttendanceFixedCode | null {
  if (day.adjustments?.includes("comp_off")) return "CO";
  // Work on a holiday approved ahead shows WOH only once the day is worked.
  if (day.adjustments?.includes("holiday_work") && day.worked_minutes > 0) return "WOH";
  if (day.adjustments?.includes("on_duty")) return "OD";
  if (day.status === "checked_in" || day.status === "missing_checkout") return null;
  if (day.calendar_status === "week_off" || day.status === "week_off") return "SUN";
  if (day.calendar_status === "holiday" || day.status === "holiday") return "H";
  if ((day.status === "absent" || day.status === "on_leave") && day.check_in && !day.check_out && day.system_check_out) return "AL";
  if (day.status === "absent") return "A";
  if (day.adjustments?.includes("early_exit")) return "EE";
  if (day.status === "short_day" || day.early_exit) return "SD";
  if (day.late) return "LT";
  if (day.status === "half_day") return "HD";
  if (day.status === "present") return "P";
  return null;
}

/**
 * Work on a holiday or weekly off approved ahead and not worked yet (client
 * feedback round 6). The day keeps its H or SUN code until it is worked; the
 * calendar notes the approval beside it.
 */
export function holidayWorkApproved(day: AttendanceDay): boolean {
  return Boolean(day.adjustments?.includes("holiday_work") && !day.adjustments.includes("comp_off")
    && day.worked_minutes === 0 && day.status !== "checked_in");
}

/** Leave badges from the API (every approved leave type), CL and SL first. */
export function leaveBadges(day: AttendanceDay): AttendanceBadge[] {
  const fromApi = day.leave_badges ?? [];
  const badges = fromApi.length
    ? fromApi
    : (day.leave_codes ?? []).map((code) => LEAVE_LEGEND.find((entry) => entry.code === code)!).filter(Boolean);
  return badges.map(({ code, label }) => ({ code, label, tone: leaveTone(code) }));
}

/** The day's codes: the API's `codes`, else the fallback code and leave badges. */
export function dayCodes(day: AttendanceDay): string[] {
  if (Array.isArray(day.codes)) return day.codes;
  const fixed = fallbackCode(day);
  const leave = leaveBadges(day).map((badge) => badge.code).filter((code) => code !== fixed);
  return fixed ? [fixed, ...leave] : leave;
}

/** A badge for any code: a fixed code, else a leave badge with the best label known. */
export function codeBadge(code: string, leaveLabels?: ReadonlyMap<string, string>): AttendanceBadge {
  if (isFixedCode(code)) return ATTENDANCE_CODES[code];
  const label = leaveLabels?.get(code) ?? LEAVE_LEGEND.find((entry) => entry.code === code)?.label ?? code;
  return { code, label, tone: leaveTone(code) };
}

/** Each badge carries its own meaning, so its tooltip and accessible name match it. */
export function attendanceBadges(day: AttendanceDay): AttendanceBadge[] {
  const labels = new Map(leaveBadges(day).map((badge) => [badge.code, badge.label]));
  return dayCodes(day).map((code) => codeBadge(code, labels));
}

type LeaveTypeBadge = Pick<AttendanceLeaveType, "code" | "label">;

/**
 * The codes for a legend or a code filter: every fixed code, CL and SL, the
 * leave types given (from `/attendance/codes` or `/me`), then any other badge
 * seen in the days.
 */
export function attendanceLegend(days: readonly AttendanceDay[], leaveTypes: readonly LeaveTypeBadge[] = []): AttendanceBadge[] {
  const leave = new Map<string, AttendanceBadge>(LEAVE_LEGEND.map((badge) => [badge.code, badge]));
  for (const type of leaveTypes) {
    if (!leave.has(type.code) && !isFixedCode(type.code)) leave.set(type.code, { code: type.code, label: type.label, tone: leaveTone(type.code) });
  }
  const extra = new Map<string, AttendanceBadge>();
  for (const day of days) {
    for (const badge of attendanceBadges(day)) {
      if (!isFixedCode(badge.code) && !leave.has(badge.code)) extra.set(badge.code, badge);
    }
  }
  return [
    ...Object.values(ATTENDANCE_CODES),
    ...leave.values(),
    ...[...extra.values()].sort((a, b) => a.code.localeCompare(b.code)),
  ];
}

/** A code typed into a URL: one to three letters (fixed codes and leave badges). */
export const MAX_CODE_FILTERS = 50;
export function cleanCodes(values: readonly string[] | null | undefined): string[] {
  const out: string[] = [];
  for (const raw of values ?? []) {
    const code = raw.trim().toUpperCase();
    if (/^[A-Z]{1,3}$/.test(code) && !out.includes(code)) out.push(code);
  }
  return out.slice(0, MAX_CODE_FILTERS);
}

export const ADJUSTMENT_LABELS: Record<AttendanceAdjustment["adjustment_type"], string> = {
  missed_punch: "Missed/wrong punch",
  late_waiver: "Late waiver",
  early_exit: "Early exit",
  on_duty: "On duty",
  holiday_work: "Work on holiday",
  comp_off: "Comp-off",
};

/** A request's name. Attendance Regularization replaced punch corrections in round 5. */
export function requestLabel(request: AttendanceRequest): string {
  if (request.kind === "leave") return request.leave_type === "lop" ? "Loss of pay" : leaveLabel(request.leave_type ?? "leave");
  if (request.adjustment_type) return ADJUSTMENT_LABELS[request.adjustment_type];
  return "Punch correction (earlier)";
}

export function monthDays(month: string) {
  const [year, number] = month.split("-").map(Number);
  return Array.from({ length: new Date(Date.UTC(year, number, 0)).getUTCDate() },
    (_, index) => `${month}-${String(index + 1).padStart(2, "0")}`);
}
