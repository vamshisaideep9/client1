import { expect, test, type Page } from "@playwright/test";

import { FIXTURE_ID, mockMobileApi } from "./helpers/mobile-fixtures";

// Synthetic fixtures only (round 6, S4): the Teams page shows department and
// product beside every person, the open work that stays with a member who
// leaves or joins a team, and an All staff view whose filters run in the API.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(150_000);

const NOW = "2026-12-15T09:30:00Z";
const TEAM_ID = "20000000-0000-4000-8000-000000000001";
const OFFICER_TEAM = "20000000-0000-4000-8000-000000000002";
const MEERA = "30000000-0000-4000-8000-000000000009";
const ARJUN = "30000000-0000-4000-8000-000000000008";
const ASHA = "30000000-0000-4000-8000-000000000001";
const BALA = "30000000-0000-4000-8000-000000000002";
const CHITRA = "30000000-0000-4000-8000-000000000003";
const DEV = "30000000-0000-4000-8000-000000000004";

function person(id: string, first: string, code: string, extra: Record<string, unknown> = {}) {
  return {
    staff_profile_uuid: id,
    first_name: first,
    last_name: "Rao",
    staff_code: code,
    status: "active",
    business_line: "loans",
    loan_specialty_id: null,
    loan_specialty_label: null,
    ...extra,
  };
}

const callers = {
  id: TEAM_ID,
  name: "North callers",
  business_line: "loans",
  member_role: "telecaller",
  manager: person(MEERA, "Meera", "SA-0001", { business_line: null }),
  members: [
    {
      ...person(ASHA, "Asha", "TC-0001", { loan_specialty_id: FIXTURE_ID, loan_specialty_label: "Home Loan", open_leads: 2 }),
      added_at: NOW,
    },
    { ...person(BALA, "Bala", "TC-0002", { business_line: "both", open_leads: 1 }), added_at: NOW },
  ],
  archived_at: null,
  created_at: NOW,
  updated_at: NOW,
};

const officers = {
  ...callers,
  id: OFFICER_TEAM,
  name: "Field officers",
  member_role: "employee",
  manager: person(ARJUN, "Arjun", "SA-0002", { business_line: null }),
  members: [{ ...person(DEV, "Dev", "OF-0001", { open_tasks: 0 }), added_at: NOW }],
};

async function signIn(page: Page, baseURL: string | undefined) {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "admin");
}

async function mockTeams(page: Page) {
  const calls = { removed: [] as string[], added: [] as string[] };
  await page.route("**/api/v1/admin/teams**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (url.pathname === "/api/v1/admin/teams/eligible") {
      return route.fulfill({
        json: {
          managers: [],
          members: [person(CHITRA, "Chitra", "TC-0003", { loan_specialty_id: FIXTURE_ID, loan_specialty_label: "Home Loan", open_leads: 3 })],
        },
      });
    }
    if (method === "DELETE") {
      calls.removed.push(url.pathname);
      return route.fulfill({ json: { ...callers, members: [callers.members[1]] } });
    }
    if (method === "POST" && url.pathname.includes("/members/")) {
      calls.added.push(url.pathname);
      return route.fulfill({ status: 422, json: { detail: [
        { loc: ["path", "staff_profile_uuid"], msg: "This person is already in a team in this business line.", type: "value_error" },
      ] } });
    }
    return route.fulfill({ json: { teams: [callers, officers], can_edit: true } });
  });
  return calls;
}

function staffUser(id: string, first: string, profile: Record<string, unknown>, status = "active") {
  return {
    id,
    first_name: first,
    last_name: "Rao",
    mobile: "+919800000001",
    email: null,
    status,
    roles: [profile.role],
    client_profiles: [],
    created_at: NOW,
    last_login_at: null,
    role_profiles: [{ business_line: "loans", teams: [], loan_specialty_id: null, loan_specialty_label: null, ...profile }],
  };
}

const ASHA_USER = staffUser("40000000-0000-4000-8000-000000000001", "Asha", {
  profile_uuid: ASHA,
  role: "telecaller",
  code: "TC-0001",
  loan_specialty_id: FIXTURE_ID,
  loan_specialty_label: "Home Loan",
  teams: [{ business_line: "loans", name: "North callers", manager_staff_profile_uuid: MEERA, manager_name: "Meera Rao" }],
});
const MEERA_USER = staffUser("40000000-0000-4000-8000-000000000009", "Meera", {
  profile_uuid: MEERA,
  role: "sub_admin",
  code: "SA-0001",
  business_line: null,
  teams: [{ business_line: "loans", name: "North callers", manager_staff_profile_uuid: MEERA, manager_name: "Meera Rao" }],
});
const RIYA_USER = staffUser("40000000-0000-4000-8000-000000000005", "Riya", {
  profile_uuid: "30000000-0000-4000-8000-000000000005",
  role: "employee",
  code: "OF-0005",
  business_line: "real_estate",
});

