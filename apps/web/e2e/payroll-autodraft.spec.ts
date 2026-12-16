import { expect, test } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

// Fictional data only (CS-032): closing attendance prepares an unowned payroll draft
// that the first manager claims through the existing claim flow.
test("closing attendance prepares a payroll draft that a manager claims", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  let closed = false;
  let claimed = false;
  const monthState = () => ({
    month: "2026-11-01",
    can_close: !closed,
    close_blocker: null,
    totals: [],
    revisions: closed
      ? [{ version: 1, closed_at: "2026-12-01T06:00:00Z", reopened_at: null, totals: [] }]
      : [],
  });
  const run = () => ({
    id: "run-generated",
    month: "2026-11-01",
    category: "salary",
    business_line: "loans",
    supplemental: false,
    owner_id: claimed ? "admin" : null,
    owner_name: claimed ? "Demo Admin" : "Unassigned",
    generated: true,
    mine: claimed,
    state: "draft",
    version: claimed ? 2 : 1,
    count: 1,
    total_paise: 2_000_000,
    updated_at: "2026-12-01T06:00:00Z",
  });
  await page.route("**/api/v1/attendance/months/**", (route) => {
    if (route.request().method() === "POST") closed = true;
    return route.fulfill({ json: monthState() });
  });
  await page.route("**/api/v1/finance/managers**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/finance/runs**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (request.method() === "POST" && path.endsWith("/runs")) {
      claimed = true;
      return route.fulfill({
        json: {
          run: run(),
          items: [],
          history: [
            { action: "Generated", actor: null, actor_name: "System", at: "2026-12-01T06:00:00Z" },
            {
              action: "Claimed",
              actor: "admin",
              actor_name: "Demo Admin",
              at: "2026-12-01T07:00:00Z",
            },
          ],
        },
      });
    }
    if (path.endsWith("/eligible")) return route.fulfill({ json: [] });
    return route.fulfill({ json: closed ? [run()] : [] });
  });

  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Prepare salaries" }).click();
  const month = page.getByRole("region", { name: /Attendance for/ });
  await expect(month.getByText("Open", { exact: true })).toBeVisible();
  await month.getByLabel("Reason for closing").fill("Checked every department");
  await month.getByRole("button", { name: "Close attendance month" }).click();
  await expect(month.getByRole("status")).toContainText("Payroll drafts are prepared");
  await expect(month.getByText("Closed (revision 1)")).toBeVisible();
  // Upstream #425: generated drafts are listed on the payments home.
  await page.getByRole("button", { name: "Back to payments" }).click();
  await expect(page.getByText(/Generated draft awaiting a manager/).first()).toBeVisible();
  await page.getByRole("button", { name: "Claim draft" }).first().click();
  await expect(page.getByText(/Assigned preparer: Demo Admin/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Run history" })).toHaveCount(0);
});
