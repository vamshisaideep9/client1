import { expect, test, type Page } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// Synthetic fixtures only: round 6 field-work chain. A Telecaller's Team
// Manager approves or rejects, an Officers' Team Manager assigns an officer
// before the automatic deadline, and everyone sees the same timeline.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

const TEAM_ID = "20000000-0000-4000-8000-000000000081";
const MANAGER = "30000000-0000-4000-8000-000000000081";
const OMAR = "30000000-0000-4000-8000-000000000082";
const OLGA = "30000000-0000-4000-8000-000000000083";
const LEAD = "40000000-0000-4000-8000-000000000081";
const PENDING = "70000000-0000-4000-8000-000000000001";
const SECOND = "70000000-0000-4000-8000-000000000002";
const WAITING = "70000000-0000-4000-8000-000000000003";
const DONE = "70000000-0000-4000-8000-000000000004";
const NOW = "2026-12-16T09:30:00Z";

const TARA = { name: "Tara Telecaller", staff_code: "TC-0081" };
const MEERA = { name: "Meera Rao", staff_code: "SA-0081" };
const OLIVE = { name: "Olive Nair", staff_code: "SA-0082" };
const OMAR_PERSON = { name: "Omar Sheikh", staff_code: "EM-0081" };

function person(id: string, first: string, code: string) {
  return { staff_profile_uuid: id, first_name: first, last_name: "Sheikh", staff_code: code, status: "active", business_line: "loans" };
}

const team = {
  id: TEAM_ID,
  name: "Field officers",
  business_line: "loans",
  member_role: "employee",
  manager: person(MANAGER, "Olive", "SA-0082"),
  members: [
    { ...person(OMAR, "Omar", "EM-0081"), added_at: NOW },
    { ...person(OLGA, "Olga", "EM-0082"), added_at: NOW },
  ],
  archived_at: null,
  created_at: NOW,
  updated_at: NOW,
};

type Timeline = Record<string, unknown>;

function timeline(overrides: Timeline = {}): Timeline {
  return {
    status: "awaiting_manager_approval",
    approval: "pending",
    requested_at: NOW,
    requested_by: TARA,
    approval_decided_at: null,
    approval_decided_by: null,
    rejection_reason: null,
    assignment_due_at: null,
    assigned_at: null,
    assigned_by: null,
    assigned_automatically: false,
    assigned_to: null,
    completed_at: null,
    ...overrides,
  };
}

function row(id: string, ref: string, notes: string, t: Timeline, extra: Record<string, unknown> = {}) {
  return {
    id,
    lead_uuid: LEAD,
    lead_ref: ref,
    business_line: "loans",
    product_id: null,
    product_label: "Home Loan",
    task_type: "document_collection",
    status: t.status,
    notes,
    due_at: null,
    created_at: NOW,
    updated_at: NOW,
    timeline: t,
    can_review: false,
    can_assign: false,
    ...extra,
  };
}

const officers = [
  { staff_profile_uuid: OMAR, first_name: "Omar", last_name: "Sheikh", staff_code: "EM-0081", business_line: "loans", loan_specialty_id: null, loan_specialty_label: null, open_tasks: 1 },
  { staff_profile_uuid: OLGA, first_name: "Olga", last_name: "Sheikh", staff_code: "EM-0082", business_line: "loans", loan_specialty_id: null, loan_specialty_label: null, open_tasks: 4 },
];

function inHours(hours: number): string {
  return new Date(Date.now() + hours * 60 * 60 * 1000).toISOString();
}

function queue() {
  return {
    approvals: [
      row(PENDING, "LD-00000081", "Collect salary slips", timeline(), { can_review: true }),
      row(SECOND, "LD-00000082", "Collect bank statements", timeline(), { can_review: true }),
    ],
    assignments: [
      row(
        WAITING,
        "LD-00000083",
        "Visit the site office",
        timeline({
          status: "awaiting_officer_assignment",
          approval: "approved",
          approval_decided_at: NOW,
          approval_decided_by: MEERA,
          assignment_due_at: inHours(5),
        }),
        { can_assign: true },
      ),
    ],
    officers,
    recent: [
      row(
        DONE,
        "LD-00000084",
        "Collect ID proofs",
        timeline({
          status: "completed",
          approval: "approved",
          approval_decided_at: "2026-12-15T10:00:00Z",
          approval_decided_by: MEERA,
          assigned_at: "2026-12-15T11:00:00Z",
          assigned_by: OLIVE,
          assigned_to: OMAR_PERSON,
          completed_at: "2026-12-15T16:00:00Z",
        }),
      ),
    ],
  };
}

