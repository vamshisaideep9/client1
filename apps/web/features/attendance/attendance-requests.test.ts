import { describe, expect, it } from "vitest";

import type { AttendanceDay, AttendanceMine } from "@/lib/attendance-api";
import {
  addDays, balanceText, dayCalendar, leaveGroups, policyWeekday, requestKindsForDay, requestKindsForEntry,
  type DayRequestContext,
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

  it("offers work on holiday for past or current days off, not working days or the future", () => {
    expect(requestKindsForDay({ ...base, date: "2026-11-15", calendar: "week_off" })).toEqual(["holiday_work", "correction"]);
    expect(requestKindsForDay({ ...base, date: "2026-11-14", calendar: "holiday" })).toContain("holiday_work");
    expect(requestKindsForDay({ ...base, date: "2026-11-20", calendar: "working" })).not.toContain("holiday_work");
    expect(requestKindsForDay({ ...base, date: "2026-11-29", calendar: "week_off" })).toEqual([]);
  });

  it("offers corrections and regularizations for the past, leave and on duty for the future", () => {
    const late = day({ day: "2026-11-20", late: true, early_exit: true });
    expect(requestKindsForDay({ ...base, date: "2026-11-20", calendar: "working", day: late }))
      .toEqual(["correction", "late_waiver", "early_exit", "on_duty"]);
    expect(requestKindsForDay({ ...base, date: TODAY, calendar: "working" })).toEqual(["correction", "leave", "on_duty"]);
    expect(requestKindsForDay({ ...base, date: "2026-11-24", calendar: "working" })).toEqual(["leave", "on_duty"]);
    expect(requestKindsForDay({ ...base, date: "2026-11-24", calendar: "working", canRequestLeave: false })).toEqual(["on_duty"]);
  });

  it("drops regularizations without the session clock and days outside employment", () => {
    expect(requestKindsForDay({ ...base, sessionClock: false, date: "2026-11-24", calendar: "working" })).toEqual(["leave"]);
    expect(requestKindsForDay({ ...base, sessionClock: false, date: "2026-11-15", calendar: "week_off" })).toEqual(["correction"]);
    expect(requestKindsForDay({ ...base, date: "2026-11-02", calendar: "working", employmentStart: "2026-11-10" })).toEqual([]);
    expect(requestKindsForDay({ ...base, date: "2026-11-24", calendar: "working", employmentEnd: "2026-11-22" })).toEqual([]);
  });

  it("does not offer an exception the day already has", () => {
    const covered = day({ day: "2026-11-20", late: true, adjustments: ["late_waiver", "on_duty"] });
    expect(requestKindsForDay({ ...base, date: "2026-11-20", calendar: "working", day: covered })).toEqual(["correction"]);
  });

  it("lists comp-off among regularizations only when a day is eligible", () => {
    expect(requestKindsForEntry("regularization", [])).not.toContain("comp_off");
    expect(requestKindsForEntry("regularization", ["2026-11-15"])).toContain("comp_off");
    expect(requestKindsForEntry("leave", ["2026-11-15"])).toEqual(["leave"]);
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
