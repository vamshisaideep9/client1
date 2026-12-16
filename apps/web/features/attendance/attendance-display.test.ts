import { describe, expect, it } from "vitest";

import type { AttendanceDay, AttendanceRequest } from "@/lib/attendance-api";
import {
  ADJUSTMENT_LABELS, ATTENDANCE_CODES, CODE_HUES, FIXED_CODE_ORDER, LEAVE_HUES, attendanceBadges, attendanceLegend,
  cleanCodes, currentMonth, dayCodes, fallbackCode, holidayWorkApproved, leaveHue, leaveTone, previousMonth, requestLabel,
} from "./attendance-display";

/** Tailwind hues that read as one colour family; no two fixed codes may share one. */
const FAMILIES: Record<string, string> = {
  red: "red", rose: "red",
  orange: "orange", amber: "orange",
  brown: "brown",
  yellow: "yellow",
  lime: "lime",
  green: "green", emerald: "green",
  teal: "teal",
  blue: "blue", sky: "blue", cyan: "blue",
  indigo: "indigo",
  violet: "violet", purple: "violet",
  fuchsia: "fuchsia", pink: "fuchsia",
  slate: "neutral", gray: "neutral", zinc: "neutral", neutral: "neutral", stone: "neutral",
};

/** sRGB values of the Tailwind shades the chips use (palette reference values). */
const SHADES: Record<string, Record<number, string>> = {
  brown: { 100: "#efe4d8", 900: "#523829", 950: "#38251a" },
  red: { 100: "#fee2e2", 900: "#7f1d1d", 950: "#450a0a" },
  orange: { 100: "#ffedd5", 900: "#7c2d12", 950: "#431407" },
  yellow: { 100: "#fef9c3", 900: "#713f12", 950: "#422006" },
  lime: { 100: "#ecfccb", 900: "#365314", 950: "#1a2e05" },
  green: { 100: "#dcfce7", 900: "#14532d", 950: "#052e16" },
  teal: { 100: "#ccfbf1", 900: "#134e4a", 950: "#042f2e" },
  blue: { 100: "#dbeafe", 900: "#1e3a8a", 950: "#172554" },
  indigo: { 100: "#e0e7ff", 900: "#312e81", 950: "#1e1b4b" },
  violet: { 100: "#ede9fe", 900: "#4c1d95", 950: "#2e1065" },
  fuchsia: { 100: "#fae8ff", 900: "#701a75", 950: "#4a044e" },
  slate: { 100: "#f1f5f9", 900: "#0f172a", 950: "#020617" },
  sky: { 200: "#bae6fd", 900: "#0c4a6e" },
  emerald: { 200: "#a7f3d0", 900: "#064e3b" },
  rose: { 200: "#fecdd3", 900: "#881337" },
  amber: { 100: "#fef3c7", 950: "#451a03", 200: "#fde68a", 900: "#78350f" },
  purple: { 200: "#e9d5ff", 900: "#581c87" },
  cyan: { 200: "#a5f3fc", 900: "#164e63" },
  pink: { 200: "#fbcfe8", 900: "#831843" },
  stone: { 200: "#e7e5e4", 900: "#1c1917" },
};
const WHITE = "#ffffff";
const SLATE_950 = "#020617";

