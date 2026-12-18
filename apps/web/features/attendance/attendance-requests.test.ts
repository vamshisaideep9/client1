import { describe, expect, it } from "vitest";

import type { AttendanceDay, AttendanceMine } from "@/lib/attendance-api";
import { placeApiErrors } from "@/lib/form-validation";
import {
  REQUEST_KIND_LABELS, addDays, balanceText, dayCalendar, holidayWorkDateProblem, leaveGroups, missedPunchFits, policyWeekday,
  requestFieldErrors, requestKindsForDay, requestKindsForEntry, requestServerFields,
  type DayCalendar, type DayRequestContext, type HolidayWorkDateContext, type RequestInputs,
} from "./attendance-requests";

const TODAY = "2026-11-21";
const base: Omit<DayRequestContext, "date" | "calendar"> = {
  today: TODAY, compOffDays: [], sessionClock: true, canRequestLeave: true,
};

function day(extra: Partial<AttendanceDay>): AttendanceDay {
  return {
    staff_profile_id: "s", day: "2026-11-03", policy_version: 1, status: "present", source: "clock",
    check_in: null, check_out: null, original_check_in: null, original_check_out: null,
    worked_minutes: 0, late: false, leave_units: 0, early_exit: false, ...extra,
  };
}

describe("request field errors", () => {
  const inputs: RequestInputs = { start: TODAY, end: TODAY, day: TODAY, end_day: "", reason: "Family event", halfDay: false };

  it("reports a leave problem at the date, session or reason it is about", () => {
    expect(requestFieldErrors("leave", inputs, TODAY)).toEqual({});
    expect(requestFieldErrors("leave", { ...inputs, start: "", end: "", reason: " a " }, TODAY)).toEqual({
      start: "Choose the first day of leave.",
      end: "Choose the last day of leave.",
      reason: "Enter a reason of at least three characters.",
    });
    expect(requestFieldErrors("leave", { ...inputs, start: "2026-11-20" }, TODAY)).toEqual({ start: "Choose today or a later date." });
    expect(requestFieldErrors("leave", { ...inputs, start: "2026-11-23", end: "2026-11-22" }, TODAY))
      .toEqual({ end: "The last day cannot be before the first day." });
    // 31 days is the API's limit; the 32nd is refused.
    expect(requestFieldErrors("leave", { ...inputs, end: "2026-12-21" }, TODAY)).toEqual({});
    expect(requestFieldErrors("leave", { ...inputs, end: "2026-12-22" }, TODAY)).toEqual({ end: "Request up to 31 days at a time." });
    expect(requestFieldErrors("leave", { ...inputs, end: "2026-11-22", halfDay: true }, TODAY))
      .toEqual({ session: "Half-day leave must be within one day." });
  });

  it("reports a correction problem at the work date, and only plans duty and holiday work ahead", () => {
    expect(requestFieldErrors("late_waiver", { ...inputs, day: "" }, TODAY)).toEqual({ day: "Choose the work date." });
    const ahead = { ...inputs, day: "2026-11-22" };
    expect(requestFieldErrors("late_waiver", ahead, TODAY)).toEqual({ day: "Choose today or an earlier date." });
    expect(requestFieldErrors("on_duty", ahead, TODAY)).toEqual({});
    expect(requestFieldErrors("holiday_work", ahead, TODAY)).toEqual({});
  });

  it("reports a comp-off problem at the day off", () => {
    const compOff = { ...inputs, day: "2026-11-15" };
    expect(requestFieldErrors("comp_off", { ...compOff, end_day: "2026-11-20" }, TODAY)).toEqual({});
    for (const end_day of ["2026-11-15", "2027-06-01"]) {
      expect(Object.keys(requestFieldErrors("comp_off", { ...compOff, end_day }, TODAY))).toEqual(["end_day"]);
    }
  });

  it("places an API refusal only at the inputs this kind of request shows", () => {
    const refused = (field: string) => ({ error: "Refused.", issues: [{ field, message: "Refused." }] });
    expect(placeApiErrors(refused("leave_session"), requestServerFields("leave")).fieldErrors).toEqual({ session: "Refused." });
    expect(placeApiErrors(refused("end_day"), requestServerFields("leave")).fieldErrors).toEqual({ end: "Refused." });
    expect(placeApiErrors(refused("end_day"), requestServerFields("comp_off")).fieldErrors).toEqual({ end_day: "Refused." });
    for (const [kind, field] of [["late_waiver", "end_day"], ["comp_off", "kind"]] as const) {
      expect(placeApiErrors(refused(field), requestServerFields(kind))).toEqual({ fieldErrors: {}, formError: "Refused." });
    }
  });
});

