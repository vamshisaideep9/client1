import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { FinanceSchema } from "./finance-client";
import { PAY_DOCUMENT_PRINT_CSS, PAYSLIP_ADDRESS, Payslip } from "./payslip";

type Doc = FinanceSchema["PayDocument"];

// Fictional payslip only: no real names, accounts, PAN or codes.
const full: Doc = {
  id: "00000000-0000-4000-8000-000000000009",
  kind: "payslip",
  title: "Monthly payslip",
  recipient: "Demo Officer",
  department: "loans",
  category: "salary",
  month: "2026-11-01",
  amount_paise: 11_908_950,
  status: "paid",
  issued_at: "2026-12-02T09:00:00Z",
  receipt_number: "",
  reference: "demo-reference",
  destination: "DEMO ****1777",
  method: "bank_account",
  calendar_days: 30,
  employment_days: 30,
  loss_units: 5,
  earnings: {},
  deductions: {},
  employee_code: "DEMO-EMP-09",
  designation: "Senior Loan Officer",
  date_joined: "2025-04-01",
  payment_mode: "Bank Transfer",
  bank: "DEMO BANK",
  ifsc: "DEMO0000001",
  bank_account: "XXXX1777",
  working_days: 25,
  payable_days: 25,
  lop_days: 1.25,
  paid_days: 23.75,
  tds_bps: 1_000,
  gross_paise: 13_800_000,
  deductions_paise: 1_891_050,
  gender: "Female",
  date_of_birth: "1994-07-15",
  work_location: "Vikarabad",
  pan_masked: "ABCDE****F",
  uan: "DEMO-UAN-1",
  pf_number: "DEMO-PF-1",
  earning_lines: [
    { key: "salary:Basic", label: "Basic", paid: 9_500_000, actual: 10_000_000 },
    {
      key: "house_rent_allowance",
      label: "House Rent Allowance",
      paid: 1_900_000,
      actual: 2_000_000,
      group: "special_allowance",
    },
    {
      key: "mobile_allowance",
      label: "Mobile Allowance",
      paid: 100_000,
      group: "special_allowance",
    },
    {
      key: "petrol_allowance",
      label: "Petrol Allowance",
      paid: 0,
      actual: 0,
      group: "special_allowance",
    },
    { key: "performance_bonus", label: "Performance Bonus", paid: 500_000 },
    { key: "allowance", label: "Allowance", paid: 300_000 },
    { key: "contest_prize", label: "Contest Prize", paid: 500_000 },
    { key: "advance", label: "Advance", paid: 1_000_000 },
  ],
  deduction_lines: [
    { key: "provident_fund", label: "Provident Fund", paid: 180_000 },
    { key: "gratuity", label: "Gratuity", paid: 50_000 },
    { key: "professional_tax", label: "Professional Tax", paid: 20_000 },
    { key: "esi", label: "ESI (0.75%)", paid: 96_000 },
    { key: "tds", label: "TDS (10%)", paid: 1_280_000 },
    { key: "gst", label: "GST", paid: 0 },
    { key: "income_tax", label: "Income Tax", paid: 15_050 },
    { key: "advance_recovery", label: "Advance Recovery", paid: 250_000 },
  ],
};

function positions(markup: string, items: string[]): number[] {
  return items.map((item) => {
    const index = markup.indexOf(item);
    expect(index, item).toBeGreaterThanOrEqual(0);
    return index;
  });
}

function ascending(values: number[]) {
  expect([...values].sort((a, b) => a - b)).toEqual(values);
}

