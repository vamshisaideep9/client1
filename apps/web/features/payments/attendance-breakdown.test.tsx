import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import {
  AttendanceBreakdownDialog,
  AttendanceBreakdownView,
  breakdownPath,
  type AttendanceBreakdown,
} from "./attendance-breakdown";

// Fictional month: November 2026 has 25 working days (5 Sundays).
const breakdown: AttendanceBreakdown = {
  month: "2026-11-01",
  business_line: "loans",
  closed: true,
  name: "Demo Telecaller",
  staff_code: "DEMO-01",
  working_days: 25,
  payable_days: 25,
  lop_units: 5,
  lop_days: 1.25,
  paid_days: 23.75,
  employment_start: "2026-11-01",
  employment_end: "2026-11-30",
  issue: "",
  components: [
    { key: "Basic", label: "Basic", monthly_paise: 2_500_000, paid_paise: 2_375_000 },
    {
      key: "house_rent_allowance",
      label: "House Rent Allowance",
      monthly_paise: 1_000_000,
      paid_paise: 950_000,
    },
  ],
  days: [
    { day: "2026-11-01", code: null, codes: [], status: "week_off", lop_units: 0, sunday: true, employed: true, explanation: "" },
    { day: "2026-11-02", code: "A", codes: ["A"], status: "absent", lop_units: 4, sunday: false, employed: true, explanation: "" },
    { day: "2026-11-03", code: "P", codes: ["P", "LT"], status: "present", lop_units: 1, sunday: false, employed: true, explanation: "LT #6: 0.25 day added after daily cap" },
    { day: "2026-11-04", code: null, codes: [], status: "", lop_units: null, sunday: false, employed: false, explanation: "" },
  ],
};

describe("attendance calculation", () => {
  it("targets the caller's own month unless a person is named", () => {
    expect(breakdownPath("loans", "2026-11-01")).toBe(
      "/attendance-breakdown?line=loans&month=2026-11-01",
    );
    expect(breakdownPath("real_estate", "2026-11", "user-1")).toBe(
      "/attendance-breakdown?line=real_estate&month=2026-11-01&user_id=user-1",
    );
    expect(breakdownPath("loans", "2026-11", undefined, "slip-1")).toContain("&payslip_id=slip-1");
  });

  it("shows the day counts, the proration formula and the paid components", () => {
    const markup = renderToStaticMarkup(<AttendanceBreakdownView breakdown={breakdown} />);
    expect(markup).toContain("Working days");
    expect(markup).toContain("1.25 days");
    expect(markup).toContain("23.75");
    expect(markup).toContain("25 payable days × 4 − 5");
    expect(markup).toContain("House Rent Allowance");
    expect(markup).toContain("₹23,750");
    expect(markup).toContain("₹9,500");
  });

  it("lists each employed day with its codes and loss of pay", () => {
    const markup = renderToStaticMarkup(<AttendanceBreakdownView breakdown={breakdown} />);
    expect(markup).toContain("P, LT");
    expect(markup).toContain("1 day (4 of 4 quarters)");
    expect(markup).toContain("0.25 day (1 of 4 quarters)");
    // Days outside the employment window are not part of the calculation.
    expect(markup).not.toContain("4 Nov");
  });

  it("surfaces an unresolved month", () => {
    const markup = renderToStaticMarkup(
      <AttendanceBreakdownView
        breakdown={{ ...breakdown, issue: "Resolve missing attendance or loss-of-pay units." }}
      />,
    );
    expect(markup).toContain('role="alert"');
    expect(markup).toContain("Resolve missing attendance");
  });

  it("shows only issued totals when a historical payslip has no saved daily detail", () => {
    const markup = renderToStaticMarkup(<AttendanceBreakdownView breakdown={{
      ...breakdown, payslip_id: "slip-1", days: [], issue: "Only the totals saved with this payslip are available.",
    }} />);
    expect(markup).toContain("Issued payslip PAY-slip-1");
    expect(markup).toContain("Only the totals saved");
    expect(markup).not.toContain("Paid amount =");
    expect(markup).not.toContain("Attendance by day");
  });

  it("opens from a button and loads nothing until opened", () => {
    const markup = renderToStaticMarkup(<AttendanceBreakdownDialog line="loans" month="2026-11-01" />);
    expect(markup).toContain("View attendance calculation");
    expect(markup).not.toContain("Loading attendance");
  });
});
