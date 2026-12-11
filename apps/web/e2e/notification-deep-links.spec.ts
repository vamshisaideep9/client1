import { expect, test, type Page } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// Synthetic fixtures only. Client feedback round 4, slice 4: a notification
// opens the record it is about. The Admin bell opens the lead's details on
// Lead assignments (`?lead=<id>`); a Telecaller's bell and home preview open
// the lead's own page. Round 5 (item 10): a released lead's notification opens
// that lead too, and its page says it is no longer assigned (403 and 404 alike).
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

const LEAD = "91000000-0000-4000-8000-000000000001";
const OTHER = "91000000-0000-4000-8000-000000000002";
const NOTE = "92000000-0000-4000-8000-000000000001";

function notification(href: string, type = "lead_assigned") {
  return {
    id: NOTE,
    type,
    title: "Lead needs a look",
    body: "Open the lead for its details.",
    href,
    read_at: null,
    created_at: "2026-12-03T10:00:00Z",
  };
}

async function routeNotifications(page: Page, href: string, type = "lead_assigned") {
  await page.route("**/api/v1/notifications", (route) =>
    route.fulfill({ json: { notifications: [notification(href, type)] } }),
  );
  await page.route("**/api/v1/notifications/unread-count", (route) => route.fulfill({ json: { count: 1 } }));
  await page.route(`**/api/v1/notifications/${NOTE}/read`, (route) =>
    route.fulfill({ json: { ...notification(href, type), read_at: "2026-12-03T10:05:00Z" } }),
  );
}

function adminLead(id: string, name: string) {
  return {
    id,
    lead_ref: `LD-0000050${id.slice(-1)}`,
    name,
    mobile: "+919876543210",
    business_line: "loans",
    status: "working",
    origin: "direct",
    assigned_telecaller_staff_profile_uuid: "93000000-0000-4000-8000-000000000001",
    assigned_telecaller_name: "Tara Caller",
    assigned_telecaller_staff_code: "TC-LN7K9TARA",
    created_at: "2026-11-12T04:00:00Z",
    updated_at: "2026-11-14T08:45:00Z",
    resubmit_count: 0,
    last_resubmitted_at: null,
    reassign_count: 0,
    last_reassigned_at: null,
    agent_expired_at: null,
    product_id: null,
    product_label: null,
    officer: null,
  };
}

test("an Admin's lead notification opens that lead's details", async ({ page, baseURL }) => {
  await mockMobileApi(page, "admin", "loans");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await routeNotifications(page, `/dashboard/admin-leads?lead=${LEAD}`);
  await page.route("**/api/v1/admin/leads/assigned**", (route) =>
    route.fulfill({ json: [adminLead(OTHER, "Other Lead"), adminLead(LEAD, "Linked Lead")] }),
  );
  const detailsRequested: string[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (/\/api\/v1\/admin\/leads\/[^/]+\/details$/.test(path)) detailsRequested.push(path);
  });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/admin-leads?status=working", { waitUntil: "domcontentloaded" });
  await expect(page.locator("tbody tr")).toHaveCount(2, { timeout: 60_000 });

  await page.getByRole("button", { name: /^Notifications, 1 unread/ }).click();
  await expect(page.getByRole("link", { name: /Lead needs a look/ })).toContainText(`Lead ID ${LEAD}`);
  await page.getByRole("link", { name: /Lead needs a look/ }).click();

  const dialog = page.getByRole("dialog", { name: "Correct lead details" });
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText("Linked Lead");
  await expect.poll(() => detailsRequested).toContain(`/api/v1/admin/leads/${LEAD}/details`);
  await expect(page).toHaveURL(new RegExp(`lead=${LEAD}`));
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(page).not.toHaveURL(/[?&]lead=/);

  // A linked lead sits beside the list's own filters (slice 3); closing it
  // forgets only the lead.
  await page.goto(`/dashboard/admin-leads?status=working&lead=${LEAD}`, { waitUntil: "domcontentloaded" });
  await expect(dialog).toBeVisible({ timeout: 60_000 });
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(page).not.toHaveURL(/[?&]lead=/);
  await expect(page).toHaveURL(/[?&]status=working/);
});

