import { expect, test } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

test("a handed-off run shows the owner and prevents its original preparer from releasing it", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const run = {
    id: "run-demo",
    month: "2026-10-01",
    category: "commission",
    business_line: "loans",
    supplemental: false,
    owner_name: "Demo Manager Two",
    owner_id: "manager-two",
    mine: false,
    state: "submitted",
    version: 4,
    count: 1,
    total_paise: 205000,
    updated_at: "2026-11-01T09:00:00Z",
  };
  const reason = "Another Admin must release this run because you helped prepare it.";
  await page.route("**/api/v1/finance/runs**", (route) =>
    route.fulfill({
      json: new URL(route.request().url()).pathname.endsWith("/run-demo")
        ? {
            run,
            demo: true,
            approval_blocked_reason: reason,
            items: [
              {
                key: "commission:demo",
                recipient_id: "agent",
                name: "Demo Agent",
                destination: "Bank ending 4321",
                amount_paise: 205000,
              },
            ],
            history: [
              {
                action: "Reassigned",
                actor_name: "Demo Admin",
                actor: "admin",
                at: "2026-11-01T09:00:00Z",
                note: "Coverage",
              },
            ],
          }
        : new URL(route.request().url()).searchParams.get("payroll") === "true"
          ? []
          : [run],
    }),
  );
  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Review", exact: true }).click();
  await expect(page.getByText(/Owner: Demo Manager Two/)).toBeVisible();
  await expect(page.getByText(reason)).toBeVisible();
  await expect(page.getByRole("button", { name: /Approve and release/ })).toBeDisabled();
  await expect(page.getByText("Demo Agent")).toBeVisible();
  await expect(page.getByText("Run history")).toBeVisible();
});

test("mobile transfer demo supports mixed outcomes and a retry", async ({ page, baseURL }) => {
  await mockMobileApi(page, "admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.route("**/api/v1/finance/runs**", (route) => route.fulfill({ json: [] }));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Prepare salaries" }).click();
  await expect(page.getByLabel("Completed attendance month")).toBeVisible();
  await page.getByRole("button", { name: "Back to payments" }).click();
  await page.getByRole("button", { name: "Prepare other payments" }).click();
  await expect(page.getByLabel("What are you paying?")).toBeVisible();
  await page.getByRole("button", { name: "Back to payments" }).click();
  await page.getByText("Help", { exact: true }).last().click();
  await page.getByRole("button", { name: "Practice a transfer" }).click();
  await page.getByRole("button", { name: "Submit demo batch" }).click();
  await expect(page.getByText("Independent Admin", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Approve demo release" }).click();
  const first = page.getByRole("listitem").filter({ hasText: "Demo Officer" });
  const second = page.getByRole("listitem").filter({ hasText: "Demo Telecaller" });
  await first.getByRole("button", { name: "Simulate settlement" }).click();
  await second.getByRole("button", { name: "Simulate failure" }).click();
  await expect(first.getByText(/Demo receipt DEMO-01/)).toBeVisible();
  await second.getByRole("button", { name: "Retry demo transfer" }).click();
  await expect(second.getByText("Processing", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
});
