import { expect, test } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

// Fictional fixtures only (round 5, item 1): a staff member asks for a salary
// advance on Payroll; an Account Manager approves it on the salary workspace.
test.setTimeout(120_000);
const NOW = "2026-12-12T06:00:00Z";
const REQUEST_ID = "50000000-0000-4000-8000-000000000201";
const STAFF_ID = "30000000-0000-4000-8000-000000000201";

const eligibility = {
  eligible: true,
  blocked_reason: null,
  message: "",
  business_line: "loans",
  limit_paise: 2_500_000,
  max_months: 12,
  paid_month: "2026-12-01",
  recovery_start_month: "2027-01-01",
};

const pending = {
  id: REQUEST_ID,
  staff_id: STAFF_ID,
  name: "Officer Demo",
  staff_code: "OF-0201",
  business_line: "loans",
  amount_paise: 1_000_000,
  months: 3,
  installment_paise: 333_334,
  installments: 3,
  limit_paise: 2_500_000,
  limit_now_paise: 2_500_000,
  reason: "Synthetic medical bill",
  status: "pending",
  created_at: NOW,
  mine: true,
  decided_by_name: "",
  decision_note: "",
  decided_at: null,
  cancelled_at: null,
  advance_id: null,
  paid_month: null,
  recovery_start_month: null,
};

test("a staff member requests an advance with a live deduction preview", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "employee");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const sent: unknown[] = [];
  const requests: unknown[] = [];
  await page.route("**/api/v1/finance/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    if (path === "/api/v1/finance/me/advance-requests/eligibility") {
      return route.fulfill({
        json: requests.length
          ? {
              ...eligibility,
              eligible: false,
              blocked_reason: "pending_request",
              message: "You already have an advance request waiting for a decision.",
            }
          : eligibility,
      });
    }
    if (path === "/api/v1/finance/me/advance-requests" && method === "POST") {
      const body = route.request().postDataJSON();
      sent.push(body);
      if (body.amount_paise > eligibility.limit_paise) {
        return route.fulfill({
          status: 422,
          json: {
            detail: [
              {
                loc: ["body", "amount_paise"],
                msg: "You can ask for at most one month's pay (₹25,000.00).",
                type: "value_error",
              },
            ],
          },
        });
      }
      requests.push(pending);
      return route.fulfill({ status: 201, json: pending });
    }
    if (path === "/api/v1/finance/me/advance-requests") return route.fulfill({ json: requests });
    return route.fulfill({ json: [] });
  });
  await page.goto("/dashboard/my-pay", { waitUntil: "domcontentloaded" });
  const panel = page.getByRole("region", { name: "Salary advance" });
  await expect(panel.getByText("You can request up to")).toContainText("₹25,000");
  await panel.getByLabel(/Amount/).fill("10000");
  await panel.getByLabel(/Pay back over/).selectOption("3");
  await expect(panel.getByText(/₹3,333.34 will be deducted from your salary each month/)).toBeVisible();
  await expect(panel.getByText(/starting January 2027/)).toBeVisible();
  await panel.getByLabel(/Reason/).fill("Synthetic medical bill");
  await panel.getByRole("button", { name: "Request advance" }).click();
  await expect(panel.getByRole("status").first()).toContainText("Request sent");
  expect(sent).toEqual([{ amount_paise: 1_000_000, months: 3, reason: "Synthetic medical bill" }]);
  await expect(panel.getByText("Waiting for a decision", { exact: true })).toBeVisible();
  await expect(panel.getByRole("note")).toContainText("already have an advance request");
  await expect(panel.getByRole("button", { name: "Request advance" })).toBeDisabled();
  await expect(panel.getByRole("button", { name: "Withdraw request" })).toBeVisible();
});

test("an Account Manager approves an advance request into the next open payroll", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const decisions: unknown[] = [];
  const queued = { ...pending, mine: false };
  await page.route("**/api/v1/attendance/months/**", (route) =>
    route.fulfill({
      json: { month: "2026-11-01", can_close: false, totals: [], revisions: [] },
    }),
  );
  await page.route("**/api/v1/finance/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === `/api/v1/finance/advance-requests/${REQUEST_ID}/decision`) {
      decisions.push(route.request().postDataJSON());
      return route.fulfill({
        json: {
          ...queued,
          status: "approved",
          decided_by_name: "Mobile Reviewer",
          decided_at: NOW,
          advance_id: "60000000-0000-4000-8000-000000000201",
          paid_month: "2027-01-01",
          recovery_start_month: "2027-02-01",
        },
      });
    }
    if (path === "/api/v1/finance/advance-requests") {
      return route.fulfill({
        json: decisions.length
          ? [{ ...queued, status: "approved", decided_by_name: "Mobile Reviewer", paid_month: "2027-01-01" }]
          : [queued],
      });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Prepare salaries" }).click();
  const queue = page.getByRole("region", { name: "Advance requests" });
  await expect(queue.getByText("₹10,000 over 3 months · ₹3,333.34 a month")).toBeVisible();
  await expect(queue.getByText("Synthetic medical bill")).toBeVisible();
  await expect(queue.getByText(/Limit when asked ₹25,000/)).toBeVisible();
  await expect(queue.getByRole("button", { name: "Reject" })).toBeDisabled();
  await queue.getByRole("button", { name: "Approve" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Approve advance" }).click();
  await expect(queue.getByRole("status")).toContainText(
    "Approved. Paid with the January 2027 payroll; recovery starts February 2027.",
  );
  expect(decisions).toEqual([{ approve: true, note: "" }]);
  await expect(queue.getByText(/Decided and withdrawn \(1\)/)).toBeVisible();
});
