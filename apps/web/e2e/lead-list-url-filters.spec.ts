import { expect, test, type Page } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// Synthetic fixtures only. Client feedback round 4, slice 3: lead list filters
// live in the URL, so opening a lead and coming Back keeps them; the product
// filter takes several products; leads filter by Officer, Reassigned and the
// other lead-history flags; the detail page's Back link never leaves the
// dashboard.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

const HOME = "81000000-0000-4000-8000-000000000001";
const CARD = "81000000-0000-4000-8000-000000000002";
const PERSONAL = "81000000-0000-4000-8000-000000000003";
const MOVED = "82000000-0000-4000-8000-000000000001";
const CARD_LEAD = "82000000-0000-4000-8000-000000000002";
const PLAIN = "82000000-0000-4000-8000-000000000003";
const OLGA = { name: "Olga Field", staff_code: "EM-LN7K9OLGA" };
const OMAR = { name: "Omar Early", staff_code: "EM-LN7K9OMAR" };

const rows = (page: Page) => page.locator("tbody tr");

async function routeCatalogue(page: Page) {
  await page.route("**/api/v1/loans/loan-types", (route) =>
    route.fulfill({
      json: {
        loan_types: [
          { id: HOME, name: "home", label: "Home Loan", category: "loan" },
          { id: CARD, name: "card", label: "Credit Card", category: "credit_card" },
          { id: PERSONAL, name: "personal", label: "Personal Loan", category: "loan" },
        ].map((product) => ({ ...product, display_order: 1, form_version: 1, form_schema: { sections: [] }, last_updated_at: null })),
      },
    }),
  );
  await page.route("**/api/v1/loans/banks**", (route) => route.fulfill({ json: { banks: [] } }));
}

function telecallerLead(id: string, name: string, patch: Record<string, unknown>) {
  return {
    id,
    lead_ref: `LD-0000030${id.slice(-1)}`,
    name,
    mobile: "+919876543210",
    business_line: "loans",
    status: "working",
    requirement: null,
    last_disposition: null,
    last_interest_level: null,
    next_follow_up_at: null,
    created_at: "2026-11-12T04:00:00Z",
    updated_at: "2026-11-14T08:45:00Z",
    latest_request: null,
    loan_statuses: [],
    referrer: null,
    facets: { loans: [], deals: [] },
    resubmit_count: 0,
    reassign_count: 0,
    officer: null as { name: string | null; staff_code: string } | null,
    ...patch,
  };
}

const TELECALLER_LEADS = [
  telecallerLead(MOVED, "Home Moved Lead", {
    product_id: HOME,
    product_label: "Home Loan",
    reassign_count: 1,
    last_reassigned_at: "2026-11-20T06:00:00Z",
    officer: OLGA,
  }),
  telecallerLead(CARD_LEAD, "Card Lead", { product_id: CARD, product_label: "Credit Card", officer: OMAR }),
  telecallerLead(PLAIN, "Personal Lead", { product_id: PERSONAL, product_label: "Personal Loan" }),
];

async function mockTelecaller(page: Page, baseURL: string) {
  await mockMobileApi(page, "telecaller", "loans");
  await routeCatalogue(page);
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
  await page.route("**/api/v1/telecaller/leads", (route) => route.fulfill({ json: TELECALLER_LEADS }));
  await page.route(`**/api/v1/telecaller/leads/${MOVED}`, (route) =>
    route.fulfill({
      json: {
        ...TELECALLER_LEADS[0],
        activities: [],
        loan_applications: [],
        financial_enquiries: [],
        property_enquiries: [],
        site_visits: [],
        property_deals: [],
        tasks: [],
      },
    }),
  );
  await page.route(`**/api/v1/telecaller/leads/${MOVED}/client-history`, (route) =>
    route.fulfill({ json: { business_line: "loans", leads: [] } }),
  );
}

/** The checkbox list a multi-select opened (it renders outside the "More filters" panel). */
function choices(page: Page, label: string) {
  return page.getByRole("group", { name: label, exact: true }).filter({ has: page.getByRole("checkbox") });
}