function luminance(hex: string): number {
  const [r, g, b] = hex.slice(1).match(/.{2}/g)!.map((part) => {
    const value = Number.parseInt(part, 16) / 255;
    return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a: string, b: string): number {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (light + 0.05) / (dark + 0.05);
}

const hues = (tone: string) => [...new Set([...tone.matchAll(/(?:bg|text|border)-([a-z]+)-\d+/g)].map((match) => match[1]))];

function day(extra: Partial<AttendanceDay>): AttendanceDay {
  return {
    staff_profile_id: "s", day: "2026-11-03", policy_version: 1, status: "present", source: "clock",
    check_in: "2026-11-03T04:00:00Z", check_out: "2026-11-03T12:30:00Z", original_check_in: null, original_check_out: null,
    worked_minutes: 480, late: false, leave_units: 0, early_exit: false, ...extra,
  };
}

describe("attendance code colours", () => {
  it("gives every fixed code its own hue family", () => {
    const families = FIXED_CODE_ORDER.map((code) => FAMILIES[CODE_HUES[code]]);
    expect(families.every(Boolean)).toBe(true);
    expect(new Set(families).size).toBe(FIXED_CODE_ORDER.length);
  });

  it("colours each fixed chip only in its declared hue, as a fill", () => {
    for (const code of FIXED_CODE_ORDER) {
      const { tone } = ATTENDANCE_CODES[code];
      expect(hues(tone), code).toEqual([CODE_HUES[code]]);
      expect(tone, code).not.toMatch(/\bborder\b/);
    }
  });

  it("rotates leave badges through outlined hues no fixed code uses", () => {
    const fixed = new Set<string>(Object.values(CODE_HUES));
    for (const hue of LEAVE_HUES) expect(fixed.has(hue), hue).toBe(false);
    for (const code of ["CL", "SL", "LOP", "ANN", "EL", "WFH", "MAT", "PL"]) {
      const tone = leaveTone(code);
      expect(tone, code).toMatch(/\bborder\b/);
      expect(hues(tone).filter((hue) => hue !== "slate"), code).toEqual([leaveHue(code)]);
    }
    expect(new Set(["CL", "SL", "LOP"].map(leaveHue)).size).toBe(3);
    // The same badge keeps the same colour on every screen.
    expect(leaveHue("ANN")).toBe(leaveHue("ANN"));
  });

  it("keeps chip text at WCAG AA contrast in light and dark mode", () => {
    for (const code of FIXED_CODE_ORDER) {
      const shades = SHADES[CODE_HUES[code]];
      expect(contrast(shades[950], shades[100]), `${code} light`).toBeGreaterThanOrEqual(4.5);
      expect(contrast(shades[100], shades[900]), `${code} dark`).toBeGreaterThanOrEqual(4.5);
    }
    for (const hue of LEAVE_HUES) {
      expect(contrast(SHADES[hue][900], WHITE), `${hue} light`).toBeGreaterThanOrEqual(4.5);
      expect(contrast(SHADES[hue][200], SLATE_950), `${hue} dark`).toBeGreaterThanOrEqual(4.5);
    }
  });
});

describe("attendance legend", () => {
  it("explains the round 4 codes and includes the short-day code", () => {
    const legend = attendanceLegend([]);
    const labels = Object.fromEntries(legend.map(({ code, label }) => [code, label]));
    expect(labels).toMatchObject({
      CO: "Comp-off", EE: "Approved early exit", AL: "Auto logout", A: "Absent", WOH: "Work on holiday",
      CL: "Casual leave", SL: "Sick leave",
    });
    expect(labels.SD).toBe("Short day");
    expect(legend.map(({ code }) => code).slice(0, 12)).toEqual(["P", "HD", "LT", "EE", "SD", "A", "AL", "H", "SUN", "OD", "WOH", "CO"]);
    expect(ADJUSTMENT_LABELS.comp_off).toBe("Comp-off");
  });

  it("adds the leave types given and other badges seen, once each", () => {
    const legend = attendanceLegend(
      [day({ codes: ["ANN"], leave_badges: [{ code: "ANN", label: "Annual leave" }] }), day({ codes: ["MAT"], leave_badges: [{ code: "MAT", label: "Maternity" }] })],
      [{ code: "LOP", label: "Loss of pay" }, { code: "ANN", label: "Annual leave" }, { code: "CL", label: "Casual leave" }],
    );
    const codes = legend.map(({ code }) => code);
    expect(codes.slice(12)).toEqual(["CL", "SL", "LOP", "ANN", "MAT"]);
  });
});

describe("day codes", () => {
  it("uses the API's codes when present", () => {
    const row = day({ status: "absent", codes: ["AL", "CL"], code: "AL", leave_badges: [{ code: "CL", label: "Casual leave" }] });
    expect(dayCodes(row)).toEqual(["AL", "CL"]);
    expect(attendanceBadges(row).map(({ label }) => label)).toEqual(["Auto logout", "Casual leave"]);
  });

  it("falls back to the server's priority for an older response", () => {
    expect(fallbackCode(day({ status: "absent", check_out: null, system_check_out: "2026-11-03T18:30:00Z" }))).toBe("AL");
    expect(fallbackCode(day({ status: "absent", check_in: null, check_out: null }))).toBe("A");
    expect(fallbackCode(day({ status: "short_day" }))).toBe("SD");
    expect(fallbackCode(day({ adjustments: ["holiday_work", "comp_off"], calendar_status: "holiday" }))).toBe("CO");
    expect(fallbackCode(day({ status: "checked_in" }))).toBeNull();
    expect(dayCodes(day({ status: "on_leave", leave_codes: ["CL"] }))).toEqual(["CL"]);
  });

  it("shows WOH only once approved holiday work is worked (round 6)", () => {
    const ahead: Partial<AttendanceDay> = { adjustments: ["holiday_work"], check_in: null, check_out: null, worked_minutes: 0 };
    expect(fallbackCode(day({ ...ahead, status: "week_off", calendar_status: "week_off" }))).toBe("SUN");
    expect(fallbackCode(day({ ...ahead, status: "holiday", calendar_status: "holiday" }))).toBe("H");
    expect(fallbackCode(day({ ...ahead, status: "checked_in", check_in: "2026-11-03T04:00:00Z", calendar_status: "week_off" }))).toBeNull();
    expect(fallbackCode(day({ adjustments: ["holiday_work"], status: "present", calendar_status: "week_off" }))).toBe("WOH");

    expect(holidayWorkApproved(day({ ...ahead, status: "week_off", calendar_status: "week_off" }))).toBe(true);
    expect(holidayWorkApproved(day({ ...ahead, status: "checked_in", calendar_status: "week_off" }))).toBe(false);
    expect(holidayWorkApproved(day({ adjustments: ["holiday_work"], calendar_status: "week_off" }))).toBe(false);
    expect(holidayWorkApproved(day({ ...ahead, adjustments: ["holiday_work", "comp_off"], status: "week_off" }))).toBe(false);
    expect(holidayWorkApproved(day({ status: "week_off", calendar_status: "week_off", worked_minutes: 0 }))).toBe(false);
  });

  it("cleans codes read from a URL", () => {
    expect(cleanCodes([" al", "EE", "AL", "bad code", "LOPX", ""])).toEqual(["AL", "EE"]);
    expect(cleanCodes(Array.from({ length: 60 }, (_, index) => String.fromCharCode(65 + (index % 26)) + String.fromCharCode(65 + Math.floor(index / 26))))).toHaveLength(50);
  });
});

describe("request names", () => {
  const request = (extra: Partial<AttendanceRequest>) => ({
    id: "r", staff_profile_id: "s", kind: "adjustment", status: "pending", start_day: "2026-11-20", end_day: "2026-11-20",
    reason: "Punch was missed", leave_type: null, half_day: false, requested_check_in: null, requested_check_out: null,
    approved_units: {}, decisions: [], created_at: "2026-11-21T04:30:00Z", ...extra,
  }) as AttendanceRequest;

  it("names a missed or wrong punch and an earlier punch correction", () => {
    expect(ADJUSTMENT_LABELS.missed_punch).toBe("Missed/wrong punch");
    expect(requestLabel(request({ adjustment_type: "missed_punch" }))).toBe("Missed/wrong punch");
    expect(requestLabel(request({
      kind: "correction", requested_check_in: "2026-11-20T04:00:00Z", requested_check_out: "2026-11-20T12:30:00Z",
    }))).toBe("Punch correction (earlier)");
    expect(requestLabel(request({ kind: "leave", leave_type: "lop" }))).toBe("Loss of pay");
  });

  it("shows a regularized present day as present, or late when the login was late", () => {
    const regularized: Partial<AttendanceDay> = { status: "present", adjustments: ["missed_punch"], early_exit: false };
    expect(fallbackCode(day({ ...regularized, check_out: null, system_check_out: "2026-11-20T18:30:00Z" }))).toBe("P");
    expect(fallbackCode(day({ ...regularized, late: true }))).toBe("LT");
  });
});

describe("attendance month defaults", () => {
  it("uses the current IST month for a staff member's own view", () => {
    expect(currentMonth(new Date("2026-11-21T04:30:00Z"))).toBe("2026-11");
  });

  it("follows IST, not UTC, at the month boundary", () => {
    // 18:30 UTC on 30 Nov is already 00:00 on 1 Dec in IST.
    expect(currentMonth(new Date("2026-11-30T18:30:00Z"))).toBe("2026-12");
    expect(currentMonth(new Date("2026-11-30T18:29:59Z"))).toBe("2026-11");
    expect(previousMonth(new Date("2026-11-30T18:30:00Z"))).toBe("2026-11");
  });

  it("rolls the year in January", () => {
    expect(currentMonth(new Date("2027-01-01T00:00:00+05:30"))).toBe("2027-01");
    expect(previousMonth(new Date("2027-01-01T00:00:00+05:30"))).toBe("2026-12");
  });
});
