import { expect, test, type Page } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// Synthetic fixtures only. Client feedback round 6 S10b: the derived lead
// progress (Open, Under Process, Converted, Not Converted, …) shows as a badge
// on the Telecaller, Admin and Agent lists, filters the staff lists, and the
// "Needs review" marker appears for Admins only.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

const OPEN = "91000000-0000-4000-8000-000000000001";
const PROCESS = "91000000-0000-4000-8000-000000000002";
const LOST = "91000000-0000-4000-8000-000000000003";
const REVIEW = "91000000-0000-4000-8000-000000000004";

const rows = (page: Page) => page.locator("tbody tr");

function telecallerLead(id: string, name: string, progress: string) {
  return {
    id,
    lead_ref: `LD-0000050${id.slice(-1)}`,
    name,
    mobile: "+919876543210",
    business_line: "loans",
    status: "working",
    requirement: null,
    last_disposition: progress === "not_converted" ? "number_not_exist" : "connected",
    last_interest_level: null,
    next_follow_up_at: null,
    created_at: "2026-12-01T04:00:00Z",
    updated_at: "2026-12-14T08:45:00Z",
    latest_request: null,
    loan_statuses: [],
    referrer: null,
    facets: { loans: [], deals: [] },
    resubmit_count: 0,
    reassign_count: 0,
    officer: null,
    lead_progress: progress,
  };
}

test("telecaller leads show their progress and filter by it", async ({ page, baseURL }, testInfo) => {
  await mockMobileApi(page, "telecaller", "loans");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.route("**/api/v1/telecaller/leads", (route) =>
    route.fulfill({
      json: [
        telecallerLead(OPEN, "Open Lead", "open"),
        telecallerLead(PROCESS, "Process Lead", "under_process"),
        telecallerLead(LOST, "Lost Lead", "not_converted"),
      ],
    }),
  );
  await page.setViewportSize({ width: 1365, height: 900 });
  await page.goto("/dashboard/leads", { waitUntil: "domcontentloaded" });
  await expect(rows(page)).toHaveCount(3, { timeout: 60_000 });
  await expect(page.getByRole("columnheader", { name: "Progress" })).toBeVisible();
  await expect(rows(page).filter({ hasText: "Open Lead" }).getByTestId("lead-progress")).toHaveText("Open");
  await expect(rows(page).filter({ hasText: "Process Lead" }).getByTestId("lead-progress")).toHaveText(
    "Under Process",
  );
  await expect(rows(page).filter({ hasText: "Lost Lead" }).getByTestId("lead-progress")).toHaveText("Not Converted");
  // The new call outcome reads as words, not a key.
  await expect(rows(page).filter({ hasText: "Lost Lead" })).toContainText("Number does not exist");
  // Telecallers have no review filter.
  await page.getByRole("combobox", { name: "Filter by progress" }).click();
  await expect(page.getByRole("option", { name: "Needs review" })).toHaveCount(0);
  await page.getByRole("option", { name: "Not Converted", exact: true }).click();
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page).first()).toContainText("Lost Lead");
  await expect(page).toHaveURL(/[?&]progress=not_converted/);
  await page.screenshot({ path: testInfo.outputPath("telecaller-progress-filter-1365.png"), fullPage: true });

  // The filter survives a reload.
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(rows(page)).toHaveCount(1, { timeout: 60_000 });
  await expect(page.getByRole("combobox", { name: "Filter by progress" })).toContainText("Not Converted");
});

function adminLead(id: string, name: string, progress: string, needsReview = false) {
  return {
    id,
    lead_ref: `LD-0000060${id.slice(-1)}`,
    name,
    mobile: "+919876543210",
    business_line: "loans",
    status: "working",
    origin: "direct",
    assigned_telecaller_staff_profile_uuid: "93000000-0000-4000-8000-000000000001",
    assigned_telecaller_name: "Tara Caller",
    assigned_telecaller_staff_code: "TC-LN7K9TARA",
    created_at: "2026-12-01T04:00:00Z",
    updated_at: "2026-12-14T08:45:00Z",
    resubmit_count: 0,
    last_resubmitted_at: null,
    reassign_count: 0,
    last_reassigned_at: null,
    agent_expired_at: null,
    product_id: null,
    product_label: null,
    officer: null,
    lead_progress: progress,
    needs_review: needsReview,
  };
}