async function mockManager(page: Page) {
  await mockMobileApi(page, "sub_admin");
  const writes: { path: string; body: unknown }[] = [];
  await page.route("**/api/v1/manager/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/api/v1/manager/teams") return route.fulfill({ json: { teams: [team] } });
    if (path === "/api/v1/manager/field-work" && method === "GET") return route.fulfill({ json: queue() });
    if (method === "POST" && path.startsWith("/api/v1/manager/field-work/")) {
      const body = route.request().postDataJSON() ?? null;
      writes.push({ path, body });
      if (path.endsWith("/reject")) {
        return route.fulfill({ json: row(SECOND, "LD-00000082", "Collect bank statements", timeline({ status: "rejected", approval: "rejected", rejection_reason: body.reason, approval_decided_by: MEERA, approval_decided_at: NOW })) });
      }
      if (path.endsWith("/approve")) {
        return route.fulfill({ json: row(PENDING, "LD-00000081", "Collect salary slips", timeline({ status: "awaiting_officer_assignment", approval: "approved", approval_decided_by: MEERA, approval_decided_at: NOW, assignment_due_at: inHours(24) })) });
      }
      if (path.endsWith("/assign")) {
        return route.fulfill({ json: row(WAITING, "LD-00000083", "Visit the site office", timeline({ status: "assigned", approval: "approved", assigned_to: OMAR_PERSON, assigned_by: OLIVE, assigned_at: NOW })) });
      }
    }
    if (path === `/api/v1/manager/field-work/${DONE}`) return route.fulfill({ json: queue().recent[0] });
    return route.fulfill({ status: 404, json: { detail: "Not found in your field-work requests." } });
  });
  return writes;
}

