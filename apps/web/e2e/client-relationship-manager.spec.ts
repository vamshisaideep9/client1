import { expect, test } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(150_000);

const CLIENT_ID = "c0000000-0000-4000-8000-000000000001";
const OTHER_CLIENT_ID = "c0000000-0000-4000-8000-000000000002";
const USER_ID = "c1000000-0000-4000-8000-000000000001";
const RM_ID = "70000000-0000-4000-8000-000000000001";
const NOTE_ID = "c2000000-0000-4000-8000-000000000001";

async function signIn(page: import("@playwright/test").Page, role: "admin" | "sub_admin" | "client", baseURL: string) {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
  await mockMobileApi(page, role);
}

const meera = {
  id: CLIENT_ID, name: "Meera Client", customer_code: "DL-000123", mobile: "+919876500001",
  business_line: "loans", lead_count: 1, application_count: 1, deal_count: 0, enquiry_count: 0,
  latest_kind: "loan_application", latest_status: "under_review", latest_at: "2026-12-01T09:00:00Z",
  assigned_at: "2026-11-30T09:00:00Z",
};
const ravi = {
  ...meera, id: OTHER_CLIENT_ID, name: "Ravi Client", customer_code: "DL-000124", mobile: "+919876500002",
  application_count: 0, latest_kind: "lead", latest_status: "new",
};

