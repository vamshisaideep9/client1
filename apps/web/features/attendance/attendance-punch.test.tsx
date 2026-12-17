import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { ApiResponse } from "@/lib/api/client";
import type { AttendanceDay, AttendanceMine } from "@/lib/attendance-api";

import { PUNCH_TIMEOUT_MESSAGE, punchOutcome, punchPhase } from "./attendance-punch";
import { AttendanceClock } from "./staff-attendance-view";

vi.stubGlobal("React", React);

const DAY = "2026-11-21";
const ist = (time: string) => `${DAY}T${time}+05:30`;
const at = (time: string) => Date.parse(ist(time));

const RUNNING: AttendanceDay = {
  staff_profile_id: "50000000-0000-4000-8000-000000000002", day: DAY, policy_version: 1,
  status: "checked_in", source: "clock", check_in: ist("09:30:00"), check_out: null,
  original_check_in: ist("09:30:00"), original_check_out: null, worked_minutes: 0,
  late: false, early_exit: false, leave_units: 0,
};

function attendance(time: string, today: AttendanceDay | null = null): AttendanceMine {
  return {
    policy: {
      version: 1, effective_from: "2026-01-01", session_clock: true, weekly_off: [6], shift_start_minute: 570,
      shift_minutes: 540, grace_minutes: 15, half_day_minutes: 240, full_day_minutes: 480, leave_quotas: {},
      late_penalty_rule: { free: 3, steps: [4, 2], then: 1 },
    },
    server_time: new Date(at(time)).toISOString(), work_day: DAY, today,
    days: [], holidays: [], requests: [], balance_year: 2026, balances: [],
  };
}

// The disabled attribute, not the `disabled:` utility classes.
const DISABLED_BUTTON = /<button[^>]*\sdisabled=""/;

const recorded = (row: AttendanceDay): ApiResponse<AttendanceDay> => ({ ok: true, status: 200, data: row });

describe("attendance punch window", () => {
  it("opens at 9:15 am and closes at 6:45 pm IST", () => {
    expect(punchPhase(DAY, at("09:14:59"))).toBe("before");
    expect(punchPhase(DAY, at("09:15:00"))).toBe("open");
    expect(punchPhase(DAY, at("18:44:59"))).toBe("open");
    expect(punchPhase(DAY, at("18:45:00"))).toBe("after");
  });

  it("states the window in the timeout message", () => {
    expect(PUNCH_TIMEOUT_MESSAGE).toBe("Timeout — attendance login opens at 9:15 am and logout closes at 6:45 pm IST.");
  });
});

describe("attendance Login and Logout presses", () => {
  it("times out before 9:15 am without calling the API", async () => {
    const send = vi.fn(async () => recorded(RUNNING));
    expect(await punchOutcome(punchPhase(DAY, at("09:14:59")), false, send)).toEqual({ timeout: true });
    expect(send).not.toHaveBeenCalled();
  });

  it("records a login inside the window", async () => {
    const send = vi.fn(async () => recorded(RUNNING));
    const outcome = await punchOutcome(punchPhase(DAY, at("09:15:00")), false, send);
    expect(send).toHaveBeenCalledExactlyOnceWith(true);
    expect(outcome).toEqual({ timeout: false, recorded: true, confirmed: true, message: "Attendance login recorded." });
  });

  it("records a logout inside the window and reports a refusal", async () => {
    const present = { ...RUNNING, status: "present" as const, check_out: ist("18:00:00") };
    const send = vi.fn(async () => recorded(present));
    expect(await punchOutcome("open", true, send)).toEqual({ timeout: false, recorded: true, confirmed: true, message: "Attendance logout recorded." });
    expect(send).toHaveBeenCalledExactlyOnceWith(false);

    const refused = vi.fn(async (): Promise<ApiResponse<AttendanceDay>> => ({ ok: false, status: 409, error: "Try again." }));
    expect(await punchOutcome("open", true, refused)).toEqual({ timeout: false, recorded: false, confirmed: false, message: "Try again." });
  });

  it("explains a shift the server already closed at midnight", async () => {
    const closed = { ...RUNNING, status: "absent" as const, system_check_out: ist("00:00:00") };
    const outcome = await punchOutcome("open", true, vi.fn(async () => recorded(closed)));
    expect(outcome).toMatchObject({ recorded: true, confirmed: false, message: "Your previous shift closed at midnight IST without a logout." });
  });

  it("times out a logout at or after 6:45 pm without calling the API", async () => {
    const send = vi.fn(async () => recorded(RUNNING));
    expect(await punchOutcome(punchPhase(DAY, at("18:45:00")), true, send)).toEqual({ timeout: true });
    expect(await punchOutcome(punchPhase(DAY, at("22:10:00")), false, send)).toEqual({ timeout: true });
    expect(send).not.toHaveBeenCalled();
  });
});

describe("attendance clock", () => {
  it("detects a disabled button by its attribute only", () => {
    expect('<button class="disabled:opacity-50" disabled="">Login</button>').toMatch(DISABLED_BUTTON);
    expect('<button class="disabled:opacity-50">Login</button>').not.toMatch(DISABLED_BUTTON);
  });

  it("keeps Login enabled before 9:15 am and explains the window", () => {
    const markup = renderToStaticMarkup(<AttendanceClock payload={attendance("09:14:59")} refresh={() => {}} />);
    expect(markup).toMatch(/<button[^>]*>Login<\/button>/);
    expect(markup).not.toMatch(DISABLED_BUTTON);
    expect(markup).not.toContain("aria-disabled");
    expect(markup).toContain("Attendance opens at 9:15 am and closes at 6:45 pm IST.");
    expect(markup).not.toContain("For a missed logout");
    // Nothing has been pressed yet.
    expect(markup).not.toContain("Timeout");
    expect(markup).not.toContain('role="status"');
  });

  it("shows Login without the window note inside the window", () => {
    const markup = renderToStaticMarkup(<AttendanceClock payload={attendance("10:00:00")} refresh={() => {}} />);
    expect(markup).toMatch(/<button[^>]*>Login<\/button>/);
    expect(markup).not.toMatch(DISABLED_BUTTON);
    expect(markup).not.toContain("Attendance opens at 9:15 am");
  });

  it("keeps Logout enabled after 6:45 pm with the missed-logout hint", () => {
    const markup = renderToStaticMarkup(<AttendanceClock payload={attendance("18:45:00", RUNNING)} refresh={() => {}} />);
    expect(markup).toMatch(/<button[^>]*>Logout<\/button>/);
    expect(markup).not.toMatch(DISABLED_BUTTON);
    expect(markup).toContain("Attendance opens at 9:15 am and closes at 6:45 pm IST.");
    expect(markup).toContain("For a missed logout, select the date in Attendance and request an Attendance Regularization.");
  });
});