test("a malformed lead link shows the plain Admin list", async ({ page, baseURL }) => {
  await mockMobileApi(page, "admin", "loans");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.route("**/api/v1/admin/leads/assigned**", (route) =>
    route.fulfill({ json: [adminLead(LEAD, "Linked Lead")] }),
  );
  await page.goto("/dashboard/admin-leads?lead=..%2Fusers", { waitUntil: "domcontentloaded" });
  await expect(page.locator("tbody tr")).toHaveCount(1, { timeout: 60_000 });
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

async function mockTelecaller(page: Page, baseURL: string) {
  await mockMobileApi(page, "telecaller", "loans");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
  await routeNotifications(page, `/dashboard/leads/${LEAD}`);
  await page.route(`**/api/v1/telecaller/leads/${LEAD}`, (route) =>
    route.fulfill({
      json: {
        id: LEAD,
        lead_ref: "LD-00000501",
        name: "Linked Lead",
        mobile: "+919876543210",
        business_line: "loans",
        status: "working",
        requirement: null,
        last_disposition: null,
        next_follow_up_at: null,
        created_at: "2026-11-01T09:00:00Z",
        updated_at: "2026-11-13T09:00:00Z",
        activities: [],
        tasks: [],
        property_deals: [],
        loan_applications: [],
        financial_enquiries: [],
        property_enquiries: [],
        site_visits: [],
      },
    }),
  );
}

test("a Telecaller's bell opens the lead's own page", async ({ page, baseURL }) => {
  await mockTelecaller(page, baseURL!);
  await page.setViewportSize({ width: 1365, height: 900 });
  await page.goto("/dashboard/notifications", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: /^Notifications, 1 unread/ }).click({ timeout: 60_000 });
  await page.getByRole("dialog").getByRole("link", { name: /Lead needs a look/ }).click();
  await expect(page).toHaveURL(new RegExp(`/dashboard/leads/${LEAD}$`), { timeout: 60_000 });
  await expect(page.getByText("Linked Lead").first()).toBeVisible({ timeout: 60_000 });
});

test("a Telecaller's home notification preview is clickable", async ({ page, baseURL }) => {
  await mockTelecaller(page, baseURL!);
  await page.setViewportSize({ width: 1365, height: 900 });
  await page.goto("/dashboard", { waitUntil: "domcontentloaded" });
  const preview = page.getByRole("list", { name: "Recent notifications" });
  const link = preview.getByRole("link", { name: /Lead needs a look/ });
  await expect(link).toHaveAttribute("href", `/dashboard/leads/${LEAD}`, { timeout: 60_000 });
  await link.click();
  await expect(page).toHaveURL(new RegExp(`/dashboard/leads/${LEAD}$`), { timeout: 60_000 });
});

test("a released lead's notification opens its page, which says it is no longer assigned", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "telecaller", "loans");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await routeNotifications(page, `/dashboard/leads/${LEAD}`, "lead_released");
  // The Telecaller's own endpoint no longer returns the lead.
  await page.route(`**/api/v1/telecaller/leads/${LEAD}`, (route) =>
    route.fulfill({ status: 404, json: { detail: "Lead not found." } }),
  );
  await page.setViewportSize({ width: 1365, height: 900 });
  await page.goto("/dashboard/notifications", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: /^Notifications, 1 unread/ }).click({ timeout: 60_000 });
  await page.getByRole("dialog").getByRole("link", { name: /Lead needs a look/ }).click();

  await expect(page).toHaveURL(new RegExp(`/dashboard/leads/${LEAD}$`), { timeout: 60_000 });
  await expect(
    page.getByRole("heading", { level: 1, name: "This lead is no longer assigned to you." }),
  ).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("Lead not found.")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0);
  const back = page.getByRole("link", { name: "Back to leads" });
  await expect(back).toHaveAttribute("href", "/dashboard/leads");
  await back.click();
  await expect(page).toHaveURL(/\/dashboard\/leads$/, { timeout: 60_000 });
});

test("an Agent sees the same state when the lead is refused (403)", async ({ page, baseURL }) => {
  await mockMobileApi(page, "agent", "loans");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.route(`**/api/v1/agent/leads/${LEAD}`, (route) =>
    route.fulfill({ status: 403, json: { detail: "Forbidden." } }),
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/dashboard/leads/${LEAD}`, { waitUntil: "domcontentloaded" });
  await expect(
    page.getByRole("heading", { level: 1, name: "This lead is no longer assigned to you." }),
  ).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("This account isn't active")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Back to leads" })).toHaveAttribute("href", "/dashboard/leads");
});

test("a support notification opens that ticket", async ({ page, baseURL }) => {
  const TICKET = "94000000-0000-4000-8000-000000000001";
  await mockMobileApi(page, "telecaller", "loans");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.route("**/api/v1/support-tickets/tickets", (route) =>
    route.fulfill({
      json: {
        tickets: [
          {
            id: TICKET,
            category: "general",
            subject: "Linked ticket subject",
            body: "Synthetic ticket body.",
            status: "resolved",
            created_at: "2026-12-01T10:00:00Z",
            updated_at: "2026-12-02T10:00:00Z",
          },
        ],
      },
    }),
  );
  await page.goto(`/dashboard/support?ticket=${TICKET}`, { waitUntil: "domcontentloaded" });
  const dialog = page.getByRole("dialog", { name: "Linked ticket subject" });
  await expect(dialog).toBeVisible({ timeout: 60_000 });
  await expect(dialog).toContainText("Synthetic ticket body.");
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(page).not.toHaveURL(/[?&]ticket=/);
});