test("a Relationship Manager searches their Clients, opens one and adds a note", async ({ page, baseURL }, info) => {
  await signIn(page, "sub_admin", baseURL!);
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    first_name: "Riya", last_name: "Manager", email: "rm@example.test", email_verified: true, profiles: [],
    sub_admin_access: { status: "active", version: 1, grants: [{
      assignment: "relationship_manager", business_line: "loans", actions: ["view", "follow_up"], agent_profile_ids: [],
    }] },
  } }));
  await page.route("**/api/v1/relationships", (route) => route.fulfill({ json: [] }));
  const searches: string[] = [];
  await page.route("**/api/v1/relationships/clients?*", (route) => {
    const search = new URL(route.request().url()).searchParams.get("search") ?? "";
    searches.push(search);
    const clients = search ? [meera].filter((item) => item.name.toLowerCase().includes(search.toLowerCase())) : [meera, ravi];
    return route.fulfill({ json: { clients, total: clients.length } });
  });
  await page.route(`**/api/v1/relationships/clients/${CLIENT_ID}/records`, (route) => route.fulfill({ json: {
    client: meera,
    records: [
      { kind: "loan_application", id: OTHER_CLIENT_ID, ref: "LN-00000042", business_line: "loans", status: "under_review", product_label: "Home Loan", created_at: "2026-11-30T09:00:00Z", updated_at: "2026-12-01T09:00:00Z" },
      { kind: "lead", id: CLIENT_ID, ref: "LD-00000007", business_line: "loans", status: "working", product_label: null, created_at: "2026-11-29T09:00:00Z", updated_at: "2026-11-30T09:00:00Z" },
    ],
  } }));
  await page.route(`**/api/v1/relationships/clients/${CLIENT_ID}/activity`, (route) => route.fulfill({ json: [] }));
  let saved: unknown;
  await page.route(`**/api/v1/relationships/clients/${CLIENT_ID}/notes`, async (route) => {
    saved = route.request().postDataJSON();
    await route.fulfill({ status: 201, json: { id: NOTE_ID, kind: "follow_up", note: "Called about the sanction letter", created_at: "2026-12-02T09:00:00Z" } });
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/dashboard/relationships");
  await expect(page.getByRole("heading", { name: "Relationships" })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("tab", { name: "Clients" }).click();
  await expect(page).toHaveURL(/tab=clients/);
  await expect(page.getByRole("button", { name: /Ravi Client/ })).toBeVisible();

  await page.getByRole("searchbox", { name: "Search Clients" }).fill("meera");
  await expect(page.getByRole("button", { name: /Ravi Client/ })).toHaveCount(0);
  expect(searches).toContain("meera");
  await page.getByRole("button", { name: /Meera Client/ }).click();
  await expect(page).toHaveURL(new RegExp(`client=${CLIENT_ID}`));

  const records = page.getByRole("table", { name: "Records for Meera Client" });
  await expect(records.getByText("LN-00000042")).toBeVisible();
  await expect(records.getByText("Under review")).toBeVisible();
  await expect(records.getByText("Home Loan")).toBeVisible();

  await page.getByLabel("Note", { exact: true }).fill("Called about the sanction letter");
  await page.getByRole("button", { name: "Save note" }).click();
  await expect.poll(() => saved).toEqual({ kind: "follow_up", note: "Called about the sanction letter" });
  await expect(page.getByText("Called about the sanction letter")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(391);
  await page.screenshot({ path: info.outputPath("rm-client-detail-390.png"), fullPage: true });

  // The URL keeps the tab and the open Client.
  await page.reload();
  await expect(page.getByRole("table", { name: "Records for Meera Client" })).toBeVisible({ timeout: 30_000 });
});

test("the Main Admin sets a Client's Relationship Manager from Users", async ({ page, baseURL }, info) => {
  await signIn(page, "admin", baseURL!);
  let manager: { staff_profile_id: string; name: string | null; staff_code: string } | null = null;
  const user = () => ({
    role_profiles: [], id: USER_ID, first_name: "Meera", last_name: "Client", mobile: "+919876500001", email: null,
    status: "active", roles: ["client"], created_at: "2026-11-01T09:00:00Z", last_login_at: null,
    client_profiles: [{
      id: CLIENT_ID, business_line: "loans", customer_code: "DL-000123", status: "active",
      created_at: "2026-11-01T09:00:00Z", updated_at: "2026-11-01T09:00:00Z", relationship_manager: manager,
    }],
  });
  await page.route("**/api/v1/admin/users?*", (route) => route.fulfill({ json: { users: [user()], total: 1 } }));
  let saved: unknown;
  await page.route(`**/api/v1/admin/clients/${CLIENT_ID}/relationship-manager`, async (route) => {
    if (route.request().method() === "PUT") {
      saved = route.request().postDataJSON();
      manager = { staff_profile_id: RM_ID, name: "Riya Manager", staff_code: "SUB-0001" };
      await route.fulfill({ json: { client_profile_id: CLIENT_ID, business_line: "loans", relationship_manager: manager, source: "admin", assigned_at: "2026-12-02T09:00:00Z" } });
      return;
    }
    await route.fulfill({ json: {
      client_profile_id: CLIENT_ID, business_line: "loans", relationship_manager: manager, source: null, assigned_at: null,
      options: [{ staff_profile_id: RM_ID, name: "Riya Manager", staff_code: "SUB-0001", client_count: 4, current: false }],
    } });
  });

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/dashboard/users");
  await page.locator("section").filter({ has: page.getByRole("heading", { name: "Operational accounts" }) })
    .getByRole("button", { name: "Full view" }).click();
  const workspace = page.getByRole("dialog", { name: "Operational accounts" });
  await expect(workspace.getByRole("columnheader", { name: "Relationship Manager" })).toBeVisible({ timeout: 30_000 });
  await expect(workspace.getByText("Not assigned")).toBeVisible();
  await workspace.getByRole("button", { name: "Change Meera Client's Loans Relationship Manager" }).click();
  const picker = page.getByRole("dialog", { name: "Loans Relationship Manager for Meera Client" });
  await expect(picker.getByText("4 Clients", { exact: false })).toBeVisible();
  await picker.getByRole("radio", { name: /Riya Manager/ }).check();
  await page.screenshot({ path: info.outputPath("admin-client-rm-1440.png"), fullPage: true });
  await picker.getByRole("button", { name: "Save" }).click();
  await expect.poll(() => saved).toEqual({ sub_admin_profile_id: RM_ID });
  await expect(workspace.getByText("Riya Manager · SUB-0001")).toBeVisible();
  // The account dialog behind the row did not open.
  await expect(page.getByRole("dialog", { name: /Meera Client/ })).toHaveCount(0);
});

test("a Client sees their Relationship Manager on the home page", async ({ page, baseURL }, info) => {
  await signIn(page, "client", baseURL!);
  await page.route("**/api/v1/client/relationship-managers", (route) => route.fulfill({ json: [
    { business_line: "loans", name: "Riya Manager", staff_code: "SUB-0001" },
  ] }));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/dashboard");
  const card = page.getByRole("region", { name: "Your Relationship Manager" });
  await expect(card.getByText("Riya Manager")).toBeVisible({ timeout: 30_000 });
  await expect(card.getByText("Staff code SUB-0001", { exact: false })).toBeVisible();
  await expect(card.getByText(/\+91|@/)).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(391);
  await page.screenshot({ path: info.outputPath("client-home-rm-390.png"), fullPage: true });
});
