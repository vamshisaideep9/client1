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
      return route.fulfill({ json: { run: salaryRun, items: [], history: [] } });
    return route.fulfill({ json: [salaryRun] });
  });
  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });
  // Upstream #425 lists every run on the payments home; the draft opens from there.
  await page.getByRole("button", { name: "View details" }).first().click();

  // Round 6: each employee is a row group of the salary table.
  const officerRow = page.getByRole("rowgroup").filter({ hasText: "Demo Officer" });
  const telecallerRow = page.getByRole("rowgroup").filter({ hasText: "Demo Telecaller" });
  await expect(officerRow.getByText("₹21,400", { exact: true })).toBeVisible();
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

// Round 6: every employee on a salary run with staff ID, department, product
// and role beside gross and net salary. Fictional people and codes only.
const approvedRun = {
  ...salaryRun,
  id: "run-approved",
  owner_name: "Demo Account Manager",
  mine: false,
  state: "approved",
  version: 5,
  count: 4,
  recipient_count: 4,
  total_paise: 8_390_000,
};
const identityItems = [
  candidate({
    key: "salary:officer",
    recipient_id: "officer",
    name: "Demo Officer",
    staff_code: "DEMO-EMP-07",
    role: "employee",
    designation: "Senior Loan Officer",
    department: "loans",
    product: "Home Loan",
    gross_paise: 2_600_000,
    deductions: { provident_fund: 200_000, tds: 260_000 },
    amount_paise: 2_140_000,
    transfer_status: "processed",
  }),
  candidate({
    key: "salary:caller",
    recipient_id: "caller",
    name: "Demo Caller",
    staff_code: "DEMO-TC-02",
    role: "telecaller",
    department: "loans",
    product: null,
    fixed: { Basic: 1_500_000 },
    actual: { Basic: 1_500_000 },
    gross_paise: 1_500_000,
    amount_paise: 1_500_000,
    transfer_status: "processing",
  }),
  candidate({
    key: "salary:dual",
    recipient_id: "dual",
    name: "Demo Bridge",
    staff_code: "DEMO-EMP-10",
    role: "employee",
    department: "both",
    product: "Car Loan",
    fixed: { Basic: 2_250_000 },
    actual: { Basic: 2_250_000 },
    gross_paise: 2_250_000,
    amount_paise: 2_250_000,
    transfer_status: "failed",
  }),
  candidate({
    key: "salary:sub",
    recipient_id: "sub",
    name: "Demo Supervisor",
    staff_code: "DEMO-SA-01",
    role: "sub_admin",
    department: null,
    product: null,
    fixed: { Basic: 2_500_000 },
    actual: { Basic: 2_500_000 },
    gross_paise: 2_500_000,
    amount_paise: 2_500_000,
    transfer_status: "processed",
  }),
];

async function openApprovedRun(page: import("@playwright/test").Page, baseURL: string) {
  await mockMobileApi(page, "admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
  await page.route("**/api/v1/finance/runs**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/run-approved"))
      return route.fulfill({ json: { run: approvedRun, items: identityItems, history: [] } });
    // The payments home lists salary runs from the payroll read only.
    const payroll = new URL(route.request().url()).searchParams.get("payroll") === "true";
    return route.fulfill({ json: payroll ? [approvedRun] : [] });
  });
  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "View details" }).first().click();
  return page.getByRole("table", { name: /Employees on the Loans payroll for 2026-10/ });
}

