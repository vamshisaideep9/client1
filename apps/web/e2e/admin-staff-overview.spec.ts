import { expect, test, type Page } from "@playwright/test";

import { FIXTURE_ID, mockMobileApi } from "./helpers/mobile-fixtures";

// Synthetic fixtures only (round 6, S5): an Admin opens one staff member's
// read-only overview from Users & staff or the Teams page's All staff tab.
// The API masks every sensitive value; the page shows them exactly as sent.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(150_000);

const NOW = "2026-12-15T09:30:00Z";
const STAFF = "30000000-0000-4000-8000-000000000001";
const USER = "40000000-0000-4000-8000-000000000001";
const MEERA = "30000000-0000-4000-8000-000000000009";
const RUN = "60000000-0000-4000-8000-000000000006";
const ADMIN_STAFF = "30000000-0000-4000-8000-000000000007";

const TELECALLER = {
  profile: {
    staff_id: STAFF,
    user_id: USER,
    first_name: "Asha",
    last_name: "Rao",
    staff_code: "TC-0001",
    role: "telecaller",
    role_label: "Telecaller",
    designation: "Senior Telecaller",
    business_line: "loans",
    payroll_department: "loans",
    product_id: FIXTURE_ID,
    product_label: "Home Loan",
    profile_status: "active",
    account_status: "active",
    mobile: "+919800000001",
    email: "asha@example.test",
    contact_hidden: false,
    date_of_joining: "2026-04-01",
    employment_end: null,
    account_created_at: "2026-03-28T10:00:00Z",
    last_login_at: NOW,
  },
  teams: [{ business_line: "loans", name: "North callers", manager_staff_profile_uuid: MEERA, manager_name: "Meera Rao" }],
  hierarchy: {
    me: { name: "Asha Rao", role_label: "Telecaller", code: "TC-0001" },
    departments: [
      {
        department: "loans",
        team: "North callers",
        chain: [
          { relation: "Team Manager", name: "Meera Rao", role_label: "Sub Admin", code: "SA-0001" },
          { relation: "Main Admin", name: "Mobile Reviewer", role_label: "Main Admin", code: "MA-0001" },
        ],
        teams: [],
        agents: [],
      },
    ],
    sub_admins: [],
  },
  statutory: {
    staff_id: STAFF,
    name: "Asha Rao",
    staff_code: "TC-0001",
    pan_masked: "ABCDE****F",
    aadhaar_last_four: "0123",
    uan: "100200300400",
    pf_number: null,
    date_of_birth: "1995-06-01",
    gender: "female",
    gender_label: "Female",
    work_location: "Hyderabad",
    updated_at: NOW,
    pan_encryption_available: true,
  },
  salary: {
    effective_from: "2026-11-01",
    business_line: "loans",
    components: [
      { key: "Basic", label: "Basic", monthly_paise: 2_500_000 },
      { key: "house_rent_allowance", label: "House Rent Allowance", monthly_paise: 500_000 },
    ],
    monthly_gross_paise: 3_000_000,
    provident_fund_paise: 180_000,
    gratuity_paise: 0,
    professional_tax_paise: 20_000,
    esi_paise: 0,
    esi_bps: 0,
    tds_bps: 0,
    gst_bps: 0,
  },
  destination: { business_line: "loans", method: "bank_account", hint: "HDFC ****6789", verified: true },
  attendance: {
    month: "2026-12-01",
    business_line: "loans",
    working_days: 26,
    payable_days: 26,
    lop_days: 0.25,
    paid_days: 25.75,
    closed: false,
    issue: "",
    codes: [
      { code: "P", label: "Present", rule: "", dates: [], used: 12, unit: "occurrences", lop_units: 0 },
      { code: "LT", label: "Late login", rule: "", dates: [], used: 1, unit: "occurrences", lop_units: 1 },
    ],
  },
  leave: [{ leave_type: "casual", allocated_units: 24, used_units: 4, paid: true }],
  advances: [
    {
      id: "a1",
      staff_id: STAFF,
      name: "Asha Rao",
      staff_code: "TC-0001",
      business_line: "loans",
      amount_paise: 600_000,
      paid_month: "2026-12-01",
      recovery_start_month: "2027-01-01",
      installment_paise: 200_000,
      installments: 3,
      outstanding_paise: 600_000,
      recovered_paise: 0,
      status: "scheduled",
      note: "Festival",
      created_by_name: "Mobile Reviewer",
      created_at: NOW,
    },
  ],
  payslips: [
    {
      id: "p1",
      run_id: RUN,
      month: "2026-11-01",
      business_line: "loans",
      net_paise: 2_800_000,
      gross_paise: 3_000_000,
      deductions_paise: 200_000,
      status: "paid",
      issued_at: "2026-12-01T10:00:00Z",
    },
  ],
  work: { kind: "leads", total: 2, by_department: [{ business_line: "loans", count: 2 }] },
};

