import { expect, test, type Page } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

// Fictional payslip only (client feedback round 4, slice 9): no real names,
// accounts, PAN, UAN or codes.
const slip = {
  id: "00000000-0000-4000-8000-000000000019",
  kind: "payslip",
  title: "Monthly payslip",
  recipient: "Demo Officer",
  department: "loans",
  category: "salary",
  month: "2026-11-01",
  amount_paise: 11_908_950,
  status: "paid",
  issued_at: "2026-12-02T09:00:00Z",
  reference: "demo-reference",
  destination: "DEMO ****1777",
  employee_code: "DEMO-EMP-19",
  designation: "Senior Loan Officer",
  date_joined: "2025-04-01",
  payment_mode: "Bank Transfer",
  bank: "DEMO BANK",
  ifsc: "DEMO0000001",
  bank_account: "XXXX1777",
  working_days: 25,
  payable_days: 25,
  loss_units: 5,
  lop_days: 1.25,
  paid_days: 23.75,
  tds_bps: 1_000,
  gross_paise: 13_800_000,
  deductions_paise: 1_891_050,
  gender: "Female",
  date_of_birth: "1994-07-15",
  work_location: "",
  pan_masked: "ABCDE****F",
  uan: "DEMO-UAN-19",
  pf_number: "DEMO-PF-19",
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
    { key: "allowance", label: "Allowance", paid: 300_000 },
    { key: "performance_bonus", label: "Performance Bonus", paid: 500_000 },
    { key: "contest_prize", label: "Contest Prize", paid: 500_000 },
    { key: "advance", label: "Advance", paid: 1_000_000 },
  ],
  deduction_lines: [
    { key: "provident_fund", label: "Provident Fund", paid: 180_000 },
    { key: "gratuity", label: "Gratuity", paid: 50_000 },
    { key: "professional_tax", label: "Professional Tax", paid: 20_000 },
    { key: "esi", label: "ESI (0.75%)", paid: 96_000 },
    { key: "tds", label: "TDS (10%)", paid: 1_280_000 },
    { key: "income_tax", label: "Income Tax", paid: 15_050 },
    { key: "advance_recovery", label: "Advance Recovery", paid: 250_000 },
  ],
};

const breakdown = {
  month: "2026-11-01",
  business_line: "loans",
  name: "Demo Officer",
  staff_code: "DEMO-EMP-19",
  working_days: 25,
  payable_days: 25,
  lop_units: 5,
  lop_days: 1.25,
  paid_days: 23.75,
  employment_start: "2026-11-01",
  employment_end: "2026-11-30",
  issue: "",
  components: [{ key: "Basic", label: "Basic", monthly_paise: 10_000_000, paid_paise: 9_500_000 }],
  days: [
    {
      day: "2026-11-02",
      code: "A",
      codes: ["A"],
      status: "absent",
      lop_units: 4,
      sunday: false,
      employed: true,
    },
  ],
};

async function openPayslip(page: Page, baseURL: string) {
  await mockMobileApi(page, "employee");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
  await page.route("**/api/v1/finance/me/**", (route) =>
    route.fulfill({
      json: new URL(route.request().url()).pathname.endsWith("/documents") ? [slip] : [],
    }),
  );
  await page.route("**/api/v1/finance/attendance-breakdown**", (route) => {
    const params = new URL(route.request().url()).searchParams;
    return route.fulfill(params.get("payslip_id") === slip.id
      ? { json: { ...breakdown, payslip_id: slip.id } } : { status: 404 });
  });
  await page.goto("/dashboard/my-pay", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "View payslip" }).click();
  return page.getByRole("article", { name: "Payslip for November 2026" });
}

