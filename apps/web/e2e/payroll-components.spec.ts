import { expect, test } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

// Fictional payroll fixtures only (client feedback round 4): no real names,
// accounts, PAN or codes.
const person = {
  id: "staff-demo",
  name: "Demo Telecaller",
  role: "telecaller",
  staff_code: "DEMO-01",
  designation: null,
};

const salaryRun = {
  id: "run-salary",
  month: "2026-11-01",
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
  updated_at: "2026-12-01T09:00:00Z",
};

const candidate = {
  key: "salary:demo",
  recipient_id: "demo-user",
  name: "Demo Telecaller",
  role: "telecaller",
  amount_paise: 2_900_000,
  fixed: { Basic: 2_000_000, house_rent_allowance: 400_000 },
  actual: { Basic: 2_000_000, house_rent_allowance: 400_000 },
  earned_awards: {},
  incentives: {},
  advances: { "advance-new": 1_000_000 },
  recoveries: { "advance-old": 250_000 },
  deductions: { provident_fund: 180_000, advance_recovery: 250_000 },
  standard_deductions: { provident_fund: 180_000 },
  standard_tds_bps: 0,
  standard_esi_bps: 0,
  standard_gst_bps: 0,
  tds_bps: 0,
  esi_bps: 0,
  gst_bps: 0,
  gross_paise: 3_400_000,
  loss_units: 5,
  working_days: 25,
  payable_days: 25,
  destination: "demo****@upi",
  destination_version: "dest-demo",
  issue: "",
};

const breakdown = {
  month: "2026-11-01",
  business_line: "loans",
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
    { key: "Basic", label: "Basic", monthly_paise: 2_105_263, paid_paise: 2_000_000 },
  ],
  days: [
    { day: "2026-11-02", code: "A", codes: ["A"], status: "absent", lop_units: 4, sunday: false, employed: true },
    { day: "2026-11-03", code: "P", codes: ["P", "LT"], status: "present", lop_units: 1, sunday: false, employed: true },
  ],
};

test("an Account Manager records an advance that payroll pays, recovers and explains", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const advances: Record<string, unknown>[] = [];
  let recorded: Record<string, unknown> | undefined;
  await page.route("**/api/v1/finance/managers**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/finance/beneficiaries**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/finance/employees**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/statutory"))
      return route.fulfill({
        json: {
          staff_id: person.id,
          name: person.name,
          staff_code: person.staff_code,
          pan_masked: "ABCDE****F",
          uan: null,
          pf_number: null,
          date_of_birth: null,
          gender: null,
          gender_label: "",
          work_location: null,
          updated_at: null,
          pan_encryption_available: true,
        },
      });
    return route.fulfill({ json: [person] });
  });
  await page.route("**/api/v1/finance/advances**", async (route) => {
    if (route.request().method() === "POST") {
      recorded = route.request().postDataJSON();
      const row = {
        id: "advance-new",
        staff_id: person.id,
        name: person.name,
        staff_code: person.staff_code,
        business_line: "loans",
        amount_paise: recorded!.amount_paise,
        paid_month: recorded!.paid_month,
        recovery_start_month: recorded!.recovery_start_month,
        installment_paise: recorded!.installment_paise,
        installments: 4,
        outstanding_paise: recorded!.amount_paise,
        recovered_paise: 0,
        status: "scheduled",
        note: recorded!.note,
        created_by_name: "Demo Account Manager",
        created_at: "2026-12-01T09:00:00Z",
        recoveries: [],
      };
      advances.unshift(row);
      return route.fulfill({ status: 201, json: row });
    }
    return route.fulfill({ json: advances });
  });
  await page.route("**/api/v1/finance/attendance-breakdown**", (route) =>
    route.fulfill({ json: breakdown }),
  );
  await page.route("**/api/v1/finance/runs**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/eligible")) return route.fulfill({ json: [candidate] });
    if (path.endsWith("/run-salary"))
      return route.fulfill({ json: { run: salaryRun, items: [], history: [] } });
    return route.fulfill({ json: [salaryRun] });
  });

  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Payment settings" }).click();
  const panel = page.locator("section").filter({
    has: page.getByRole("heading", { name: "Salary advances", exact: true }),
  });
  await panel.getByLabel("Employee").selectOption(person.id);
  await panel.getByLabel("Advance amount (₹)").fill("10000");
  await panel.getByLabel("Paid with payroll of").fill("2026-11");
  await panel.getByLabel("Recover from payroll of").fill("2026-12");
  await panel.getByLabel("Monthly recovery (₹)").fill("2500");
  await panel.getByLabel("Note").fill("Medical advance");
  await expect(panel.getByText("Recovered over 4 monthly payroll(s).")).toBeVisible();
  await panel.getByRole("button", { name: "Record advance" }).click();
  await expect(panel.getByText("Demo Telecaller · ₹10,000")).toBeVisible();
  await expect(panel.getByText(/Scheduled · outstanding ₹10,000/)).toBeVisible();
  expect(recorded).toEqual({
    staff_id: person.id,
    amount_paise: 1_000_000,
    paid_month: "2026-11-01",
    recovery_start_month: "2026-12-01",
    installment_paise: 250_000,
    note: "Medical advance",
  });

  await page.getByRole("button", { name: "Back to payments" }).click();
  await page.getByRole("button", { name: "View details" }).first().click();
  const row = page.getByRole("listitem").filter({ hasText: "Demo Telecaller" });
  await row.getByText("Salary calculation").click();
  await expect(row.getByText("Advance: ₹10,000")).toBeVisible();
  await expect(row.getByText("House Rent Allowance: ₹4,000")).toBeVisible();
  await expect(row.getByText("Advance Recovery: ₹2,500")).toBeVisible();
  // Gross ₹34,000 including the advance; PF ₹1,800 and the ₹2,500 recovery leave ₹29,700.
  await expect(row.getByText("Gross Salary: ₹34,000")).toBeVisible();
  await expect(row.getByText("Net Salary: ₹29,700")).toBeVisible();

  await row.getByRole("button", { name: "View attendance calculation" }).locator("svg").click();
  const dialog = page.getByRole("dialog", { name: /Attendance calculation · November 2026/ });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText("P, LT")).toBeVisible();
  await expect(dialog.getByText("1.25 days")).toBeVisible();
  await expect(dialog.getByText(/25 payable days × 4 − 5/)).toBeVisible();
});