const ADMIN_TARGET = {
  profile: {
    ...TELECALLER.profile,
    staff_id: ADMIN_STAFF,
    first_name: "Kiran",
    staff_code: "AD-0002",
    role: "admin",
    role_label: "Admin",
    designation: null,
    business_line: null,
    payroll_department: null,
    product_id: null,
    product_label: null,
    date_of_joining: null,
  },
  teams: [],
  hierarchy: {
    me: { name: "Kiran Rao", role_label: "Admin", code: "AD-0002" },
    departments: [{ department: null, team: null, chain: [{ relation: "Main Admin", name: "Mobile Reviewer", role_label: "Main Admin", code: "MA-0001" }], teams: [], agents: [] }],
    sub_admins: [{ name: "Meera Rao", code: "SA-0001", assignments: ["team_manager"] }],
  },
  statutory: null,
  salary: null,
  destination: null,
  attendance: null,
  leave: [],
  advances: [],
  payslips: [],
  work: null,
};

async function signIn(
  page: Page,
  baseURL: string | undefined,
  adminGrants?: { action: string; scope: "platform" | "loans" | "real_estate" }[],
) {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "admin", "loans", adminGrants);
}

/** Answers the overview route; `respond` picks the status and body per id. */
async function mockOverview(page: Page, respond: (id: string) => { status: number; json: unknown }) {
  const reads: string[] = [];
  await page.route("**/api/v1/admin/staff/*/overview", (route) => {
    const id = new URL(route.request().url()).pathname.split("/").at(-2)!;
    reads.push(id);
    return route.fulfill(respond(id));
  });
  return reads;
}