test("telecaller filters survive opening a lead and coming back", async ({ page, baseURL }) => {
  await mockTelecaller(page, baseURL!);
  await page.setViewportSize({ width: 1365, height: 900 });
  await page.goto("/dashboard/leads", { waitUntil: "domcontentloaded" });
  await expect(rows(page)).toHaveCount(3, { timeout: 60_000 });

  // Several products at once.
  await page.getByRole("button", { name: /^More filters/ }).click();
  await page.getByRole("button", { name: "Filter by product" }).click();
  await choices(page, "Product").getByRole("checkbox", { name: "Home Loan" }).click();
  await choices(page, "Product").getByRole("checkbox", { name: "Credit Card" }).click();
  await expect(rows(page)).toHaveCount(2);
  await expect(rows(page).filter({ hasText: "Personal Lead" })).toHaveCount(0);
  await page.keyboard.press("Escape");

  // The lead's Officer.
  await page.getByRole("button", { name: "Filter by officer" }).click();
  await choices(page, "Officer").getByRole("checkbox", { name: "Olga Field · EM-LN7K9OLGA" }).click();
  await expect(rows(page)).toHaveCount(1);
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");

  // Reassigned leads.
  await page.getByRole("combobox", { name: "Filter by reassignment" }).click();
  await page.getByRole("option", { name: "Not reassigned", exact: true }).click();
  await expect(rows(page)).toHaveCount(0);
  await page.getByRole("combobox", { name: "Filter by reassignment" }).click();
  await page.getByRole("option", { name: "Reassigned", exact: true }).click();
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page).first()).toContainText("Home Moved Lead");

  await expect(page).toHaveURL(new RegExp(`[?&]product=${HOME}(,|%2C)${CARD}`));
  await expect(page).toHaveURL(/[?&]officer=EM-LN7K9OLGA/);
  await expect(page).toHaveURL(/[?&]reassigned=yes/);
  const listUrl = page.url();

  await rows(page).first().click();
  // A first visit compiles the detail route in dev, so allow for it.
  await expect(page).toHaveURL(new RegExp(`/dashboard/leads/${MOVED}\\?back=`), { timeout: 60_000 });
  await expect(page.getByRole("heading", { level: 1, name: "Home Moved Lead" })).toBeVisible({ timeout: 60_000 });
  await page.getByRole("link", { name: "Back to leads" }).click();

  await expect(page).toHaveURL(/\/dashboard\/leads\?/, { timeout: 60_000 });
  expect(new URL(page.url()).searchParams.get("officer")).toBe(new URL(listUrl).searchParams.get("officer"));
  await expect(rows(page)).toHaveCount(1, { timeout: 60_000 });
  await expect(rows(page).first()).toContainText("Home Moved Lead");
  await expect(page.getByRole("button", { name: "Remove filter Product: Home Loan +1" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove filter Officer: Olga Field · EM-LN7K9OLGA" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Filter by reassignment" })).toContainText("Reassigned");
  await page.screenshot({ path: test.info().outputPath("telecaller-filters-after-back.png"), fullPage: true });

  // Clearing one filter keeps the others.
  await page.getByRole("button", { name: "Remove filter Officer: Olga Field · EM-LN7K9OLGA" }).click();
  await expect(rows(page)).toHaveCount(1);
  await expect(page).not.toHaveURL(/officer=/);
});