test("admin assignments show progress, flag leads that need review and filter on both", async (
  { page, baseURL },
  testInfo,
) => {
  await mockMobileApi(page, "admin", "loans");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const queries: URLSearchParams[] = [];
  await page.route("**/api/v1/admin/leads/assigned**", (route) => {
    queries.push(new URL(route.request().url()).searchParams);
    return route.fulfill({
      json: [
        adminLead(OPEN, "Open Lead", "open"),
        adminLead(REVIEW, "Review Lead", "converted", true),
        adminLead(LOST, "Lost Lead", "not_converted"),
      ],
    });
  });
  await page.route("**/api/v1/admin/employees**", (route) => route.fulfill({ json: [] }));
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/admin-leads", { waitUntil: "domcontentloaded" });
  await expect(rows(page)).toHaveCount(3, { timeout: 60_000 });

  const review = rows(page).filter({ hasText: "Review Lead" });
  await expect(review.getByTestId("lead-progress")).toHaveText("Converted");
  await expect(review.getByTestId("lead-needs-review")).toContainText("Needs review");
  await expect(rows(page).filter({ hasText: "Open Lead" }).getByTestId("lead-needs-review")).toHaveCount(0);

  await page.getByRole("combobox", { name: "Filter by progress" }).click();
  await page.getByRole("option", { name: "Needs review", exact: true }).click();
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page).first()).toContainText("Review Lead");
  await expect(page).toHaveURL(/[?&]progress=needs_review/);
  // Progress narrows the loaded page in the browser; it is not sent to the API.
  expect(queries.every((query) => !query.has("progress"))).toBe(true);
  await page.screenshot({ path: testInfo.outputPath("admin-progress-needs-review-1440.png"), fullPage: true });

  await page.getByRole("combobox", { name: "Filter by progress" }).click();
  await page.getByRole("option", { name: "Not Converted", exact: true }).click();
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page).first()).toContainText("Lost Lead");
});

test("agents see the progress label of their own leads and nothing more", async ({ page, baseURL }) => {
  await mockMobileApi(page, "agent");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.route("**/api/v1/agent/leads", (route) =>
    route.fulfill({
      json: [
        {
          id: PROCESS,
          lead_ref: "LD-00000702",
          name: "Asha Verma",
          mobile: "+919812345678",
          business_line: "loans",
          status: "working",
          requirement: null,
          registered: true,
          editable: false,
          resubmittable: false,
          resubmit_count: 0,
          last_resubmitted_at: null,
          reassign_count: 0,
          expires_at: "2027-01-01T00:00:00Z",
          expired_at: null,
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-10T00:00:00Z",
          eligibility: "eligible",
          facets: { loans: [], deals: [] },
          lead_progress: "under_process",
        },
      ],
    }),
  );
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/dashboard/leads", { waitUntil: "domcontentloaded" });
  const row = rows(page).filter({ hasText: "Asha Verma" });
  await expect(row.getByTestId("lead-progress")).toHaveText("Under Process", { timeout: 60_000 });
  await expect(page.getByTestId("lead-needs-review")).toHaveCount(0);
});

test("clients see the progress label on their own loan applications", async ({ page, baseURL }) => {
  const application = {
    id: "94000000-0000-4000-8000-000000000001",
    application_ref: "LN-00000801",
    loan_type: { id: "95000000-0000-4000-8000-000000000001", label: "Home Loan", category: "loan" },
    status: "sanctioned",
    status_reason: null,
    amount_requested: "500000.00",
    amount_sanctioned: null,
    interest_rate: null,
    processing_fee: null,
    fee_outcome: null,
    opened_at: "2026-12-01T09:00:00Z",
    closed_at: null,
    form_version: 1,
    form_schema_snapshot: null,
    form_answers: null,
    provider_offer_snapshot: null,
    lead_progress: "under_process",
  };
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "client");
  await page.route("**/api/v1/loans/applications", (route) =>
    route.fulfill({ json: { applications: [application] } }),
  );
  await page.route(`**/api/v1/loans/applications/${application.id}`, (route) => route.fulfill({ json: application }));
  await page.setViewportSize({ width: 390, height: 844 });
  // The Client home on the loans line lists their applications.
  await page.goto("/dashboard", { waitUntil: "domcontentloaded" });
  const badge = page.getByTestId("lead-progress");
  await expect(badge).toHaveText("Under Process", { timeout: 60_000 });
  // Clients get the label only: no staff explanation and no review marker.
  await expect(badge).not.toHaveAttribute("title");
  await expect(page.getByTestId("lead-needs-review")).toHaveCount(0);

  await page.goto(`/dashboard/loans/${application.id}`, { waitUntil: "domcontentloaded" });
  await expect(page.getByTestId("lead-progress")).toHaveText("Under Process", { timeout: 60_000 });
});
