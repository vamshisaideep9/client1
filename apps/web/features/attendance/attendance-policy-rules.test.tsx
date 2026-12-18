import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { AttendanceMine } from "@/lib/attendance-api";

import {
  DEFAULT_LATE_PENALTY_RULE, attendancePolicyRules, lateRuleApiErrors, lateRuleForm, latePenaltyText, parseLateRuleForm,
  type LatePenaltyRule,
} from "./attendance-policy-rules";
import { AttendancePolicyRulesPanel } from "./attendance-policy-rules-panel";

vi.stubGlobal("React", React);

type Policy = NonNullable<AttendanceMine["policy"]>;

const SESSION: Policy = {
  version: 7, effective_from: "2026-12-16", session_clock: true, weekly_off: [6], shift_start_minute: 570,
  shift_minutes: 540, grace_minutes: 15, half_day_minutes: 240, full_day_minutes: 480,
  leave_quotas: { casual: 12, sick: 6 }, late_penalty_rule: { free: 4, steps: [1], then: 4 },
  monthly_leave_rules: { sick: { accrual_units: 1, carry_units: 4, sandwich: true, certificate_after_days: 2 } },
};

describe("late-login rule text", () => {
  // The API's attendance_sessions.late_penalty_text gives the same sentences.
  it.each<[LatePenaltyRule, string]>([
    [DEFAULT_LATE_PENALTY_RULE, "The first 3 late logins each month are free. The 4th costs 1 day, the 5th ½ day, every later one ¼ day."],
    [{ free: 1, steps: [4], then: 2 }, "The first late login each month is free. The 2nd costs 1 day, every later one ½ day."],
    [{ free: 0, steps: [], then: 1 }, "No late login is free. Every late login costs ¼ day."],
    [{ free: 0, steps: [2], then: 1 }, "No late login is free. The 1st costs ½ day, every later one ¼ day."],
    [{ free: 10, steps: [1, 2], then: 4 }, "The first 10 late logins each month are free. The 11th costs ¼ day, the 12th ½ day, every later one 1 day."],
    [{ free: 20, steps: [0, 4], then: 1 }, "The first 20 late logins each month are free. The 21st costs nothing, the 22nd 1 day, every later one ¼ day."],
    [{ free: 3, steps: [], then: 0 }, "Late logins never cost pay."],
  ])("describes %j", (rule, text) => {
    expect(latePenaltyText(rule)).toBe(text);
  });
});

describe("late-login rule form", () => {
  it("reads a saved rule into the next, the one after and every later one", () => {
    expect(lateRuleForm()).toEqual({ free: "3", next: "4", after: "2", later: "1" });
    // Fewer steps read the same with the later amount filled in.
    expect(lateRuleForm({ free: 2, steps: [], then: 1 })).toEqual({ free: "2", next: "1", after: "1", later: "1" });
    expect(lateRuleForm({ free: 0, steps: [4], then: 2 })).toEqual({ free: "0", next: "4", after: "2", later: "2" });
  });

  it("builds the rule to save, without last steps that cost the same as every later one", () => {
    expect(parseLateRuleForm({ free: "3", next: "4", after: "2", later: "1" })).toEqual({
      rule: DEFAULT_LATE_PENALTY_RULE, errors: {},
    });
    expect(parseLateRuleForm({ free: "4", next: "1", after: "4", later: "4" }).rule).toEqual({ free: 4, steps: [1], then: 4 });
    expect(parseLateRuleForm({ free: "0", next: "1", after: "1", later: "1" }).rule).toEqual({ free: 0, steps: [], then: 1 });
    // A step equal to the later amount still counts when a different one follows it.
    expect(parseLateRuleForm({ free: "2", next: "2", after: "4", later: "2" }).rule).toEqual({ free: 2, steps: [2, 4], then: 2 });
    for (const rule of [DEFAULT_LATE_PENALTY_RULE, { free: 4, steps: [1], then: 4 }, { free: 0, steps: [], then: 1 }]) {
      expect(parseLateRuleForm(lateRuleForm(rule)).rule).toEqual(rule);
    }
  });

  it("puts each problem under its field", () => {
    expect(parseLateRuleForm({ free: "32", next: "3", after: "", later: "2" }).errors).toEqual({
      free: "Free late logins must be 31 or less.",
      next: "Choose none, ¼ day, ½ day or 1 day.",
      after: "Choose none, ¼ day, ½ day or 1 day.",
    });
    expect(parseLateRuleForm({ free: "1.5", next: "0", after: "0", later: "0" }).errors).toEqual({
      free: "Free late logins must be a whole number.",
    });
    expect(parseLateRuleForm({ free: "", next: "0", after: "0", later: "0" }).rule).toBeUndefined();
  });

  it("maps only the rule's API locations to its fields", () => {
    expect(lateRuleApiErrors([
      { field: "late_penalty_rule.free", message: "Allow between 0 and 31 free late logins a month." },
      { field: "late_penalty_rule.steps.1", message: "Choose none, ¼ day, ½ day or 1 day." },
      { field: "late_penalty_rule.then", message: "Choose none, ¼ day, ½ day or 1 day." },
      { field: "shift_minutes", message: "Not a rule field." },
    ])).toEqual({
      free: "Allow between 0 and 31 free late logins a month.",
      after: "Choose none, ¼ day, ½ day or 1 day.",
      later: "Choose none, ¼ day, ½ day or 1 day.",
    });
  });
});