test("the Teams page shows department, product and the open leads that stay with a member", async ({ page, baseURL }, info) => {
  await signIn(page, baseURL);
  const calls = await mockTeams(page);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/teams", { waitUntil: "domcontentloaded" });

  const members = page.getByRole("list", { name: "North callers members" });
  await expect(members).toContainText("Asha Rao", { timeout: 25_000 });
  const asha = members.getByRole("listitem").filter({ hasText: "Asha Rao" });
  await expect(asha).toContainText("Loans · Home Loan");
  await expect(asha).toContainText("2 open leads");
  const bala = members.getByRole("listitem").filter({ hasText: "Bala Rao" });
  await expect(bala).toContainText("Loans and Real Estate · No product");
  await expect(bala).toContainText("1 open lead");
  // The manager is a Sub Admin: both departments, no product.
  const card = page.getByRole("article").filter({ hasText: "North callers" });
  await expect(card).toContainText("Managed by Meera Rao");
  await expect(card).toContainText("All departments");
  await expect(page.getByRole("list", { name: "Field officers members" })).toContainText("0 open tasks");

  // Removing someone says how many open leads stay with them.
  await page.getByRole("button", { name: "Remove Asha Rao from North callers" }).click();
  const confirm = page.getByRole("dialog", { name: "Remove Asha Rao?" });
  await expect(confirm).toContainText("2 open leads stay with them. Meera will no longer see their work. If they join another team, its manager will.");
  await confirm.getByRole("button", { name: "Remove" }).click();
  await expect.poll(() => calls.removed).toEqual([`/api/v1/admin/teams/${TEAM_ID}/members/${ASHA}`]);
  await expect(members.getByText("Asha Rao")).toHaveCount(0);
  await page.getByRole("button", { name: "Remove Bala Rao from North callers" }).click();
  await expect(page.getByRole("dialog", { name: "Remove Bala Rao?" })).toContainText("1 open lead stays with them.");
  await page.getByRole("button", { name: "Cancel" }).click();

  // Adding someone: the picker shows department and product, the dialog the
  // leads that come with them, and a refusal sits under the field.
  await card.getByRole("button", { name: "Add member" }).click();
  const add = page.getByRole("dialog", { name: "Add to North callers" });
  await add.getByRole("button", { name: "Add member" }).click();
  await expect(add.getByText("Choose someone to add.")).toBeVisible();
  await expect(add.getByRole("combobox", { name: "Telecaller" })).toHaveAttribute("aria-invalid", "true");
  await add.getByRole("combobox", { name: "Telecaller" }).click();
  await page.getByRole("option", { name: "Chitra Rao · TC-0003 · Loans · Home Loan" }).click();
  await expect(add.getByRole("status")).toHaveText("3 open leads stay with them. Meera will see their work once they join.");
  await add.getByRole("button", { name: "Add member" }).click();
  await expect.poll(() => calls.added).toEqual([`/api/v1/admin/teams/${TEAM_ID}/members/${CHITRA}`]);
  await expect(add.getByText("This person is already in a team in this business line.")).toBeVisible();
  await expect(add.getByRole("combobox", { name: "Telecaller" })).toHaveAttribute("aria-invalid", "true");
  await page.screenshot({ path: info.outputPath("teams-add-member-1440.png"), fullPage: true });
  await add.getByRole("button", { name: "Cancel" }).click();

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(asha).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
  await page.screenshot({ path: info.outputPath("teams-390.png"), fullPage: true });
});