test("the Back link stays on the dashboard whatever the link says", async ({ page, baseURL }) => {
  await mockTelecaller(page, baseURL!);
  await page.setViewportSize({ width: 1365, height: 900 });
  for (const back of [
    "https://evil.example/dashboard/leads",
    "//evil.example/dashboard/leads",
    "/\\evil.example",
    "javascript:alert(1)",
    "/dashboard/admin-leads?status=working",
  ]) {
    await page.goto(`/dashboard/leads/${MOVED}?back=${encodeURIComponent(back)}`, { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("link", { name: "Back to leads" })).toHaveAttribute("href", "/dashboard/leads", {
      timeout: 60_000,
    });
  }
  await page.goto(`/dashboard/leads/${MOVED}?back=${encodeURIComponent("/dashboard/leads?status=working")}`, {
    waitUntil: "domcontentloaded",
  });
  await expect(page.getByRole("link", { name: "Back to leads" })).toHaveAttribute(
    "href",
    "/dashboard/leads?status=working",
    { timeout: 60_000 },
  );
});

// --- Admin ---------------------------------------------------------------------

function adminLead(id: string, name: string, patch: Record<string, unknown>) {
  return {
    id,
    lead_ref: `LD-0000040${id.slice(-1)}`,
    name,
    mobile: "+919876543210",
    business_line: "loans",
    status: "working",
    origin: "direct",
    assigned_telecaller_staff_profile_uuid: "83000000-0000-4000-8000-000000000001",
    assigned_telecaller_name: "Tara Caller",
    assigned_telecaller_staff_code: "TC-LN7K9TARA",
    created_at: "2026-11-12T04:00:00Z",
    updated_at: "2026-11-14T08:45:00Z",
    resubmit_count: 0,
    last_resubmitted_at: null,
    reassign_count: 0,
    last_reassigned_at: null,
    agent_expired_at: null,
    product_id: null as string | null,
    product_label: null,
    officer: null as { name: string | null; staff_code: string } | null,
    ...patch,
  };
}

const ADMIN_LEADS = [
  adminLead(MOVED, "Home Moved Lead", {
    product_id: HOME,
    product_label: "Home Loan",
    reassign_count: 2,
    officer: OLGA,
  }),
  adminLead(CARD_LEAD, "Card Lead", { product_id: CARD, product_label: "Credit Card", officer: OMAR }),
  adminLead(PLAIN, "Personal Lead", { product_id: PERSONAL, product_label: "Personal Loan" }),
];

/** The API's own filtering, so the test sees what the server would return. */
function serverFiltered(query: URLSearchParams) {
  const products = query.getAll("product_id");
  const officers = query.getAll("officer_code");
  const reassigned = query.get("reassigned");
  return ADMIN_LEADS.filter(
    (lead) =>
      (products.length === 0 || products.includes(lead.product_id ?? "")) &&
      (officers.length === 0 || officers.includes(lead.officer?.staff_code ?? "")) &&
      (reassigned === null || (reassigned === "true") === lead.reassign_count > 0),
  );
}

test("admin lead filters run on the server and survive a reload and a lead's details", async ({ page, baseURL }) => {
  await mockMobileApi(page, "admin", "loans");
  await routeCatalogue(page);
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const queries: URLSearchParams[] = [];
  await page.route("**/api/v1/admin/leads/assigned**", (route) => {
    const query = new URL(route.request().url()).searchParams;
    queries.push(query);
    return route.fulfill({ json: serverFiltered(query) });
  });
  await page.route("**/api/v1/admin/employees**", (route) => {
    const role = new URL(route.request().url()).searchParams.get("role");
    const staff =
      role === "telecaller"
        ? [{ id: "83000000-0000-4000-8000-000000000001", staff_code: "TC-LN7K9TARA", business_line: "loans", first_name: "Tara", last_name: "Caller" }]
        : [
            { id: "84000000-0000-4000-8000-000000000001", staff_code: OLGA.staff_code, business_line: "loans", first_name: "Olga", last_name: "Field" },
            { id: "84000000-0000-4000-8000-000000000002", staff_code: OMAR.staff_code, business_line: "loans", first_name: "Omar", last_name: "Early" },
          ];
    return route.fulfill({ json: staff });
  });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/admin-leads", { waitUntil: "domcontentloaded" });
  await expect(rows(page)).toHaveCount(3, { timeout: 60_000 });
  await expect(rows(page).filter({ hasText: "Home Moved Lead" })).toContainText("Olga Field · EM-LN7K9OLGA");
  await expect(rows(page).filter({ hasText: "Home Moved Lead" })).toContainText("Reassigned 2 times");

  // Several products, sent to the API.
  await page.getByRole("button", { name: "Filter by product" }).click();
  await choices(page, "Product").getByRole("checkbox", { name: "Home Loan" }).click();
  await choices(page, "Product").getByRole("checkbox", { name: "Credit Card" }).click();
  await page.keyboard.press("Escape");
  await expect.poll(() => queries.at(-1)?.getAll("product_id")).toEqual([HOME, CARD]);
  await expect(rows(page)).toHaveCount(2);

  // The Officer, also server-side.
  await page.getByRole("button", { name: /^More filters/ }).click();
  await page.getByRole("button", { name: "Filter by officer" }).click();
  await choices(page, "Officer").getByRole("checkbox", { name: "Olga Field · EM-LN7K9OLGA" }).click();
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await expect.poll(() => queries.at(-1)?.getAll("officer_code")).toEqual([OLGA.staff_code]);
  await expect(rows(page)).toHaveCount(1);
  await expect(page).toHaveURL(/[?&]officer=EM-LN7K9OLGA/);

  // A reload asks the API for the same filters straight away.
  const before = queries.length;
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect.poll(() => queries.length).toBeGreaterThan(before);
  expect(queries[before].getAll("product_id")).toEqual([HOME, CARD]);
  expect(queries[before].getAll("officer_code")).toEqual([OLGA.staff_code]);
  await expect(rows(page)).toHaveCount(1, { timeout: 60_000 });
  await expect(page.getByRole("button", { name: "Remove filter Officer: Olga Field · EM-LN7K9OLGA" })).toBeVisible();

  // Opening a lead's details and closing them keeps the list as it was.
  await rows(page).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(rows(page)).toHaveCount(1);
  await expect(page).toHaveURL(/[?&]officer=EM-LN7K9OLGA/);
  await page.screenshot({ path: test.info().outputPath("admin-lead-filters.png"), fullPage: true });
});
