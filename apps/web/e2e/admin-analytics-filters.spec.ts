import { expect, test, type Page } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// Synthetic fixtures only. Admin Analytics: calendar date range plus the
// per-report filters, all carried to the API and to the exports.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

const summary = { total_count: 12, converted_count: 3 };
const PERSONAL_LOAN = "72000000-0000-4000-8000-000000000001";
const HOME_LOAN = "72000000-0000-4000-8000-000000000002";

/** Opens a multi-value filter and ticks each named option, then closes it. */
async function pick(page: Page, filter: string, ...options: string[]) {
  await page.getByRole("button", { name: new RegExp(`^${filter}`) }).click();
  for (const option of options) await page.getByRole("checkbox", { name: option, exact: true }).click();
  await page.keyboard.press("Escape");
}

async function mockReports(page: Page, { tableTotal = 1 }: { tableTotal?: number } = {}) {
  await mockMobileApi(page, "admin");
  const requests: URL[] = [];
  await page.route("**/api/v1/admin/reports/**", async (route) => {
    const url = new URL(route.request().url());
    requests.push(url);
    const path = url.pathname;
    if (path.endsWith("/telecallers")) {
      return route.fulfill({
        json: [{ staff_profile_uuid: "71000000-0000-4000-8000-000000000001", staff_code: "TC-0001", name: "Ravi Kumar", business_line: "loans" }],
      });
    }
    if (path.endsWith("/agents")) {
      return route.fulfill({
        json: {
          rows: [],
          total: 0,
          summary: { agent_count: 0, leads_total: 0, leads_converted: 0, loans_total: 0, loans_converted: 0, deals_total: 0, deals_converted: 0 },
          team_summaries: [],
        },
      });
    }
    // business_line=both is what the API rejects; fail loudly if it is ever sent.
    if (url.searchParams.get("business_line") === "both") {
      return route.fulfill({ status: 422, json: { detail: "business_line must be loans or real_estate" } });
    }
    return route.fulfill({
      json: {
        rows: [{ bucket_start: "2026-11-10T00:00:00+05:30", business_line: "loans", total: 12, converted: 3 }],
        total: url.searchParams.get("limit") === "25" ? tableTotal : 1,
        summary,
      },
    });
  });
  await page.route("**/api/v1/admin/loan-types", (route) =>
    route.fulfill({
      json: {
        loan_types: [
          { id: PERSONAL_LOAN, label: "Personal loan", category: "loan" },
          { id: HOME_LOAN, label: "Home loan", category: "loan" },
          { id: "72000000-0000-4000-8000-000000000003", label: "Gold loan", category: "loan" },
        ],
      },
    }),
  );
  await page.route("**/api/v1/admin/banks", (route) => route.fulfill({ json: { banks: [] } }));
  return requests;
}

const leadsRequests = (requests: URL[]) => requests.filter((url) => url.pathname.endsWith("/reports/leads"));

test("admin analytics filters by calendar range and lead filters", async ({ page, baseURL }, testInfo) => {
  const requests = await mockReports(page);
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/analytics", { waitUntil: "domcontentloaded" });

  await expect(page.getByRole("button", { name: /^Date range:/ })).toBeVisible();
  // The native date inputs and the old preset buttons are gone.
  await expect(page.getByLabel("Report from date")).toHaveCount(0);

  await page.getByRole("button", { name: /^Date range:/ }).click();
  await page.getByRole("group", { name: "Quick ranges" }).getByRole("button", { name: "Last month" }).click();
  await expect.poll(() => leadsRequests(requests).some((url) => url.searchParams.get("date_from")?.endsWith("-01"))).toBe(true);

  await page.getByRole("button", { name: "More filters" }).click();
  await pick(page, "Filter by lead source", "Referred by client");
  await expect.poll(() => leadsRequests(requests).at(-1)?.searchParams.get("lead_source")).toBe("client");

  await pick(page, "Filter by telecaller", "Ravi Kumar (TC-0001)");
  await expect
    .poll(() => leadsRequests(requests).at(-1)?.searchParams.get("telecaller_profile_uuid"))
    .toBe("71000000-0000-4000-8000-000000000001");

  await pick(page, "Filter by call status", "Busy");
  await expect.poll(() => leadsRequests(requests).at(-1)?.searchParams.get("call_status")).toBe("busy");
  await page.screenshot({ path: testInfo.outputPath("admin-analytics-filters.png"), fullPage: true });
});