describe("requests offered for a calendar day", () => {
  it("offers comp-off only for a day the API lists as eligible", () => {
    const sunday = "2026-11-15";
    const worked = day({ day: sunday, calendar_status: "week_off", adjustments: ["holiday_work"] });
    expect(requestKindsForDay({ ...base, date: sunday, calendar: "week_off", day: worked })).not.toContain("comp_off");
    const kinds = requestKindsForDay({ ...base, date: sunday, calendar: "week_off", day: worked, compOffDays: [sunday] });
    expect(kinds[0]).toBe("comp_off");
    // Work on the holiday is already approved, so it is not offered again.
    expect(kinds).not.toContain("holiday_work");
  });

  it("offers work on holiday for any day off, also ahead, never for a working day", () => {
    expect(requestKindsForDay({ ...base, date: "2026-11-15", calendar: "week_off" })).toEqual(["holiday_work"]);
    expect(requestKindsForDay({ ...base, date: "2026-11-14", calendar: "holiday" })).toContain("holiday_work");
    expect(requestKindsForDay({ ...base, date: "2026-11-20", calendar: "working" })).not.toContain("holiday_work");
    // Round 6: a weekly off or holiday ahead can have its work approved before the day.
    expect(requestKindsForDay({ ...base, date: "2026-11-29", calendar: "week_off" })).toEqual(["holiday_work"]);
    expect(requestKindsForDay({ ...base, date: "2026-12-25", calendar: "holiday" })).toEqual(["holiday_work"]);
    expect(requestKindsForDay({ ...base, date: "2026-11-24", calendar: "working" })).not.toContain("holiday_work");
    // Approved ahead and not worked yet: not offered again, and no comp-off before the shift.
    const ahead = day({ day: "2026-11-29", status: "week_off", calendar_status: "week_off", adjustments: ["holiday_work"] });
    expect(requestKindsForDay({ ...base, date: "2026-11-29", calendar: "week_off", day: ahead })).toEqual([]);
    // Without the session clock or outside employment, nothing.
    expect(requestKindsForDay({ ...base, sessionClock: false, date: "2026-11-29", calendar: "week_off" })).toEqual([]);
    expect(requestKindsForDay({ ...base, date: "2026-11-29", calendar: "week_off", employmentEnd: "2026-11-28" })).toEqual([]);
  });

  it("offers regularizations for the past, leave and on duty for the future", () => {
    const late = day({ day: "2026-11-20", late: true, early_exit: true });
    expect(requestKindsForDay({ ...base, date: "2026-11-20", calendar: "working", day: late }))
      .toEqual(["late_waiver", "early_exit", "on_duty"]);
    expect(requestKindsForDay({ ...base, date: "2026-11-19", calendar: "working" })).toEqual(["missed_punch", "on_duty"]);
    expect(requestKindsForDay({ ...base, date: TODAY, calendar: "working" })).toEqual(["missed_punch", "leave", "on_duty"]);
    expect(requestKindsForDay({ ...base, date: "2026-11-24", calendar: "working" })).toEqual(["leave", "on_duty"]);
    expect(requestKindsForDay({ ...base, date: "2026-11-24", calendar: "working", canRequestLeave: false })).toEqual(["on_duty"]);
  });

  it("drops regularizations without the session clock and days outside employment", () => {
    expect(requestKindsForDay({ ...base, sessionClock: false, date: "2026-11-24", calendar: "working" })).toEqual(["leave"]);
    expect(requestKindsForDay({ ...base, sessionClock: false, date: "2026-11-15", calendar: "week_off" })).toEqual([]);
    // A missed or wrong punch also covers days under the earlier clock.
    expect(requestKindsForDay({ ...base, sessionClock: false, date: "2026-11-19", calendar: "working" })).toEqual(["missed_punch"]);
    expect(requestKindsForDay({ ...base, date: "2026-11-02", calendar: "working", employmentStart: "2026-11-10" })).toEqual([]);
    expect(requestKindsForDay({ ...base, date: "2026-11-24", calendar: "working", employmentEnd: "2026-11-22" })).toEqual([]);
  });

  it("does not offer an exception the day already has", () => {
    const covered = day({ day: "2026-11-20", late: true, adjustments: ["late_waiver", "on_duty"] });
    expect(requestKindsForDay({ ...base, date: "2026-11-20", calendar: "working", day: covered })).toEqual([]);
    // A regularized day is present: its late login can still be waived, nothing else.
    const regularized = day({ day: "2026-11-19", late: true, adjustments: ["missed_punch"] });
    expect(requestKindsForDay({ ...base, date: "2026-11-19", calendar: "working", day: regularized })).toEqual(["late_waiver"]);
  });

  it("offers a missed or wrong punch only for a working day that is not already present", () => {
    const fits = (date: string, extra?: Partial<AttendanceDay>, calendar: DayRequestContext["calendar"] = "working") =>
      missedPunchFits({ ...base, date, calendar, day: extra ? day({ day: date, ...extra }) : undefined });
    const autoLogout = { status: "absent", check_out: null, system_check_out: "2026-11-19T18:30:00Z" } as const;
    expect(fits("2026-11-19", autoLogout)).toBe(true);
    expect(fits("2026-11-19", { status: "short_day", early_exit: true })).toBe(true);
    expect(fits("2026-11-19", { status: "on_leave", leave_units: 1 })).toBe(true);
    expect(fits("2026-11-19")).toBe(true);
    expect(fits("2026-11-19", { status: "present" })).toBe(false);
    expect(fits("2026-11-19", { status: "on_leave", leave_units: 2 })).toBe(false);
    expect(fits("2026-11-19", { ...autoLogout, adjustments: ["missed_punch"] })).toBe(false);
    expect(fits("2026-11-15", undefined, "week_off")).toBe(false);
    expect(fits("2026-11-14", undefined, "holiday")).toBe(false);
    expect(fits("2026-11-24")).toBe(false);
    // Logged in today: log out first. A login left open on an earlier day can still be regularized.
    expect(fits(TODAY, { status: "checked_in", check_out: null })).toBe(false);
    expect(fits("2026-11-19", { status: "checked_in", check_out: null })).toBe(true);
  });

  it("lists every regularization type behind one button, missed or wrong punch first", () => {
    expect(requestKindsForEntry("regularization", [])).toEqual(["missed_punch", "late_waiver", "early_exit", "on_duty", "holiday_work"]);
    expect(requestKindsForEntry("regularization", ["2026-11-15"])).toEqual(["missed_punch", "late_waiver", "early_exit", "on_duty", "holiday_work", "comp_off"]);
    expect(requestKindsForEntry("regularization", ["2026-11-15"], false)).toEqual(["missed_punch"]);
    expect(requestKindsForEntry("leave", ["2026-11-15"])).toEqual(["leave"]);
    expect(REQUEST_KIND_LABELS.missed_punch).toBe("Missed/wrong punch");
    expect(Object.keys(REQUEST_KIND_LABELS)).not.toContain("correction");
  });

  it("opens only work on holiday from its own button, and nothing without the session clock", () => {
    expect(requestKindsForEntry("holiday_work", [])).toEqual(["holiday_work"]);
    expect(requestKindsForEntry("holiday_work", ["2026-11-15"])).toEqual(["holiday_work"]);
    expect(requestKindsForEntry("holiday_work", [], false)).toEqual([]);
    expect(REQUEST_KIND_LABELS.holiday_work).toBe("Work on holiday");
  });
});

