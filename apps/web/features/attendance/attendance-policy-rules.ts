import type { components } from "@contracts/generated/schema";
import type { ApiValidationIssue } from "@/lib/api/client";
import type { AttendancePolicy } from "@/lib/attendance-api";
import { apiIssuesToFieldErrors, integerError, type FieldErrors } from "@/lib/form-validation";
import { duration, leaveLabel } from "./attendance-display";
import { COMP_OFF_WINDOW_DAYS } from "./attendance-requests";

/**
 * The late-login loss-of-pay rule (client feedback round 6) and the plain
 * rules shown to staff. The API decides every calculation; these texts only
 * describe the saved policy. `latePenaltyText` says exactly what the API's
 * `attendance_sessions.late_penalty_text` says.
 */
export type LatePenaltyRule = components["schemas"]["AttendanceLatePenaltyRule"];

/** The rule before it could be configured, and the default of every new policy. */
export const DEFAULT_LATE_PENALTY_RULE: LatePenaltyRule = { free: 3, steps: [4, 2], then: 1 };

/** Loss of pay for one late login, in quarter days. */
export const QUARTER_DAY_OPTIONS = [
  { value: 0, label: "None" },
  { value: 1, label: "¼ day" },
  { value: 2, label: "½ day" },
  { value: 4, label: "1 day" },
] as const;
const QUARTER_DAY_WORDS: Record<number, string> = { 0: "nothing", 1: "¼ day", 2: "½ day", 4: "1 day" };
export const MAX_FREE_LATE_LOGINS = 31;

function nth(value: number): string {
  const tens = value % 100;
  const suffix = tens >= 10 && tens <= 20 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[value % 10] ?? "th";
  return `${value}${suffix}`;
}

/** "The first 3 late logins each month are free. The 4th costs 1 day, the 5th ½ day, every later one ¼ day." */
export function latePenaltyText({ free, steps, then }: LatePenaltyRule): string {
  if (!steps.some(Boolean) && !then) return "Late logins never cost pay.";
  const opening = free === 0 ? "No late login is free."
    : free === 1 ? "The first late login each month is free."
      : `The first ${free} late logins each month are free.`;
  const costs: Array<[string, string]> = steps.map((units, index) => [`the ${nth(free + index + 1)}`, QUARTER_DAY_WORDS[units] ?? `${units / 4} day`]);
  costs.push([steps.length || free ? "every later one" : "every late login", QUARTER_DAY_WORDS[then] ?? `${then / 4} day`]);
  const [[subject, amount], ...rest] = costs;
  const sentence = `${subject[0].toUpperCase()}${subject.slice(1)} costs ${amount}${rest.map(([who, units]) => `, ${who} ${units}`).join("")}`;
  return `${opening} ${sentence}.`;
}

/** The Admin editor's fields: free late logins, then the next, the one after and every later one. */
export type LateRuleForm = { free: string; next: string; after: string; later: string };
export type LateRuleField = keyof LateRuleForm;

/** A saved rule as editor values. A rule with fewer than two steps reads the same with `then` filled in. */
export function lateRuleForm(rule: LatePenaltyRule = DEFAULT_LATE_PENALTY_RULE): LateRuleForm {
  return {
    free: String(rule.free),
    next: String(rule.steps[0] ?? rule.then),
    after: String(rule.steps[1] ?? rule.then),
    later: String(rule.then),
  };
}

const ALLOWED_UNITS = new Set<number>(QUARTER_DAY_OPTIONS.map(({ value }) => value));

function unitsError(value: string): string | undefined {
  return ALLOWED_UNITS.has(Number(value)) && value.trim() !== "" ? undefined : "Choose none, ¼ day, ½ day or 1 day.";
}

/** The rule to save, or the problem under each field. */
export function parseLateRuleForm(form: LateRuleForm): { rule?: LatePenaltyRule; errors: FieldErrors<LateRuleField> } {
  const errors: FieldErrors<LateRuleField> = {};
  const free = integerError(form.free, "Free late logins", { required: true, min: 0, max: MAX_FREE_LATE_LOGINS });
  if (free) errors.free = free;
  for (const field of ["next", "after", "later"] as const) {
    const problem = unitsError(form[field]);
    if (problem) errors[field] = problem;
  }
  if (Object.keys(errors).length) return { errors };
  const then = Number(form.later);
  const steps = [Number(form.next), Number(form.after)];
  // As the API stores it: a last step costing the same as every later one changes nothing.
  while (steps.length && steps[steps.length - 1] === then) steps.pop();
  return { rule: { free: Number(form.free), steps, then }, errors };
}

/** API locations of the rule's fields; anything else stays a form-level message. */
export const LATE_RULE_API_FIELDS: Readonly<Record<string, LateRuleField>> = {
  "late_penalty_rule.free": "free",
  "late_penalty_rule.steps.0": "next",
  "late_penalty_rule.steps.1": "after",
  "late_penalty_rule.steps": "next",
  "late_penalty_rule.then": "later",
};