describe("attendance policies and rules for staff", () => {
  it("lists the session clock, the configured late rule, leave and requests", () => {
    const sections = attendancePolicyRules(SESSION);
    expect(sections.map(({ title }) => title)).toEqual(["Working day", "Late logins", "Leave", "Requests and approvals"]);
    const [day, late, leave, requests] = sections.map(({ items }) => items.join(" "));
    expect(day).toContain("Login opens at 9:15 am and logout closes at 6:45 pm IST.");
    expect(day).toContain("shows Timeout and records nothing");
    expect(day).toContain("A login at 9:46 am or later is late.");
    expect(day).toContain("the day counts as absent (AL)");
    expect(day).toContain("Weekly day off: Sunday.");
    expect(late).toContain("The first 4 late logins each month are free. The 5th costs ¼ day, every later one 1 day.");
    expect(leave).toContain("Casual: 6 days a year.");
    expect(leave).toContain("Sick: 0.5 days earned each month. Up to 2 days carry over to the next month.");
    expect(leave).toContain("Leave longer than 2 calendar days needs a medical certificate.");
    expect(leave).toContain("Loss-of-pay leave can always be requested.");
    expect(requests).toContain("within 30 days after approved work on a holiday or weekly off with a full shift");
    expect(requests).toContain("can be requested ahead of the day");
    expect(requests).toContain("then a decision by a different Admin");
  });

  it("describes the earlier clock from its shift settings", () => {
    const sections = attendancePolicyRules({
      ...SESSION, session_clock: false, shift_start_minute: 540, shift_minutes: 480, grace_minutes: 10,
      half_day_minutes: 210, full_day_minutes: 360, weekly_off: [5, 6], leave_quotas: {}, monthly_leave_rules: {},
    });
    expect(sections.map(({ title }) => title)).toEqual(["Working day", "Leave", "Requests and approvals"]);
    const day = sections[0].items.join(" ");
    expect(day).toContain("The shift starts at 9 am IST and lasts 8h 0m. A login more than 10 minutes after the start is late.");
    expect(day).toContain("A full day needs 6h 0m of work and a half day 3h 30m.");
    expect(day).toContain("Weekly day off: Saturday, Sunday.");
    expect(sections[1].items).toEqual(["There is no paid leave allowance."]);
  });

  it("renders headed lists inside a collapsible section, with the late rule always visible", () => {
    const markup = renderToStaticMarkup(<AttendancePolicyRulesPanel policy={SESSION} />);
    expect(markup).toContain("Attendance policies &amp; rules");
    expect(markup).toContain("in force since 16 Dec 2026");
    expect(markup).toMatch(/<p class="text-sm"><span class="font-medium">Late logins: <\/span>The first 4 late logins/);
    expect(markup).toContain("<summary");
    expect(markup.match(/<h3 /g)).toHaveLength(4);
    expect(markup).toContain('aria-labelledby="policy-rules-1"');
    expect(renderToStaticMarkup(<AttendancePolicyRulesPanel policy={null} />)).toBe("");
  });
});