async function openFieldWork(page: Page, baseURL: string, query = "") {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/dashboard/team?section=field-work${query}`, { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("tab", { name: "Field tasks" })).toHaveAttribute("aria-selected", "true", { timeout: 60_000 });
}

test("the Telecaller's team manager approves one request and rejects another with a reason", async ({ page, baseURL }, testInfo) => {
  const writes = await mockManager(page);
  await openFieldWork(page, baseURL!);

  const approvals = page.getByRole("list", { name: "Requests waiting for your approval" });
  await expect(approvals.getByText("Collect salary slips")).toBeVisible({ timeout: 60_000 });
  await expect(approvals.getByText("Requested by Tara Telecaller (TC-0081)").first()).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("field-work-queues-1440.png"), fullPage: true });

  await approvals.getByRole("button", { name: "Approve Lead LD-00000081" }).click();
  await expect.poll(() => writes.map((write) => write.path)).toContain(`/api/v1/manager/field-work/${PENDING}/approve`);

  await approvals.getByRole("button", { name: "Reject Lead LD-00000082" }).click();
  const dialog = page.getByRole("dialog", { name: "Reject field-work request" });
  const reason = dialog.getByLabel("Reason");
  await dialog.getByRole("button", { name: "Reject request" }).click();
  await expect(dialog.getByText("Give a reason for rejecting (at least 3 characters).")).toBeVisible();
  await expect(reason).toHaveAttribute("aria-invalid", "true");
  await expect(reason).toHaveAttribute("aria-describedby", "field-work-reject-reason-error");

  await reason.fill("Call 98765 43210 first");
  await dialog.getByRole("button", { name: "Reject request" }).click();
  await expect(dialog.getByText("Write the reason without phone numbers or email addresses.")).toBeVisible();
  expect(writes.filter((write) => write.path.endsWith("/reject"))).toEqual([]);

  await reason.fill("The client already sent these documents.");
  await dialog.getByRole("button", { name: "Reject request" }).click();
  await expect(dialog).toHaveCount(0);
  expect(writes.find((write) => write.path.endsWith("/reject"))).toEqual({
    path: `/api/v1/manager/field-work/${SECOND}/reject`,
    body: { reason: "The client already sent these documents." },
  });
});

test("the Officers' team manager picks an officer before the automatic deadline", async ({ page, baseURL }, testInfo) => {
  const writes = await mockManager(page);
  await openFieldWork(page, baseURL!);

  const card = page.getByTestId(`field-work-${WAITING}`);
  await expect(card.getByTestId("field-work-deadline")).toHaveText(/^Assigned automatically in (4 h 5\d min|5 h)$/, { timeout: 60_000 });
  await card.getByRole("button", { name: "Assign Lead LD-00000083" }).click();
  await expect(card.getByText("Choose an officer from your team.")).toBeVisible();

  await card.getByRole("combobox", { name: "Officer" }).click();
  // Least busy first.
  const options = page.getByRole("option");
  await expect(options.first()).toHaveText(/Omar Sheikh \(EM-0081\) · 1 open/);
  await page.getByRole("option", { name: /Olga Sheikh/ }).click();
  await card.getByRole("button", { name: "Assign Lead LD-00000083" }).click();
  await expect.poll(() => writes.find((write) => write.path.endsWith("/assign"))).toEqual({
    path: `/api/v1/manager/field-work/${WAITING}/assign`,
    body: { officer_staff_profile_uuid: OLGA },
  });
  await page.screenshot({ path: testInfo.outputPath("field-work-assign-1440.png"), fullPage: true });
});

test("the timeline shows who approved, who assigned and when it was completed", async ({ page, baseURL }) => {
  await mockManager(page);
  await openFieldWork(page, baseURL!);

  const card = page.getByTestId(`field-work-${DONE}`);
  await card.getByText("Progress").click();
  const steps = card.getByRole("list", { name: "Field-work progress" });
  await expect(steps.getByRole("listitem")).toHaveCount(4);
  await expect(steps).toContainText("Requested");
  await expect(steps).toContainText("By Tara Telecaller (TC-0081)");
  await expect(steps).toContainText("Approved");
  await expect(steps).toContainText("By Meera Rao (SA-0081)");
  await expect(steps).toContainText("Assigned to Omar Sheikh (EM-0081)");
  await expect(steps).toContainText("By Olive Nair (SA-0082)");
  await expect(steps).toContainText("Completed");
  await expect(steps.locator("time")).toHaveCount(4);
});

test("a notification link opens the request on the Field tasks tab", async ({ page, baseURL }) => {
  await mockManager(page);
  await openFieldWork(page, baseURL!, `&task=${DONE}`);
  const card = page.getByTestId(`field-work-${DONE}`);
  await expect(card.getByRole("list", { name: "Field-work progress" })).toBeVisible({ timeout: 60_000 });

  // Leaving the tab forgets the link, so Overview stays put instead of the
  // round 4 `?task=` rule sending the reader to the Work tab.
  await page.getByRole("tab", { name: "Overview" }).click();
  await expect(page).not.toHaveURL(/[?&]task=/);
  await expect(page.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");

  // A request that left the caller's chain says so instead of failing.
  await page.goto(`/dashboard/team?section=field-work&task=70000000-0000-4000-8000-000000000099`, { waitUntil: "domcontentloaded" });
  await expect(page.getByText("This request is no longer in your field-work requests.")).toBeVisible({ timeout: 60_000 });
});

test("the field work queues fit a 360px phone", async ({ page, baseURL }, testInfo) => {
  await mockManager(page);
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto(`/dashboard/team?section=field-work`, { waitUntil: "domcontentloaded" });
  await expect(page.getByText("Collect salary slips")).toBeVisible({ timeout: 60_000 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  await page.screenshot({ path: testInfo.outputPath("field-work-360.png"), fullPage: true });
});

// --- The Telecaller's own view -----------------------------------------------------

const TC_LEAD = "60000000-0000-4000-8000-000000000081";

function tcTask(id: string, notes: string, t: Timeline) {
  return {
    id,
    lead_uuid: TC_LEAD,
    business_line: "loans",
    task_type: "document_collection",
    status: t.status,
    notes,
    due_at: null,
    created_at: NOW,
    updated_at: NOW,
    raised_by_staff_profile_uuid: "30000000-0000-4000-8000-000000000091",
    assigned_employee_profile_uuid: null,
    assigned_employee_name: null,
    assigned_employee_code: null,
    field_work: t,
  };
}

test("a Telecaller sees each request's status, the rejection reason and the timeline", async ({ page, baseURL }, testInfo) => {
  await mockMobileApi(page, "telecaller");
  await page.route(`**/api/v1/telecaller/leads/${TC_LEAD}**`, (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/client-history")) return route.fulfill({ json: { business_line: "loans", leads: [] } });
    return route.fulfill({
      json: {
        id: TC_LEAD,
        name: "Ravi Kumar",
        mobile: "+919876543210",
        business_line: "loans",
        status: "working",
        requirement: null,
        last_disposition: "connected",
        next_follow_up_at: null,
        created_at: "2026-01-10T09:00:00Z",
        updated_at: NOW,
        latest_request: null,
        activities: [],
        loan_applications: [],
        financial_enquiries: [],
        property_enquiries: [],
        site_visits: [],
        property_deals: [],
        tasks: [
          tcTask("71000000-0000-4000-8000-000000000001", "Collect salary slips", timeline()),
          tcTask(
            "71000000-0000-4000-8000-000000000002",
            "Collect bank statements",
            timeline({ status: "rejected", approval: "rejected", approval_decided_by: MEERA, approval_decided_at: NOW, rejection_reason: "The client already sent these documents." }),
          ),
        ],
      },
    });
  });
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/dashboard/leads/${TC_LEAD}`, { waitUntil: "domcontentloaded" });

  const tasks = page.getByRole("list", { name: "Field tasks on this lead" });
  const pending = tasks.getByRole("listitem").filter({ hasText: "Collect salary slips" }).first();
  await expect(pending.getByText("Awaiting manager approval")).toBeVisible({ timeout: 60_000 });
  const rejected = tasks.getByRole("listitem").filter({ hasText: "Collect bank statements" }).first();
  // The status badge; the timeline's "Rejected" step stays folded until opened.
  await expect(rejected.getByText("Rejected", { exact: true }).filter({ visible: true })).toHaveCount(1);
  await expect(rejected.getByText("The client already sent these documents.")).toBeVisible();
  await rejected.getByText("Progress").click();
  await expect(rejected.getByRole("list", { name: "Field-work progress" })).toContainText("By Meera Rao (SA-0081)");
  await page.screenshot({ path: testInfo.outputPath("telecaller-field-work-1440.png"), fullPage: true });
});
