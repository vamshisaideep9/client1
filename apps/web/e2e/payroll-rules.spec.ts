import { expect, test } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

// Fictional payroll fixtures only (CS-031): no real names, accounts or codes.
const salaryRun = {
  id: "run-salary",
  month: "2026-10-01",
  category: "salary",
  business_line: "loans",
  supplemental: false,
  owner_name: "Demo Account Manager",
  owner_id: "manager-one",
  mine: true,
  state: "draft",
  version: 2,
  count: 0,
  total_paise: 0,
  updated_at: "2026-11-01T09:00:00Z",
};

function candidate(overrides: Record<string, unknown>) {
  return {
    key: "salary:demo",
    recipient_id: "demo",
    name: "Demo Person",
    amount_paise: 0,
    fixed: { Basic: 2_600_000 },
    actual: { Basic: 2_600_000 },
    earned_awards: {},
    incentives: {},
    deductions: {},
    standard_deductions: {},
    standard_tds_bps: 0,
    tds_bps: 0,
    gross_paise: 2_600_000,
    loss_units: 0,
    working_days: 27,
    payable_days: 27,
    destination: "demo****@upi",
    destination_version: "dest-demo",
    issue: "",
    ...overrides,
  };
}

test("payroll review shows Gross and Net Salary, petrol for every role and a negative-net block", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const officer = candidate({
    key: "salary:officer",
    recipient_id: "officer",
    name: "Demo Officer",
    role: "employee",
    standard_deductions: { provident_fund: 180_000, professional_tax: 20_000 },
    standard_tds_bps: 1_000,
    deductions: { provident_fund: 180_000, professional_tax: 20_000, tds: 260_000 },
    amount_paise: 2_140_000,
  });
  const telecaller = candidate({
    key: "salary:telecaller",
    recipient_id: "telecaller",
    name: "Demo Telecaller",
    role: "telecaller",
    fixed: { Basic: 1_000_000 },
    actual: { Basic: 1_000_000 },
    gross_paise: 1_000_000,
    amount_paise: 1_000_000,
  });
  await page.route("**/api/v1/finance/managers**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/finance/runs**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/eligible")) return route.fulfill({ json: [officer, telecaller] });
    if (path.endsWith("/run-salary"))
      return route.fulfill({ json: { run: salaryRun, demo: true, items: [], history: [] } });
    return route.fulfill({ json: [salaryRun] });
  });
  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });
  // Upstream #425 lists every run on the payments home; the draft opens from there.
  await page.getByRole("button", { name: "View details" }).first().click();

  const officerRow = page.getByRole("listitem").filter({ hasText: "Demo Officer" });
  const telecallerRow = page.getByRole("listitem").filter({ hasText: "Demo Telecaller" });
  await expect(officerRow.getByText("Net Salary ₹21,400")).toBeVisible();
  await officerRow.getByRole("checkbox").check();
  await officerRow.getByText("Salary calculation").click();
  await expect(officerRow.getByLabel("Petrol Allowance (₹)")).toBeVisible();
  await officerRow.getByLabel("Petrol Allowance (₹)").fill("500");
  // Gross ₹26,500; PF ₹1,800, PT ₹200 and 10% TDS ₹2,650 leave ₹21,850.
  await expect(officerRow.getByText("Gross Salary: ₹26,500")).toBeVisible();
  await expect(officerRow.getByText("Net Salary: ₹21,850")).toBeVisible();
  await expect(officerRow.getByText("TDS (10%): ₹2,650")).toBeVisible();

  await telecallerRow.getByRole("checkbox").check();
  await telecallerRow.getByText("Salary calculation").click();
  // Round 4: petrol allowance is a special allowance for every payroll role.
  await expect(telecallerRow.getByLabel("Petrol Allowance (₹)")).toBeVisible();
  await telecallerRow.getByLabel("Provident Fund (₹)").fill("20000");
  await expect(telecallerRow.getByRole("alert")).toContainText("below zero");
  await expect(page.getByRole("button", { name: "Save reviewed selection" })).toBeDisabled();
});

test("a payslip saved before round 4 still prints in the client layout", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "employee");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const slip = {
    id: "00000000-0000-4000-8000-000000000001",
    demo: true,
    kind: "payslip",
    title: "Monthly payslip",
    recipient: "Demo Officer",
    department: "loans",
    category: "salary",
    month: "2026-10-01",
    amount_paise: 12_089_600,
    status: "paid",
    issued_at: "2026-11-02T09:00:00Z",
    reference: "demo-reference",
    destination: "DEMO ****1777",
    employee_code: "DEMO-EMP-01",
    designation: "Senior Loan Officer",
    date_joined: "2025-04-01",
    payment_mode: "Bank Transfer",
    bank: "DEMO",
    ifsc: "DEMO0000001",
    bank_account: "XXXX1777",
    working_days: 27,
    payable_days: 27,
    loss_units: 2,
    tds_bps: 1_000,
    gross_paise: 13_520_000,
    deductions_paise: 1_430_400,
    earning_lines: [
      { key: "salary:Basic", label: "Basic", paid: 12_888_889, actual: 13_000_000 },
      { key: "contest_prize", label: "Contest Prize", paid: 300_000 },
      { key: "performance_bonus", label: "Performance Bonus", paid: 200_000 },
      { key: "petrol_allowance", label: "Petrol Allowance", paid: 131_111 },
    ],
    deduction_lines: [
      { key: "provident_fund", label: "Provident Fund", paid: 58_400 },
      { key: "tds", label: "TDS (10%)", paid: 1_352_000 },
      { key: "professional_tax", label: "Professional Tax", paid: 20_000 },
    ],
    ytd_earnings: 13_520_000,
    ytd_deductions: 1_430_400,
    ytd_from: "2026-04-01",
  };
  await page.route("**/api/v1/finance/me/**", (route) =>
    route.fulfill({
      json: new URL(route.request().url()).pathname.endsWith("/documents") ? [slip] : [],
    }),
  );
  await page.goto("/dashboard/my-pay", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "View payslip" }).click();
  const payslip = page.getByRole("article", { name: "Payslip for October 2026" });
  await expect(
    payslip.getByRole("heading", { name: "Payslip for the month of October 2026" }),
  ).toBeVisible();
  await expect(payslip.getByText("Senior Loan Officer")).toBeVisible();
  await expect(payslip.getByText("XXXX1777")).toBeVisible();
  // No statutory details were recorded for this older payslip: gender, DOB,
  // location, PAN, UAN and PF number read as em dashes.
  await expect(payslip.getByRole("definition").filter({ hasText: /^—$/ })).toHaveCount(6);
  // The petrol allowance (no group on this older line) sits under Special allowance.
  await expect(payslip.getByRole("table", { name: "Earnings" }).getByRole("rowheader")).toHaveText([
    /^Basic/,
    "Special allowance",
    "Petrol Allowance",
    "Performance Bonus",
    "Contest Prize",
    "Total earnings",
  ]);
  await expect(
    payslip.getByRole("table", { name: "Deductions" }).getByRole("rowheader"),
  ).toHaveText(["Professional Tax", "Provident Fund", "TDS (10%)", "Total deductions"]);
  await expect(payslip.getByText("₹1,20,896.00")).toBeVisible();
  await expect(
    payslip.getByText("Rupees One Lakh Twenty Thousand Eight Hundred and Ninety Six Only"),
  ).toBeVisible();
  await expect(payslip.getByText("0.5", { exact: true })).toBeVisible();
  await expect(payslip.getByText(/computer-generated payslip/)).toBeVisible();
});
