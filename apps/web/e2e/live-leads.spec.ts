import { expect, test, type Page } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

test.setTimeout(120_000);

const leadId = "20000000-0000-4000-8000-000000000001";
const detailUrl = "/dashboard/leads/" + leadId;
const lead = {
  id: leadId, name: "Asha Rao", mobile: "+919812345678", business_line: "loans",
  status: "new", registered: false, editable: true, resubmittable: false, resubmit_count: 0,
  last_resubmitted_at: null, eligibility: "eligible", eligibility_reason: "accepted",
  eligibility_reason_label: "Accepted", facets: { loans: [], properties: [] }, loan_statuses: [],
  last_disposition: null, next_follow_up_at: null, requirement: null,
  created_at: "2026-12-09T08:00:00Z", updated_at: "2026-12-09T08:00:00Z",
};

async function signIn(page: Page, role: "agent" | "telecaller", baseURL: string) {
  await mockMobileApi(page, role);
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
}

test("another Agent session's saved edit reaches the open form and preserves its unsaved notes", async ({ page, browser, baseURL }) => {
  const writerContext = await browser.newContext({ baseURL });
  const writer = await writerContext.newPage();
  let requirement = { email: "first@example.com", notes: "Initial notes" };
  const emailLabel = "Email (optional)";
  const notesLabel = "What are they looking for?";

  try {
    for (const tab of [page, writer]) {
      await signIn(tab, "agent", baseURL!);
      await tab.route("**/api/v1/agent/leads/" + leadId, async route => {
        if (route.request().method() === "PATCH") {
          requirement = { ...requirement, ...route.request().postDataJSON().requirement };
        }
        await route.fulfill({ json: { ...lead, requirement } });
      });
      await tab.goto(detailUrl, { waitUntil: "domcontentloaded" });
      await expect(tab.getByLabel(emailLabel)).toHaveValue(requirement.email, { timeout: 45_000 });
    }

    const original = await page.evaluateHandle(() => document);
    await page.getByLabel(notesLabel).fill("Follow up on Thursday");
    await writer.getByLabel(emailLabel).fill("revised@example.com");
    await writer.getByRole("button", { name: "Save", exact: true }).click();

    await expect(page.getByLabel(emailLabel)).toHaveValue("revised@example.com", { timeout: 10_000 });
    await expect(page.getByLabel(notesLabel)).toHaveValue("Follow up on Thursday");
    await expect(page.getByLabel(notesLabel)).toBeFocused();
    expect(requirement.notes).toBe("Initial notes");
    expect(await original.evaluate(previous => previous === document)).toBe(true);
  } finally {
    await writerContext.close();
  }
});

test("an open Agent list acquires matching leads and retains its search", async ({ page, baseURL }) => {
  const rows = [lead, { ...lead, id: "20000000-0000-4000-8000-000000000002", name: "Ravi Kumar" }];
  await signIn(page, "agent", baseURL!);
  await page.route("**/api/v1/agent/leads", route => route.fulfill({ json: rows }));
  await page.goto("/dashboard/leads", { waitUntil: "domcontentloaded" });
  const search = page.getByLabel("Search leads by name, mobile or lead ref");
  await expect(search).toBeVisible({ timeout: 45_000 });
  await search.fill("Asha");
  const table = page.getByRole("table", { name: "Introduced leads" });
  await expect(table.getByRole("link", { name: "Asha Rao" })).toBeVisible();
  await expect(table.getByRole("link", { name: "Ravi Kumar" })).toHaveCount(0);
  const original = await page.evaluateHandle(() => document);
  rows.push({ ...lead, id: "20000000-0000-4000-8000-000000000003", name: "Asha Shah" });

  await expect(table.getByRole("link", { name: "Asha Shah" })).toBeVisible({ timeout: 10_000 });
  await expect(table.getByRole("link", { name: "Ravi Kumar" })).toHaveCount(0);
  await expect(search).toHaveValue("Asha");
  expect(await original.evaluate(previous => previous === document)).toBe(true);
});

test("a Telecaller loses the open lead details when reassignment revokes access", async ({ page, baseURL }) => {
  await signIn(page, "telecaller", baseURL!);
  let assigned = true;
  await page.route("**/api/v1/telecaller/leads/" + leadId, route => {
    if (!assigned) return route.fulfill({ status: 404, json: { detail: "Lead not found." } });
    return route.fulfill({ json: {
      ...lead, status: "working", latest_request: null, activities: [], loan_applications: [],
      financial_enquiries: [], property_enquiries: [], site_visits: [], property_deals: [], tasks: [],
    } });
  });
  await page.goto(detailUrl, { waitUntil: "domcontentloaded" });
  const name = page.getByText(lead.name, { exact: true });
  await expect(name.first()).toBeVisible({ timeout: 45_000 });
  const original = await page.evaluateHandle(() => document);
  assigned = false;

  await expect(page.getByRole("button", { name: "Try again", exact: true })).toBeVisible({ timeout: 10_000 });
  await expect(name).toHaveCount(0);
  expect(await original.evaluate(previous => previous === document)).toBe(true);
});