test("staff read their payslip in the client layout and open the attendance calculation", async ({
  page,
  baseURL,
}) => {
  const payslip = await openPayslip(page, baseURL!);
  await expect(payslip.getByRole("img", { name: "Dhanadhara" })).toBeVisible();
  await expect(
    payslip.getByText("Dhanadhara Sole Proprietorship, APHB Colony, Vikarabad, 501101"),
  ).toBeVisible();
  await expect(
    payslip.getByRole("heading", { name: "Payslip for the month of November 2026" }),
  ).toBeVisible();

  const terms = payslip.getByRole("term");
  await expect(terms).toHaveText([
    "Emp ID",
    "Emp name",
    "Department",
    "Designation",
    "Gender",
    "DOB",
    "Date of joining",
    "Payable days",
    "LOP",
    "No. of working days in the month",
    "Location",
    "Bank name",
    "Bank A/c no",
    "IFSC code",
    "PAN number",
    "UAN number",
    "PF number",
  ]);
  await expect(payslip.getByRole("definition")).toHaveText([
    "DEMO-EMP-19",
    "Demo Officer",
    "Loans",
    "Senior Loan Officer",
    "Female",
    "15 Jul 1994",
    "01 Apr 2025",
    "25",
    "1.25",
    "25",
    "—",
    "DEMO BANK",
    "XXXX1777",
    "DEMO0000001",
    "ABCDE****F",
    "DEMO-UAN-19",
    "DEMO-PF-19",
  ]);

  const earnings = payslip.getByRole("table", { name: "Earnings" });
  const deductions = payslip.getByRole("table", { name: "Deductions" });
  await expect(earnings.getByRole("rowheader")).toHaveText([
    /^Basic/,
    "Special allowance",
    "House Rent Allowance",
    "Mobile Allowance",
    "Allowance",
    "Performance Bonus",
    "Contest Prize",
    "Advance",
    "Total earnings",
  ]);
  await expect(deductions.getByRole("rowheader")).toHaveText([
    "Professional Tax",
    "Provident Fund",
    "Gratuity",
    "ESI (0.75%)",
    "TDS (10%)",
    "Advance Recovery",
    "Income Tax",
    "Total deductions",
  ]);
  // Earnings sit beside deductions on a wide screen, their totals on one line.
  const earningsBox = await earnings.boundingBox();
  const deductionsBox = await deductions.boundingBox();
  expect(deductionsBox!.x).toBeGreaterThan(earningsBox!.x + earningsBox!.width / 2);
  const earningTotal = await earnings.getByRole("row", { name: /Total earnings/ }).boundingBox();
  const deductionTotal = await deductions
    .getByRole("row", { name: /Total deductions/ })
    .boundingBox();
  expect(Math.abs(earningTotal!.y - deductionTotal!.y)).toBeLessThan(2);
  await expect(earnings.getByRole("row", { name: /Total earnings/ })).toContainText("1,38,000.00");
  await expect(deductions.getByRole("row", { name: /Total deductions/ })).toContainText(
    "18,910.50",
  );
  await expect(payslip.getByText("Net salary (Gross income − deductions)")).toBeVisible();
  await expect(payslip.getByText("₹1,19,089.50")).toBeVisible();
  await expect(
    payslip.getByText("Rupees One Lakh Nineteen Thousand and Eighty Nine and Fifty Paise Only"),
  ).toBeVisible();
  await expect(payslip.locator("footer")).toContainText("Dhanadhara");
  await expect(payslip.locator("footer")).toContainText(
    "This is a computer-generated payslip and does not require a signature.",
  );

  const basic = payslip.getByRole("button", { name: "Basic, view attendance calculation" });
  await basic.click();
  const dialog = page.getByRole("dialog", { name: /Attendance calculation · November 2026/ });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText(/25 payable days × 4 − 5/)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(basic).toBeFocused();
});