export function lateRuleApiErrors(issues: ApiValidationIssue[] | undefined): FieldErrors<LateRuleField> {
  return apiIssuesToFieldErrors(issues, LATE_RULE_API_FIELDS);
}

function time12(minute: number): string {
  const hours = Math.floor(minute / 60);
  const minutes = minute % 60;
  const suffix = hours >= 12 ? "pm" : "am";
  const hour = hours % 12 || 12;
  return `${hour}${minutes ? `:${String(minutes).padStart(2, "0")}` : ""} ${suffix}`;
}

const WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

function days(units: number): string {
  const value = units / 2;
  return `${value} ${value === 1 ? "day" : "days"}`;
}

export type PolicyRuleSection = { title: string; items: string[] };

/**
 * Every rule staff work under, from the policy in `/me`, grouped for the
 * "Attendance policies & rules" panel. Fixed session-clock times come from
 * the API's `attendance_sessions.py` and `require_punch_window`.
 */
export function attendancePolicyRules(policy: AttendancePolicy): PolicyRuleSection[] {
  const weeklyOff = policy.weekly_off.length
    ? `Weekly day off: ${policy.weekly_off.map((day) => WEEKDAY_NAMES[day]).join(", ")}.`
    : "There is no weekly day off.";
  const punch = "Login opens at 9:15 am and logout closes at 6:45 pm IST. Pressing Login or Logout outside these times shows Timeout and records nothing.";
  const clock: PolicyRuleSection = policy.session_clock ? {
    title: "Working day",
    items: [
      punch,
      "The shift runs from 9:30 am to 6:30 pm IST, with lunch from 1:30 to 2:30 pm.",
      "A login at 9:46 am or later is late.",
      "Log in by 11:30 am and stay until 1:30 pm to cover the morning session. Log in by 2:30 pm and stay until 6:30 pm to cover the afternoon session.",
      "Each session not covered by work or approved leave costs ½ day of pay.",
      "A logout between 2:30 and 6:30 pm is an early exit. One early exit a month can be approved.",
      "Without a logout, the system logs you out at midnight and the day counts as absent (AL) unless approved leave covers it.",
      weeklyOff,
    ],
  } : {
    title: "Working day",
    items: [
      punch,
      `The shift starts at ${time12(policy.shift_start_minute)} IST and lasts ${duration(policy.shift_minutes)}. A login more than ${policy.grace_minutes} minutes after the start is late.`,
      `A full day needs ${duration(policy.full_day_minutes)} of work and a half day ${duration(policy.half_day_minutes)}.`,
      weeklyOff,
    ],
  };
  const sections = [clock];
  if (policy.session_clock) {
    sections.push({
      title: "Late logins",
      items: [
        latePenaltyText(policy.late_penalty_rule ?? DEFAULT_LATE_PENALTY_RULE),
        "Late logins are counted from the 1st of each month. An approved late waiver takes a late login out of the count.",
        "A day never costs more than 1 day of pay.",
      ],
    });
  }
  const leave: string[] = [];
  const monthly = policy.monthly_leave_rules ?? {};
  for (const [kind, units] of Object.entries(policy.leave_quotas)) {
    const rule = monthly[kind];
    if (!rule) {
      leave.push(`${leaveLabel(kind)}: ${days(units)} a year.`);
      continue;
    }
    const carry = rule.carry_units ? ` Up to ${days(rule.carry_units)} carry over to the next month.` : " Unused days do not carry over.";
    const sandwich = rule.sandwich ? " Days off between working days in the same request are counted as leave." : "";
    const certificate = rule.certificate_after_days == null ? ""
      : rule.certificate_after_days === 0 ? " Every request needs a medical certificate."
        : ` Leave longer than ${rule.certificate_after_days} calendar ${rule.certificate_after_days === 1 ? "day" : "days"} needs a medical certificate.`;
    leave.push(`${leaveLabel(kind)}: ${days(rule.accrual_units)} earned each month.${carry}${sandwich}${certificate}`);
  }
  if (!Object.keys(policy.leave_quotas).length) leave.push("There is no paid leave allowance.");
  if (policy.session_clock) leave.push("Loss-of-pay leave can always be requested. Each half day costs ½ day of pay.");
  sections.push({ title: "Leave", items: leave });
  sections.push({
    title: "Requests and approvals",
    items: policy.session_clock ? [
      "Attendance Regularization covers a missed or wrong punch, a late waiver, an early exit, on duty, work on a holiday and a comp-off.",
      "On duty and work on a holiday or weekly off can be requested ahead of the day. Work on a holiday counts once you log in and out that day.",
      `A comp-off is a working day off within ${COMP_OFF_WINDOW_DAYS} days after approved work on a holiday or weekly off with a full shift.`,
      "Every request needs a recommendation from your Team Manager or reviewer, then a decision by a different Admin.",
    ] : [
      "A missed or wrong punch can be regularized. Other regularizations open with the session clock.",
      "Your Team Manager or an Admin decides each request.",
    ],
  });
  return sections;
}