test("a salary run lists every employee's ID, department, product, role and salary with filters", async ({
  page,
  baseURL,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const table = await openApprovedRun(page, baseURL!);
  await expect(table.getByRole("columnheader")).toHaveText([
    "Name",
    "Employee ID",
    "Department",
    "Product",
    "Role",
    "Gross",
    "Net Salary",
    "Status",
  ]);
  // Alphabetical by name, whatever order the run returned.
  await expect(table.getByRole("rowheader")).toHaveText([
    "Demo Bridge",
    "Demo Caller",
    "Demo Officer",
    "Demo Supervisor",
  ]);
  const officer = table.getByRole("rowgroup").filter({ hasText: "Demo Officer" });
  await expect(officer.getByRole("row").first().getByRole("cell")).toHaveText([
    "DEMO-EMP-07",
    "Loans",
    "Home Loan",
    "Officer Senior Loan Officer",
    "₹26,000",
    "₹21,400",
    "Processed",
  ], { useInnerText: true });
  const caller = table.getByRole("rowgroup").filter({ hasText: "Demo Caller" });
  await expect(caller.getByRole("cell").nth(2)).toHaveText("No product", { useInnerText: true });
  const bridge = table.getByRole("rowgroup").filter({ hasText: "Demo Bridge" });
  await expect(bridge.getByRole("cell").nth(1)).toHaveText("Loans and Real Estate", { useInnerText: true });
  await expect(bridge.getByRole("cell").nth(6)).toHaveText("Failed", { useInnerText: true });
  const supervisor = table.getByRole("rowgroup").filter({ hasText: "Demo Supervisor" });
  await expect(supervisor.getByRole("cell").nth(1)).toHaveText("All departments", { useInnerText: true });
  await expect(supervisor.getByRole("cell").nth(2)).toHaveText("Not applicable", { useInnerText: true });
  await expect(supervisor.getByRole("cell").nth(3)).toHaveText("Sub Admin", { useInnerText: true });
  // The run total names the whole run; the line above the table totals the rows shown.
  await expect(page.getByText("Net Salary total for the whole run ₹83,900")).toBeVisible();
  const summary = page.getByRole("status").filter({ hasText: "employees" });
  await expect(summary).toHaveText("4 employees · Gross ₹88,500 · Net Salary ₹83,900");

  const filters = page.getByRole("group", { name: "Find employees" });
  await filters.getByLabel("Product").selectOption({ label: "Car Loan" });
  await expect(table.getByRole("rowheader")).toHaveText(["Demo Bridge"]);
  await expect(summary).toHaveText(
    "Showing 1 of 4 employees · Gross ₹22,500 · Net Salary ₹22,500 for the employees shown",
  );
  await filters.getByLabel("Product").selectOption({ label: "Any product" });
  await filters.getByLabel("Department").selectOption({ label: "Loans" });
  await filters.getByLabel("Role").selectOption({ label: "Officer" });
  // The dual-line Officer is in Loans too.
  await expect(table.getByRole("rowheader")).toHaveText(["Demo Bridge", "Demo Officer"]);
  await filters.getByRole("button", { name: "Clear filters" }).click();
  await expect(table.getByRole("rowheader")).toHaveCount(4);
  await filters.getByLabel("Search name or employee ID").fill("demo-tc");
  await expect(table.getByRole("rowheader")).toHaveText(["Demo Caller"]);
  await filters.getByLabel("Department").selectOption({ label: "All departments (platform staff)" });
  await expect(table).toHaveCount(0);
  await expect(page.getByText("No employees match these filters.")).toBeVisible();
  await page.getByRole("button", { name: "Show all employees" }).click();
  await expect(table.getByRole("rowheader")).toHaveCount(4);
  await expect(filters.getByLabel("Search name or employee ID")).toHaveValue("");
  // The calculation stays one step away under each employee.
  await officer.getByText("Salary calculation").click();
  await expect(officer.getByText("Gross Salary: ₹26,000")).toBeVisible();
});

test("on a phone each salary run employee is a labelled card", async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const table = await openApprovedRun(page, baseURL!);
  await expect(table.getByRole("columnheader").first()).toBeHidden();
  const card = table.getByRole("rowgroup").filter({ hasText: "Demo Officer" });
  await expect(card.getByText("Employee ID", { exact: true })).toBeVisible();
  await expect(card).toContainText("Employee IDDEMO-EMP-07");
  await expect(card).toContainText("DepartmentLoans");
  await expect(card).toContainText("ProductHome Loan");
  await expect(card).toContainText("Net Salary₹21,400");
  await page.getByLabel("Search name or employee ID").fill("DEMO-SA");
  await expect(table.getByRole("rowheader")).toHaveText(["Demo Supervisor"]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
});

test("choosing salary payments shows loading, a retry and the selected totals", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  // The eligible list fails until "Try again" reloads the run (the second read).
  let runReads = 0;
  await page.route("**/api/v1/finance/managers**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/finance/runs**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/eligible")) {
      await new Promise((resolve) => setTimeout(resolve, 400));
      if (runReads < 2)
        return route.fulfill({ status: 500, json: { detail: "Payroll is unavailable." } });
      return route.fulfill({
        json: identityItems.map((item) => ({ ...item, transfer_status: null })),
      });
    }
    if (path.endsWith("/run-salary")) {
      runReads += 1;
      return route.fulfill({ json: { run: salaryRun, items: [], history: [] } });
    }
    const payroll = new URL(route.request().url()).searchParams.get("payroll") === "true";
    return route.fulfill({ json: payroll ? [salaryRun] : [] });
  });
  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "View details" }).first().click();
  await expect(page.getByText("Loading eligible payments…")).toBeVisible();
  await expect(page.getByText(/Couldn’t load the eligible payments/)).toBeVisible();
  await page.getByRole("button", { name: "Try again" }).click();
  const table = page.getByRole("table", { name: /Employees on the Loans payroll/ });
  await expect(table.getByRole("rowheader")).toHaveCount(4);
  const summary = page.getByRole("status").filter({ hasText: "employees" });
  await expect(summary).toHaveText(
    "4 employees · 0 selected · Gross ₹0 · Net Salary ₹0 for the selected employees",
  );
  const caller = table.getByRole("rowgroup").filter({ hasText: "Demo Caller" });
  await caller.getByRole("checkbox", { name: "Include Demo Caller" }).check();
  await expect(caller.getByRole("cell").nth(6)).toHaveText("Selected", { useInnerText: true });
  await page.getByRole("group", { name: "Find employees" }).getByLabel("Role").selectOption({ label: "Telecaller" });
  await expect(summary).toHaveText(
    "Showing 1 of 4 employees · 1 selected · Gross ₹15,000 · Net Salary ₹15,000 for the selected employees shown",
  );
});