test("the printed payslip shows only the document with the base salary as text", async ({
  page,
  baseURL,
}) => {
  const payslip = await openPayslip(page, baseURL!);
  const rail = page.locator("aside").first();
  const topBar = page.locator("header").filter({ has: page.locator('[aria-label="Open menu"]') });
  const basic = payslip.getByRole("button", { name: "Basic, view attendance calculation" });
  const printedBasic = payslip.locator("span.print\\:inline", { hasText: "Basic" });
  await expect(rail).toBeVisible();
  await expect(basic).toBeVisible();
  await expect(printedBasic).toBeHidden();

  await page.emulateMedia({ media: "print" });
  await expect(payslip).toBeVisible();
  // The global print rule hides app headers and footers, never the payslip's own.
  await expect(
    payslip.getByRole("heading", { name: "Payslip for the month of November 2026" }),
  ).toBeVisible();
  await expect(payslip.getByRole("img", { name: "Dhanadhara" })).toBeVisible();
  await expect(payslip.getByText(/computer-generated payslip/)).toBeVisible();
  await expect(basic).toBeHidden();
  await expect(printedBasic).toBeVisible();
  await expect(rail).toBeHidden();
  await expect(topBar).toBeHidden();
  await expect(page.getByRole("button", { name: "Print or save PDF" })).toBeHidden();
  // Earnings and deductions stay side by side in print.
  const earnings = await payslip.getByRole("table", { name: "Earnings" }).boundingBox();
  const deductions = await payslip.getByRole("table", { name: "Deductions" }).boundingBox();
  expect(Math.abs(earnings!.y - deductions!.y)).toBeLessThan(2);
  expect(await payslip.evaluate((node) => getComputedStyle(node).color)).toBe("rgb(0, 0, 0)");
});

test("the payslip fits a 390 px phone without horizontal scrolling", async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const payslip = await openPayslip(page, baseURL!);
  await expect(payslip.getByRole("table", { name: "Deductions" })).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  // Tables stack on a phone.
  const earnings = await payslip.getByRole("table", { name: "Earnings" }).boundingBox();
  const deductions = await payslip.getByRole("table", { name: "Deductions" }).boundingBox();
  expect(deductions!.y).toBeGreaterThan(earnings!.y + earnings!.height - 1);
});

test("staff update their own destination in Payroll and see its verification status", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "employee");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  let saved = false;
  await page.route("**/api/v1/finance/me/documents", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/finance/me/destination?**", (route) => {
    if (route.request().method() === "PUT") {
      expect(route.request().postDataJSON()).toEqual({
        method: "vpa",
        destination: { vpa: "employee@demo" },
      });
      saved = true;
      return route.fulfill({ status: 204 });
    }
    return route.fulfill({ json: saved ? [{ hint: "e***@demo", verified: false }] : [] });
  });
  await page.goto("/dashboard/my-pay");
  await expect(page.getByRole("heading", { name: "Payroll", exact: true })).toBeVisible();
  const form = page.getByRole("region", { name: "Payment destination" });
  await form.getByLabel("Payment method").selectOption("vpa");
  await form.getByLabel("UPI ID").fill("employee@demo");
  await form.getByRole("button", { name: "Submit for verification" }).click();
  await expect(form.getByText(/e\*\*\*@demo.*Awaiting Finance verification/)).toBeVisible();
  await expect(form.getByLabel("UPI ID")).toHaveValue("");
});

for (const width of [390, 1440]) {
  test(`My Info opens and collapses from the keyboard at ${width}px`, async ({ page, baseURL }) => {
    await mockMobileApi(page, "employee");
    await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/dashboard/my-pay");
    if (width < 1024) await page.getByRole("button", { name: "Open menu" }).click();
    else {
      const expand = page.getByRole("button", { name: "Expand sidebar" });
      if (await expand.isVisible()) await expand.click();
    }
    const section = page.getByRole("button", { name: "My Info", exact: true });
    await expect(section).toHaveAttribute("aria-expanded", "true");
    const profile = page.getByRole("link", { name: "My Profile", exact: true });
    await expect(profile).toBeVisible();
    await section.focus();
    await page.keyboard.press("Enter");
    await expect(profile).toBeHidden();
    await page.keyboard.press("Space");
    await expect(profile).toBeVisible();
  });
}