test("All staff filters by product, department, role, manager and status in the API", async ({ page, baseURL }, info) => {
  await signIn(page, baseURL);
  await mockTeams(page);
  const queries: URLSearchParams[] = [];
  let fail = false;
  await page.route("**/api/v1/admin/users?**", async (route) => {
    const url = new URL(route.request().url());
    queries.push(url.searchParams);
    if (fail) return route.fulfill({ status: 500, json: { detail: "Server error" } });
    if (url.searchParams.get("team_manager") === ARJUN) {
      return route.fulfill({ json: { users: [], total: 0, staff_excluded: false } });
    }
    return route.fulfill({ json: { users: [ASHA_USER, MEERA_USER, RIYA_USER], total: 3, staff_excluded: false } });
  });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/teams?view=staff", { waitUntil: "domcontentloaded" });

  await expect(page.getByRole("tab", { name: "All staff" })).toHaveAttribute("aria-selected", "true", { timeout: 25_000 });
  await expect.poll(() => queries.at(-1)?.get("staff_only")).toBe("true");
  expect(queries.at(-1)?.get("status")).toBe("active");
  const table = page.getByRole("table");
  for (const header of ["Staff member", "Role", "Department", "Product", "Team and manager", "Status"]) {
    await expect(table.getByRole("columnheader", { name: header })).toBeVisible();
  }
  const ashaRow = table.getByRole("row").filter({ hasText: "Asha Rao" });
  await expect(ashaRow).toContainText("Telecaller");
  await expect(ashaRow).toContainText("Home Loan");
  await expect(ashaRow).toContainText("North callers · Meera Rao");
  const meeraRow = table.getByRole("row").filter({ hasText: "SA-0001" });
  await expect(meeraRow).toContainText("Sub Admin");
  await expect(meeraRow).toContainText("All departments");
  await expect(meeraRow).toContainText("Manages North callers");
  const riyaRow = table.getByRole("row").filter({ hasText: "Riya Rao" });
  await expect(riyaRow).toContainText("Real Estate");
  await expect(riyaRow).toContainText("Not applicable");
  await expect(riyaRow).toContainText("No team");
  await expect(page.getByText("3 staff members")).toBeVisible();

  await page.getByRole("combobox", { name: "Filter by role" }).click();
  await page.getByRole("option", { name: "Telecaller" }).click();
  await expect.poll(() => queries.at(-1)?.get("role")).toBe("telecaller");
  await page.getByRole("combobox", { name: "Filter by department" }).click();
  await page.getByRole("option", { name: "Loans" }).click();
  await expect.poll(() => queries.at(-1)?.get("department")).toBe("loans");
  await page.getByRole("combobox", { name: "Filter by product" }).click();
  await page.getByRole("option", { name: "Personal Loan" }).click();
  await expect.poll(() => queries.at(-1)?.get("product_id")).toBe(FIXTURE_ID);
  await page.getByRole("combobox", { name: "Filter by team manager" }).click();
  await expect(page.getByRole("option", { name: "Arjun Rao" })).toBeVisible();
  await page.getByRole("option", { name: "Meera Rao" }).click();
  await expect.poll(() => queries.at(-1)?.get("team_manager")).toBe(MEERA);
  await page.getByRole("combobox", { name: "Filter by account status" }).click();
  await page.getByRole("option", { name: "All statuses" }).click();
  await expect.poll(() => queries.at(-1)?.has("status")).toBe(false);
  const last = queries.at(-1)!;
  expect(Object.fromEntries(last)).toMatchObject({
    staff_only: "true", role: "telecaller", department: "loans", product_id: FIXTURE_ID, team_manager: MEERA, offset: "0",
  });
  await page.getByLabel("Search staff").fill("asha");
  await expect.poll(() => queries.at(-1)?.get("search")).toBe("asha");
  await page.screenshot({ path: info.outputPath("all-staff-1440.png"), fullPage: true });

  // A manager with no staff matches gives the filtered empty state.
  await page.getByRole("combobox", { name: "Filter by team manager" }).click();
  await page.getByRole("option", { name: "Arjun Rao" }).click();
  await expect(page.getByRole("heading", { name: "No staff match these filters" })).toBeVisible();
  await page.getByRole("button", { name: "Clear all" }).click();
  await expect.poll(() => queries.at(-1)?.get("status")).toBe("active");
  expect(queries.at(-1)?.has("team_manager")).toBe(false);
  await expect(table.getByRole("row").filter({ hasText: "Asha Rao" })).toBeVisible();

  // Phones get cards, not a sideways-scrolling table.
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByText("North callers · Meera Rao")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
  await page.screenshot({ path: info.outputPath("all-staff-390.png"), fullPage: true });

  // A failed read offers a retry.
  fail = true;
  await page.getByRole("combobox", { name: "Filter by role" }).click();
  await page.getByRole("option", { name: "Officer" }).click();
  await expect(page.getByRole("button", { name: /try again|retry/i })).toBeVisible();
  fail = false;
  await page.getByRole("button", { name: /try again|retry/i }).click();
  await expect(page.getByText("3 staff members")).toBeVisible();
});

test("All staff explains a delegated Admin's empty directory", async ({ page, baseURL }) => {
  await signIn(page, baseURL);
  await mockTeams(page);
  await page.route("**/api/v1/admin/users?**", (route) =>
    route.fulfill({ json: { users: [], total: 0, staff_excluded: true } }),
  );
  await page.goto("/dashboard/teams", { waitUntil: "domcontentloaded" });
  await page.getByRole("tab", { name: "All staff" }).click({ timeout: 25_000 });
  await expect(page).toHaveURL(/view=staff/);
  await expect(page.getByRole("heading", { name: "Staff accounts are not part of your access" })).toBeVisible();
});

test("All staff treats a refused directory as outside a delegated Admin's access", async ({ page, baseURL }) => {
  await signIn(page, baseURL);
  await mockTeams(page);
  // Teams grant without the directory grant: the API refuses the list.
  await page.route("**/api/v1/admin/users?**", (route) =>
    route.fulfill({ status: 403, json: { detail: "Not allowed" } }),
  );
  await page.goto("/dashboard/teams?view=staff", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { name: "Staff accounts are not part of your access" })).toBeVisible({
    timeout: 25_000,
  });
  await expect(page.getByText("This account isn't active")).toHaveCount(0);
});