test("every report tab has charts read from the whole filtered period", async ({ page, baseURL }, testInfo) => {
  const requests = await mockReports(page);
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/analytics", { waitUntil: "domcontentloaded" });

  // Leads: the stacked per-week chart and the conversion-rate line chart.
  await expect(page.getByRole("heading", { name: "Leads per week" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Conversion rate" })).toBeVisible();
  await expect(page.locator(".recharts-surface")).toHaveCount(2);
  // The chart read is separate from the 25-row table page: first 500 rows, oldest first.
  await expect
    .poll(() =>
      leadsRequests(requests).some(
        (url) =>
          url.searchParams.get("limit") === "500" &&
          url.searchParams.get("offset") === "0" &&
          url.searchParams.get("sort_by") === "bucket_start" &&
          url.searchParams.get("sort_dir") === "asc",
      ),
    )
    .toBe(true);
  expect(leadsRequests(requests).some((url) => url.searchParams.get("limit") === "25")).toBe(true);

  // Each chart has a table view; the conversion table shows 3 of 12 as 25%.
  await page.getByText("Show as table").nth(1).click();
  await expect(page.getByRole("table", { name: "Conversion rate" })).toContainText("25%");
  await page.screenshot({ path: testInfo.outputPath("admin-analytics-charts.png"), fullPage: true });

  // Agents: top agents and leads by line, with empty states when nothing matched.
  await page.getByRole("tab", { name: "Agents" }).click();
  await expect(page.getByRole("heading", { name: "Top 10 agents by leads" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Leads by department" })).toBeVisible();
  await expect
    .poll(() =>
      requests.some(
        (url) =>
          url.pathname.endsWith("/reports/agents") &&
          url.searchParams.get("sort_by") === "leads_total" &&
          url.searchParams.get("limit") === "10",
      ),
    )
    .toBe(true);
  await expect(
    page.getByRole("tabpanel", { name: "Agents" }).getByText("No activity in this date range.").first(),
  ).toBeVisible();
});

test("charts fit a 360px phone", async ({ page, baseURL }) => {
  await mockReports(page);
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/dashboard/analytics", { waitUntil: "domcontentloaded" });
  await expect(page.locator(".recharts-surface").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});

test("deals tab offers property filters", async ({ page, baseURL }) => {
  const requests = await mockReports(page);
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/analytics", { waitUntil: "domcontentloaded" });

  await page.getByRole("tab", { name: "Real Estate" }).click();
  await page.getByRole("button", { name: "More filters" }).click();
  await pick(page, "Filter by property category", "Villas");
  await page.getByRole("textbox", { name: "Property city" }).fill("Hyderabad");
  await expect
    .poll(() => {
      const last = requests.filter((url) => url.pathname.endsWith("/reports/deals")).at(-1);
      return last ? `${last.searchParams.get("property_category")}|${last.searchParams.get("property_city")}` : "";
    })
    .toBe("villas|Hyderabad");
});

const tableRequests = (requests: URL[], kind: string) =>
  requests.filter((url) => url.pathname.endsWith(`/reports/${kind}`) && url.searchParams.get("limit") === "25");

test("the department filter offers All, Loans and Real Estate and never sends both", async ({ page, baseURL }) => {
  const requests = await mockReports(page);
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/analytics", { waitUntil: "domcontentloaded" });

  await page.getByRole("combobox", { name: "Filter by department" }).click();
  await expect(page.getByRole("option")).toHaveText(["All", "Loans", "Real Estate"]);
  await page.getByRole("option", { name: "Real Estate" }).click();
  await expect.poll(() => tableRequests(requests, "leads").at(-1)?.searchParams.get("business_line")).toBe("real_estate");

  await page.getByRole("combobox", { name: "Filter by department" }).click();
  await page.getByRole("option", { name: "All" }).click();
  // Back to every department: the department leaves the URL and the first
  // (unfiltered) read is shown again from what the page already holds.
  await expect.poll(() => new URL(page.url()).searchParams.has("leads.line")).toBe(false);
  await expect(page.getByRole("combobox", { name: "Filter by department" })).toHaveText("Department");
  expect(tableRequests(requests, "leads").some((url) => !url.searchParams.has("business_line"))).toBe(true);
  await expect(page.getByText(/Couldn.t load/)).toHaveCount(0);
  expect(requests.some((url) => url.searchParams.get("business_line") === "both")).toBe(false);

  // An old link carrying "both" reads as every department.
  await page.goto("/dashboard/analytics?leads.line=both", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { name: "Leads per week" })).toBeVisible();
  expect(requests.some((url) => url.searchParams.get("business_line") === "both")).toBe(false);
});

test("each report tab keeps its filters, sort and page across tab switches, reloads and Back", async ({
  page,
  baseURL,
}) => {
  const requests = await mockReports(page, { tableTotal: 60 });
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/analytics", { waitUntil: "domcontentloaded" });
  const leadsPanel = page.getByRole("tabpanel", { name: "Leads" });

  // Leads: Loans only, lead source Client, sorted by Converted, page 2.
  await leadsPanel.getByRole("combobox", { name: "Filter by department" }).click();
  await page.getByRole("option", { name: "Loans" }).click();
  await leadsPanel.getByRole("button", { name: "More filters" }).click();
  await pick(page, "Filter by lead source", "Referred by client");
  await page.getByRole("dialog", { name: "More filters" }).getByRole("button", { name: "Done" }).click();
  await leadsPanel.getByRole("button", { name: "Converted", exact: true }).click();
  await leadsPanel.getByRole("button", { name: "Next" }).click();
  await expect(leadsPanel.getByText("Showing 26-26 of 60")).toBeVisible();
  await expect.poll(() => new URL(page.url()).searchParams.get("leads.page")).toBe("2");
  const leadsUrl = new URL(page.url());
  expect(leadsUrl.searchParams.get("leads.line")).toBe("loans");
  expect(leadsUrl.searchParams.get("leads.source")).toBe("client");
  expect(leadsUrl.searchParams.get("leads.sort")).toBe("converted");
  const leadsReads = tableRequests(requests, "leads").length;

  // Loans: a different department of its own.
  await page.getByRole("tab", { name: "Loans" }).click();
  const loansPanel = page.getByRole("tabpanel", { name: "Loans" });
  await loansPanel.getByRole("combobox", { name: "Filter by department" }).click();
  await page.getByRole("option", { name: "Real Estate" }).click();
  await expect.poll(() => tableRequests(requests, "loans").at(-1)?.searchParams.get("business_line")).toBe("real_estate");
  await expect.poll(() => new URL(page.url()).searchParams.get("tab")).toBe("loans");

  // Back to Leads: everything as it was, shown from what was already read.
  await page.getByRole("tab", { name: "Leads" }).click();
  await expect(leadsPanel.getByRole("combobox", { name: "Filter by department" })).toHaveText("Loans");
  await expect(leadsPanel.getByText("Showing 26-26 of 60")).toBeVisible();
  await expect(leadsPanel.getByRole("button", { name: "More filters (1)" })).toBeVisible();
  expect(tableRequests(requests, "leads").length).toBe(leadsReads);
  const last = tableRequests(requests, "leads").at(-1)!;
  expect([last.searchParams.get("business_line"), last.searchParams.get("lead_source")]).toEqual(["loans", "client"]);
  expect([last.searchParams.get("sort_by"), last.searchParams.get("offset")]).toEqual(["converted", "25"]);

  // Reload: the tab and both tabs' filters come back from the URL.
  await page.getByRole("tab", { name: "Loans" }).click();
  await expect.poll(() => new URL(page.url()).searchParams.get("tab")).toBe("loans");
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByRole("tab", { name: "Loans" })).toHaveAttribute("aria-selected", "true");
  await expect(loansPanel.getByRole("combobox", { name: "Filter by department" })).toHaveText("Real Estate");
  await page.getByRole("tab", { name: "Leads" }).click();
  await expect(leadsPanel.getByRole("combobox", { name: "Filter by department" })).toHaveText("Loans");
  await expect(leadsPanel.getByText("Showing 26-26 of 60")).toBeVisible();

  // Back from another page restores the same view.
  const analyticsUrl = page.url();
  await page.goto("/dashboard", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("status", { name: "Loading your workspace" })).toHaveCount(0, { timeout: 60_000 });
  await page.goBack({ waitUntil: "domcontentloaded" });
  await expect.poll(() => page.url()).toBe(analyticsUrl);
  await expect(leadsPanel.getByRole("combobox", { name: "Filter by department" })).toHaveText("Loans");
  await expect(leadsPanel.getByText("Showing 26-26 of 60")).toBeVisible();
});

const loansTable = (requests: URL[]) => tableRequests(requests, "loans");

test("several products and loan statuses at once go to the API as repeated parameters", async ({
  page,
  baseURL,
}, testInfo) => {
  const requests = await mockReports(page);
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/analytics?tab=loans", { waitUntil: "domcontentloaded" });
  const loansPanel = page.getByRole("tabpanel", { name: "Loans" });

  // Loan status stays in the first row: Disbursed and Approved (sanctioned).
  await loansPanel.getByRole("button", { name: /^Filter by loan status/ }).click();
  await page.getByRole("checkbox", { name: "Disbursed", exact: true }).click();
  await page.getByRole("checkbox", { name: "Approved", exact: true }).click();
  await page.keyboard.press("Escape");
  await expect(loansPanel.getByRole("button", { name: "Filter by loan status: 2 selected" })).toBeVisible();

  // Products sit behind More filters: Personal loan and Home loan.
  await loansPanel.getByRole("button", { name: "More filters" }).click();
  await pick(page, "Filter by product", "Personal loan", "Home loan");
  await expect
    .poll(() => {
      const last = loansTable(requests).at(-1);
      return last ? [last.searchParams.getAll("loan_type_id"), last.searchParams.getAll("loan_status")] : [];
    })
    .toEqual([
      [PERSONAL_LOAN, HOME_LOAN],
      ["disbursed", "sanctioned"],
    ]);
  const url = new URL(page.url());
  expect(url.searchParams.get("loans.product")).toBe(`${PERSONAL_LOAN},${HOME_LOAN}`);
  expect(url.searchParams.get("loans.loan")).toBe("disbursed,sanctioned");
  await page.getByRole("dialog", { name: "More filters" }).getByRole("button", { name: "Done" }).click();

  // One chip per field names the first value and counts the rest; removing it clears the field.
  const chip = loansPanel.getByText("Product: Personal loan +1");
  await expect(chip).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("admin-analytics-multi-filters.png"), fullPage: true });
  await loansPanel.getByRole("button", { name: "Remove filter Product: Personal loan +1" }).click();
  // The statuses-only view was read before, so the page cache shows it without a new request.
  await expect.poll(() => new URL(page.url()).searchParams.has("loans.product")).toBe(false);
  expect(new URL(page.url()).searchParams.get("loans.loan")).toBe("disbursed,sanctioned");
  await expect(chip).toHaveCount(0);
  await expect(loansPanel.getByRole("button", { name: "More filters", exact: true })).toBeVisible();

  // The exports carry the same repeated parameters.
  const exportRequest = page.waitForRequest((request) => request.url().includes("/reports/loans/export"));
  await loansPanel.getByRole("button", { name: "Export CSV" }).click();
  const exported = new URL((await exportRequest).url());
  expect(exported.searchParams.getAll("loan_status")).toEqual(["disbursed", "sanctioned"]);
});

test("the multi-select works by keyboard and fits a 390px phone", async ({ page, baseURL }) => {
  const requests = await mockReports(page);
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/dashboard/analytics?tab=loans&loans.loan=disbursed", { waitUntil: "domcontentloaded" });
  const loansPanel = page.getByRole("tabpanel", { name: "Loans" });

  // An old single-value link still applies.
  const trigger = loansPanel.getByRole("button", { name: "Filter by loan status: Disbursed" });
  await expect(trigger).toBeVisible();
  await expect.poll(() => loansTable(requests).at(-1)?.searchParams.getAll("loan_status")).toEqual(["disbursed"]);

  await trigger.focus();
  await page.keyboard.press("Enter");
  const approved = page.getByRole("checkbox", { name: "Approved", exact: true });
  await expect(approved).toBeVisible();
  await approved.focus();
  await page.keyboard.press("Space");
  await expect(approved).toBeChecked();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.keyboard.press("Escape");
  await expect(trigger.or(loansPanel.getByRole("button", { name: "Filter by loan status: 2 selected" }))).toBeFocused();
  await expect.poll(() => loansTable(requests).at(-1)?.searchParams.getAll("loan_status")).toEqual(["disbursed", "sanctioned"]);
});