describe("work on holiday date", () => {
  const check = (date: string, calendar: DayCalendar | null, extra: Partial<HolidayWorkDateContext> = {}) =>
    holidayWorkDateProblem({ date, calendar, ...extra });

  it("accepts a holiday or weekly off, past, today or ahead", () => {
    expect(check("2026-11-29", "week_off")).toBeNull();
    expect(check("2026-12-25", "holiday")).toBeNull();
    expect(check("2026-11-15", "week_off")).toBeNull();
  });

  it("refuses a working day, an empty date and dates outside employment", () => {
    expect(check("2026-11-24", "working")).toBe("This is a working day. Choose a holiday or weekly off.");
    expect(check("", null)).toBe("Choose the holiday or weekly off.");
    expect(check("2026-11-29", "week_off", { employmentEnd: "2026-11-28" })).toBe("Choose a date within your employment period.");
    expect(check("2026-11-01", "week_off", { employmentStart: "2026-11-02" })).toBe("Choose a date within your employment period.");
  });

  it("refuses a day whose work is already approved", () => {
    const approved = day({ day: "2026-11-29", calendar_status: "week_off", adjustments: ["holiday_work"] });
    expect(check("2026-11-29", "week_off", { day: approved })).toBe("Work on this day is already approved.");
  });

  it("leaves a date in an unread month to the API", () => {
    expect(check("2027-01-05", null)).toBeNull();
  });

  it("reads the date's calendar day from that month's attendance", () => {
    const december = {
      days: [], holidays: [{ day: "2026-12-25", name: "Christmas" }], policy: { weekly_off: [6] },
    } as unknown as Pick<AttendanceMine, "days" | "holidays" | "policy">;
    expect(check("2026-12-25", dayCalendar("2026-12-25", december))).toBeNull();
    expect(check("2026-12-27", dayCalendar("2026-12-27", december))).toBeNull();
    expect(check("2026-12-24", dayCalendar("2026-12-24", december))).toBe("This is a working day. Choose a holiday or weekly off.");
  });
});