describe("Payslip", () => {
  it("prints the letterhead, the month and every employee field in order", () => {
    const markup = renderToStaticMarkup(<Payslip doc={full} />);
    expect(markup).toContain('aria-label="Payslip for November 2026"');
    expect(markup).toContain('alt="Dhanadhara"');
    expect(markup).toContain(PAYSLIP_ADDRESS);
    expect(PAYSLIP_ADDRESS).toBe("Dhanadhara Sole Proprietorship, APHB Colony, Vikarabad, 501101");
    expect(markup).toContain("Payslip for the month of November 2026");
    ascending(
      positions(markup, [
        ">Emp ID<",
        ">DEMO-EMP-09<",
        ">Emp name<",
        ">Demo Officer<",
        ">Department<",
        ">Loans<",
        ">Designation<",
        ">Senior Loan Officer<",
        ">Gender<",
        ">Female<",
        ">DOB<",
        ">15 Jul 1994<",
        ">Date of joining<",
        ">01 Apr 2025<",
        ">Payable days<",
        ">25<",
        ">LOP<",
        ">1.25<",
        ">No. of working days in the month<",
        ">Location<",
        ">Vikarabad<",
        ">Bank name<",
        ">DEMO BANK<",
        ">Bank A/c no<",
        ">XXXX1777<",
        ">IFSC code<",
        ">DEMO0000001<",
        ">PAN number<",
        ">ABCDE****F<",
        ">UAN number<",
        ">DEMO-UAN-1<",
        ">PF number<",
        ">DEMO-PF-1<",
      ]),
    );
  });

  it("shows an em dash for every missing value, never undefined or null", () => {
    const sparse = {
      ...full,
      employee_code: "",
      designation: "",
      date_joined: null,
      bank: "",
      ifsc: "",
      bank_account: "",
      working_days: 0,
      payable_days: 0,
      gender: "",
      date_of_birth: null,
      work_location: "",
      pan_masked: "",
      uan: "",
      pf_number: "",
    } as Doc;
    const markup = renderToStaticMarkup(<Payslip doc={sparse} />);
    expect(markup).not.toMatch(/undefined|null|NaN/);
    // 14 missing fields: Emp ID, Designation, Gender, DOB, Date of joining,
    // Payable days, working days, Location, Bank name, A/c no, IFSC, PAN, UAN, PF.
    expect(markup.match(/<dd[^>]*>—<\/dd>/g)).toHaveLength(14);
  });

  it("orders earnings and deductions as the client's payslip and hides zero lines", () => {
    const markup = renderToStaticMarkup(<Payslip doc={full} />);
    ascending(
      positions(markup, [
        "<caption",
        ">Basic<",
        ">Special allowance<",
        ">House Rent Allowance<",
        ">Mobile Allowance<",
        ">Allowance<",
        ">Performance Bonus<",
        ">Contest Prize<",
        ">Advance<",
        ">Total earnings<",
        ">Deductions<",
        ">Professional Tax<",
        ">Provident Fund<",
        ">Gratuity<",
        ">ESI (0.75%)<",
        ">TDS (10%)<",
        ">Advance Recovery<",
        ">Income Tax<",
        ">Total deductions<",
      ]),
    );
    expect(markup).not.toContain("Petrol Allowance");
    expect(markup).not.toContain(">GST<");
    expect(markup).toContain('scope="rowgroup"');
    expect(markup).toContain('scope="col"');
  });

  it("prints a stable receipt number and the issue time in India", () => {
    const html = renderToStaticMarkup(<Payslip doc={{ ...full, issued_at: "2026-12-01T20:00:00Z" }} />);
    expect(html).toContain(`PAY-${full.id}`);
    expect(html).toMatch(/2 Dec 2026.*1:30.*IST/i);
  });

  it("totals the tables and states the net salary in figures and words", () => {
    const markup = renderToStaticMarkup(<Payslip doc={full} />);
    ascending(
      positions(markup, [
        ">Total earnings<",
        "1,38,000.00",
        ">Total deductions<",
        "18,910.50",
        "Net salary (Gross income − deductions)",
        "₹1,19,089.50",
        "Rupees One Lakh Nineteen Thousand and Eighty Nine and Fifty Paise Only",
      ]),
    );
  });

  it("makes the base salary open the attendance calculation, printed as plain text", () => {
    const markup = renderToStaticMarkup(<Payslip doc={full} />);
    const trigger = markup.match(/<button[^>]*>Basic<svg[^>]*[\s\S]*?<\/svg><\/button>/)?.[0] ?? "";
    expect(trigger).toContain("print:hidden");
    expect(trigger).toContain('aria-label="Basic, view attendance calculation"');
    expect(markup).toContain('<span class="hidden print:inline">Basic</span>');
    expect(markup).toContain(
      "This is a computer-generated payslip and does not require a signature.",
    );
    expect(PAY_DOCUMENT_PRINT_CSS).toContain("size:A4 portrait");
  });
});