test("the overview shows every section with masked values", async ({ page, baseURL }, info) => {
  await signIn(page, baseURL);
  const reads = await mockOverview(page, () => ({ status: 200, json: TELECALLER }));
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/dashboard/staff/${STAFF}`, { waitUntil: "domcontentloaded" });

  await expect(page.getByRole("heading", { level: 1, name: "Asha Rao" })).toBeVisible({ timeout: 25_000 });
  expect(reads).toContain(STAFF);
  await expect(page.getByText("Telecaller · TC-0001 · Loans · Home Loan")).toBeVisible();
  for (const title of ["Profile", "Team & hierarchy", "Statutory", "Salary & bank", "Attendance this month", "Leave", "Advances", "Payslips", "Work"]) {
    await expect(page.getByRole("heading", { level: 2, name: title, exact: true })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "On this page" }).getByRole("link", { name: title, exact: true })).toBeVisible();
  }
  const statutory = page.getByRole("region", { name: "Statutory" });
  await expect(statutory).toContainText("ABCDE****F");
  await expect(statutory).toContainText("XXXX XXXX 0123");
  await expect(page.getByRole("region", { name: "Salary & bank" })).toContainText("Bank account · HDFC ****6789");
  await expect(page.getByRole("region", { name: "Salary & bank" })).toContainText("Verified");
  await expect(page.getByRole("region", { name: "Team & hierarchy" })).toContainText("North callers (Loans) · Meera Rao");
  await expect(page.getByRole("region", { name: "Team & hierarchy" })).toContainText("Team Manager: Meera Rao (SA-0001)");
  await expect(page.getByRole("region", { name: "Attendance this month" })).toContainText("LT · Late login · 1 time · 0.25 days loss of pay");
  await expect(page.getByRole("region", { name: "Leave" })).toContainText("Casual leave · 10 of 12 days left");
  await expect(page.getByRole("region", { name: "Advances" })).toContainText("Scheduled");
  await expect(page.getByRole("region", { name: "Work" })).toContainText("2 open leads");
  await expect(page.getByRole("link", { name: "Open run for November 2026" })).toHaveAttribute(
    "href",
    `/dashboard/payment-runs?line=loans&run=${RUN}`,
  );
  // No editing from the overview.
  await expect(page.getByRole("main").getByRole("button", { name: /save|edit|delete/i })).toHaveCount(0);
  await expect(page.getByRole("main").getByRole("link", { name: "Users & staff" })).toHaveAttribute("href", "/dashboard/users");

  // The section links move focus to their section.
  await page.getByRole("navigation", { name: "On this page" }).getByRole("link", { name: "Payslips" }).click();
  await expect(page.getByRole("region", { name: "Payslips" })).toBeFocused();
  await page.screenshot({ path: info.outputPath("staff-overview-1440.png"), fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("heading", { level: 1, name: "Asha Rao" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
  await page.screenshot({ path: info.outputPath("staff-overview-390.png"), fullPage: true });
});

test("an Admin's overview explains the sections they do not have", async ({ page, baseURL }) => {
  await signIn(page, baseURL);
  await mockOverview(page, () => ({ status: 200, json: ADMIN_TARGET }));
  await page.goto(`/dashboard/staff/${ADMIN_STAFF}`, { waitUntil: "domcontentloaded" });

  await expect(page.getByRole("heading", { level: 1, name: "Kiran Rao" })).toBeVisible({ timeout: 25_000 });
  for (const title of ["Statutory", "Attendance this month", "Leave", "Advances", "Payslips"]) {
    await expect(page.getByRole("region", { name: title })).toContainText("Admins are not paid through staff payroll.");
  }
  await expect(page.getByRole("region", { name: "Team & hierarchy" })).toContainText("Not in a team.");
  await expect(page.getByRole("region", { name: "Team & hierarchy" })).toContainText("Meera Rao (SA-0001)");
  await expect(page.getByRole("region", { name: "Work" })).toContainText("Only Telecallers and Officers carry leads or field tasks.");
});

test("a delegated Admin with the grant sees the overview without contact details", async ({ page, baseURL }) => {
  await signIn(page, baseURL, [{ action: "admin.staff_overview", scope: "loans" }]);
  await mockOverview(page, () => ({
    status: 200,
    json: { ...TELECALLER, profile: { ...TELECALLER.profile, mobile: null, email: null, contact_hidden: true } },
  }));
  await page.goto(`/dashboard/staff/${STAFF}`, { waitUntil: "domcontentloaded" });
  const profile = page.getByRole("region", { name: "Profile" });
  await expect(profile).toContainText("Not shown for your access", { timeout: 25_000 });
  await expect(profile).not.toContainText("asha@example.test");
});

test("a delegated Admin without payroll access sees why the payroll sections are empty", async ({ page, baseURL }) => {
  // Round 6 S6: the API withholds the payroll sections from a delegated Admin
  // without the payroll pages' grants and names them; nothing else changes.
  await signIn(page, baseURL, [{ action: "admin.staff_overview", scope: "loans" }]);
  let body: unknown = {
    ...TELECALLER,
    profile: { ...TELECALLER.profile, mobile: null, email: null, contact_hidden: true },
    statutory: null,
    salary: null,
    destination: null,
    advances: [],
    payslips: [],
    payroll_hidden: true,
    payroll_hidden_sections: ["statutory", "salary", "destination", "advances", "payslips"],
  };
  await mockOverview(page, () => ({ status: 200, json: body }));
  await page.goto(`/dashboard/staff/${STAFF}`, { waitUntil: "domcontentloaded" });

  await expect(page.getByRole("heading", { level: 1, name: "Asha Rao" })).toBeVisible({ timeout: 25_000 });
  for (const title of ["Statutory", "Advances", "Payslips"]) {
    await expect(page.getByRole("region", { name: title })).toContainText("You don't have payroll access.");
  }
  const salary = page.getByRole("region", { name: "Salary & bank" });
  await expect(salary.getByText("You don't have payroll access.")).toHaveCount(2);
  await expect(page.getByRole("main")).not.toContainText("ABCDE****F");
  await expect(page.getByRole("main")).not.toContainText("HDFC ****6789");
  // Not an error: the other sections still show.
  await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Attendance this month" })).toContainText("LT · Late login");
  await expect(page.getByRole("region", { name: "Work" })).toContainText("2 open leads");

  // A dual-line person with payroll access in one department only: the
  // entries shown carry a note that others are hidden.
  body = { ...TELECALLER, payroll_hidden: true, payroll_hidden_sections: ["advances", "payslips"] };
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { level: 1, name: "Asha Rao" })).toBeVisible({ timeout: 25_000 });
  for (const title of ["Advances", "Payslips"]) {
    const region = page.getByRole("region", { name: title });
    await expect(region.getByRole("note")).toHaveText(
      "You don't have payroll access for every department, so some entries are hidden.",
    );
  }
  await expect(page.getByRole("region", { name: "Advances" })).toContainText("Scheduled");
  await expect(page.getByRole("link", { name: "Open run for November 2026" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Statutory" })).toContainText("ABCDE****F");
});

test("refused, unknown and failed reads are explained", async ({ page, baseURL }) => {
  await signIn(page, baseURL);
  let failing = true;
  await mockOverview(page, (id) => {
    if (id === "refused") return { status: 403, json: { detail: "Not allowed" } };
    if (id === "missing") return { status: 404, json: { detail: "Staff member not found." } };
    if (failing) return { status: 500, json: { detail: "Server error" } };
    return { status: 200, json: TELECALLER };
  });

  await page.goto("/dashboard/staff/refused", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { level: 1, name: "Staff details are not part of your access" })).toBeVisible({ timeout: 25_000 });

  await page.goto("/dashboard/staff/missing", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { level: 1, name: "Staff member not found" })).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText("outside the departments you can see")).toBeVisible();

  await page.goto(`/dashboard/staff/${STAFF}`, { waitUntil: "domcontentloaded" });
  const retry = page.getByRole("button", { name: /try again/i });
  await expect(retry).toBeVisible({ timeout: 25_000 });
  failing = false;
  await retry.click();
  await expect(page.getByRole("heading", { level: 1, name: "Asha Rao" })).toBeVisible();
});

test("an Additional Admin without the grant is not sent to the overview", async ({ page, baseURL }) => {
  await signIn(page, baseURL, [{ action: "admin.list_users", scope: "platform" }]);
  await mockOverview(page, () => ({ status: 200, json: TELECALLER }));
  await page.goto(`/dashboard/staff/${STAFF}`, { waitUntil: "domcontentloaded" });
  await expect(page).not.toHaveURL(/\/dashboard\/staff\//, { timeout: 25_000 });
  await expect(page.getByRole("heading", { level: 1, name: "Asha Rao" })).toHaveCount(0);
});

function staffUser() {
  return {
    id: USER,
    first_name: "Asha",
    last_name: "Rao",
    mobile: "+919800000001",
    email: "asha@example.test",
    status: "active",
    roles: ["telecaller"],
    client_profiles: [],
    created_at: NOW,
    last_login_at: null,
    role_profiles: [
      {
        profile_uuid: STAFF,
        role: "telecaller",
        code: "TC-0001",
        business_line: "loans",
        loan_specialty_id: FIXTURE_ID,
        loan_specialty_label: "Home Loan",
        teams: [{ business_line: "loans", name: "North callers", manager_staff_profile_uuid: MEERA, manager_name: "Meera Rao" }],
      },
    ],
  };
}

test("View details opens the overview from Users & staff and from All staff", async ({ page, baseURL }) => {
  await signIn(page, baseURL);
  await mockOverview(page, () => ({ status: 200, json: TELECALLER }));
  await page.route("**/api/v1/admin/users?**", (route) =>
    route.fulfill({ json: { users: [staffUser()], total: 1, staff_excluded: false } }),
  );
  await page.route("**/api/v1/admin/teams**", (route) => route.fulfill({ json: { teams: [], can_edit: true } }));
  await page.setViewportSize({ width: 1440, height: 1000 });

  // Users & staff: the account dialog links to the overview.
  await page.goto("/dashboard/users", { waitUntil: "domcontentloaded" });
  await page.getByText("Asha Rao", { exact: true }).first().click({ timeout: 25_000 });
  const dialog = page.getByRole("dialog", { name: "Asha Rao" });
  const fromUsers = dialog.getByRole("link", { name: "View details" });
  await expect(fromUsers).toHaveAttribute("href", `/dashboard/staff/${STAFF}?back=%2Fdashboard%2Fusers`);
  await fromUsers.click();
  await expect(page).toHaveURL(new RegExp(`/dashboard/staff/${STAFF}`));
  await expect(page.getByRole("heading", { level: 1, name: "Asha Rao" })).toBeVisible({ timeout: 25_000 });
  await expect(page.getByRole("main").getByRole("link", { name: "Users & staff" })).toHaveAttribute("href", "/dashboard/users");

  // Teams > All staff: each row links to its overview, and Back returns to the tab.
  await page.goto("/dashboard/teams?view=staff", { waitUntil: "domcontentloaded" });
  const row = page.getByRole("table").getByRole("row").filter({ hasText: "Asha Rao" });
  const fromTeams = row.getByRole("link", { name: "View details for Asha Rao" });
  await expect(fromTeams).toBeVisible({ timeout: 25_000 });
  await fromTeams.click();
  await expect(page.getByRole("heading", { level: 1, name: "Asha Rao" })).toBeVisible({ timeout: 25_000 });
  const back = page.getByRole("main").getByRole("link", { name: "Teams", exact: true });
  await expect(back).toHaveAttribute("href", "/dashboard/teams?view=staff");
});