describe("day calendar", () => {
  const payload = {
    days: [day({ day: "2026-11-03", calendar_status: "absent" }), day({ day: "2026-11-04", status: "holiday" })],
    holidays: [{ day: "2026-11-14", name: "Festival" }],
    policy: { weekly_off: [6] },
  } as unknown as Pick<AttendanceMine, "days" | "holidays" | "policy">;

  it("reads recorded days, holidays and the weekly day off", () => {
    expect(policyWeekday("2026-11-15")).toBe(6);
    expect(dayCalendar("2026-11-03", payload)).toBe("working");
    expect(dayCalendar("2026-11-04", payload)).toBe("holiday");
    expect(dayCalendar("2026-11-14", payload)).toBe("holiday");
    expect(dayCalendar("2026-11-15", payload)).toBe("week_off");
    expect(dayCalendar("2026-11-16", payload)).toBe("working");
    expect(addDays("2026-11-15", 30)).toBe("2026-12-15");
  });
});

describe("leave types", () => {
  it("groups paid leave apart from loss of pay", () => {
    const groups = leaveGroups({
      policy: null,
      leave_types: [
        { leave_type: "casual", code: "CL", label: "Casual leave", paid: true },
        { leave_type: "sick", code: "SL", label: "Sick leave", paid: true },
        { leave_type: "lop", code: "LOP", label: "Loss of pay", paid: false },
      ],
    });
    expect(groups.paid.map((type) => type.leave_type)).toEqual(["casual", "sick"]);
    expect(groups.unpaid.map((type) => type.leave_type)).toEqual(["lop"]);
  });

  it("falls back to the policy's quotas, all paid", () => {
    const groups = leaveGroups({ policy: { leave_quotas: { annual: 20 } } as unknown as AttendanceMine["policy"] });
    expect(groups).toEqual({ paid: [{ leave_type: "annual", label: "Annual", paid: true }], unpaid: [] });
  });

  it("shows balances only for paid leave", () => {
    const payload = { balances: [
      { leave_type: "casual", allocated_units: 8, used_units: 2, paid: true },
      { leave_type: "lop", allocated_units: 0, used_units: 4, paid: false },
    ] };
    expect(balanceText(payload, "casual")).toBe("3 days left of 4");
    expect(balanceText(payload, "lop")).toBeNull();
  });
});
