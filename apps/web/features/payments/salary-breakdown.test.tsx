import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Candidate } from "./finance-client";
import { SalaryBreakdown, rowFromItem, selectionTotals } from "./salary-breakdown";

// Fictional payroll item with every round 4 line.
const item = {
  key: "salary:demo",
  recipient_id: "demo-user",
  name: "Demo Telecaller",
  role: "telecaller",
  amount_paise: 0,
  fixed: { Basic: 2_000_000, house_rent_allowance: 500_000 },
  actual: { Basic: 2_000_000, house_rent_allowance: 500_000 },
  earned_awards: { award: 100_000 },
  incentives: { petrol_allowance: 20_000, performance_bonus: 30_000 },
  advances: { "adv-1": 1_000_000 },
  recoveries: { "adv-0": 250_000 },
  deductions: {
    provident_fund: 180_000,
    income_tax: 15_000,
    esi: 19_875,
    tds: 265_000,
    advance_recovery: 250_000,
  },
  standard_deductions: { provident_fund: 180_000 },
  standard_tds_bps: 1_000,
  standard_esi_bps: 75,
  standard_gst_bps: 0,
  tds_bps: 1_000,
  esi_bps: 75,
  gst_bps: 0,
  loss_units: 0,
  working_days: 25,
  payable_days: 25,
  issue: "",
} as unknown as Candidate;

describe("salary breakdown", () => {
  it("shows the special allowance, contest prize, advance and the new deductions", () => {
    const markup = renderToStaticMarkup(
      <SalaryBreakdown
        item={item}
        editable={false}
        onChange={() => undefined}
        period={{ line: "loans", month: "2026-11-01" }}
      />,
    );
    expect(markup).toContain("House Rent Allowance: ₹5,000");
    expect(markup).toContain("Petrol Allowance: ₹200");
    expect(markup).toContain("Contest Prize: ₹1,000");
    expect(markup).toContain("Advance: ₹10,000");
    expect(markup).toContain("ESI (0.75%): ₹198.75");
    expect(markup).toContain("TDS (10%): ₹2,650");
    expect(markup).toContain("Income Tax: ₹150");
    expect(markup).toContain("Advance Recovery: ₹2,500");
    // Gross ₹36,500 with the advance; rates use ₹26,500 without it.
    expect(markup).toContain("Gross Salary: ₹36,500");
    expect(markup).toContain("View attendance calculation");
  });

  it("totals like the API and keeps calculated lines out of an edited row", () => {
    const totals = selectionTotals(item);
    expect(totals.rateBase).toBe(2_650_000);
    expect(totals.deductions).toEqual({
      provident_fund: 180_000,
      esi: 19_875,
      tds: 265_000,
      advance_recovery: 250_000,
    });
    expect(rowFromItem(item)).toEqual({
      key: "salary:demo",
      incentives: { petrol_allowance: 20_000, performance_bonus: 30_000 },
      // TDS and the recovery are calculated; ESI is a rate here.
      deductions: { provident_fund: 180_000, income_tax: 15_000 },
      tds_bps: 1_000,
      esi_bps: 75,
      gst_bps: 0,
      reason: "",
    });
  });

  it("offers every special allowance entry, income tax and the rates while reviewing", () => {
    const markup = renderToStaticMarkup(
      <SalaryBreakdown
        item={item}
        row={rowFromItem(item)}
        editable
        onChange={() => undefined}
      />,
    );
    for (const label of [
      "House Rent Allowance entry (₹)",
      "Mobile Allowance (₹)",
      "Petrol Allowance (₹)",
      "Income Tax (₹)",
      "ESI rate (%)",
      "GST rate (%)",
      "TDS rate (%)",
    ]) {
      expect(markup).toContain(label);
    }
  });
});
