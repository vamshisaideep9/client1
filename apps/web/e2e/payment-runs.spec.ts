import { expect, test } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

for (const month of ["2026-09", "2026-10"]) {
  test(`review and save a fee cashback for ${month}`, async ({ page, baseURL }) => {
    if (month === "2026-09") await page.setViewportSize({ width: 390, height: 844 });
    await mockMobileApi(page, "admin");
    await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
    const run = {
      id: "cashback-draft",
      month: month + "-01",
      category: "cashback",
      business_line: "loans",
      mine: true,
      state: "draft",
      version: 1,
      owner_name: "Test Admin",
      count: 1,
      total_paise: 10000,
    };
    const ready = { key: "cashback:ready", name: "Ready Client", amount_paise: 10000, issue: "" };
    const changed = {
      ...ready, key: "cashback:changed", name: "Changed Client", issue: "Verify a payment destination.",
    };
    const blocked = {
      ...ready, key: "cashback:held", name: "Held Client", issue: "Reserved by payment run other.",
    };
    await page.route("**/api/v1/finance/managers?**", (route) => route.fulfill({ json: [] }));
    await page.route("**/api/v1/finance/runs**", async (route) => {
      const request = route.request();
      if (request.url().endsWith("/eligible"))
        return route.fulfill({ json: [ready, blocked, changed] });
      if (request.method() === "GET") return route.fulfill({ json: [] });
      if (request.method() === "PUT") {
        expect(request.postDataJSON().rows).toEqual([{ key: ready.key, reason: "" }]);
        return route.fulfill({ json: { run: { ...run, version: 2 }, items: [ready], history: [] } });
      }
      expect(request.postDataJSON()).toMatchObject({ category: "cashback", month: run.month });
      return route.fulfill({ json: { run, items: [{ ...changed, issue: "" }], history: [] } });
    });
    await page.goto("/dashboard/payment-runs");
    await page.getByRole("button", { name: "Prepare other payments" }).click();
    await page.getByLabel("What are you paying?").selectOption("cashback");
    await page.getByLabel("Payment month").fill(month);
    await page.getByRole("button", { name: "Review payments" }).click();
    const stale = page.getByRole("checkbox", { name: "Include Changed Client" });
    const changedRow = page.getByRole("listitem").filter({ has: stale });
    const destinationReason = /Blocked — The recipient has no verified payment destination/;
    await expect(changedRow.getByText(destinationReason)).toBeVisible();
    await expect(stale).toHaveAccessibleDescription(destinationReason);
    await expect(stale).toBeChecked();
    await expect(page.getByRole("button", { name: "Save reviewed selection" })).toBeDisabled();
    await stale.uncheck();
    await expect(stale).toBeDisabled();
    const checkbox = page.getByRole("checkbox", { name: "Include Ready Client" });
    await checkbox.check();
    await checkbox.uncheck();
    await checkbox.focus();
    await page.keyboard.press("Space");
    await expect(checkbox).toBeChecked();
    const held = page.getByRole("checkbox", { name: "Include Held Client" });
    await expect(held).toBeDisabled();
    const heldRow = page.getByRole("listitem").filter({ has: held });
    await expect(heldRow.getByText("Blocked — " + blocked.issue)).toBeVisible();
    await expect(held).toHaveAccessibleDescription("Blocked — " + blocked.issue);
    await expect(page.getByRole("listitem").filter({ has: checkbox }).getByText("Blocked")).toHaveCount(0);
    await page.getByRole("button", { name: "Save reviewed selection" }).click();
    await expect(page.getByRole("button", { name: "Send for approval" })).toBeEnabled();
    if (month === "2026-09") await page.goBack();
    else await page.getByRole("button", { name: "Back to prepare other payments" }).click();
    await expect(page.getByLabel("What are you paying?")).toHaveValue("cashback");
    await expect(page.getByLabel("Payment month")).toHaveValue(month);
  });
}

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
    recipient_count: 1,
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
  await expect(page.getByText(/1 recipient ·/)).toBeVisible();
  const help = page.getByRole("button", { name: "About payment approvals" });
  await help.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: "About payment approvals" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(help).toBeFocused();
  await page.getByRole("button", { name: "Review", exact: true }).click();
  await expect(page.getByText(/Assigned preparer: Demo Manager Two/)).toBeVisible();
  await expect(page.getByText(reason)).toBeVisible();
  await expect(page.getByRole("button", { name: /Approve and release/ })).toBeDisabled();
  await expect(page.getByText("Demo Agent")).toBeVisible();
  await expect(page.getByText("Run history")).toHaveCount(0);
});

test("mobile payments home opens both preparation forms and offers no practice transfers", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.route("**/api/v1/finance/runs**", (route) => route.fulfill({ json: [] }));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("button", { name: "Open menu" })).toBeVisible();
  await expect(page.locator("header").getByRole("button", { name: "Open menu" })).toHaveCount(0);
  await page.getByRole("button", { name: "Prepare salaries" }).click();
  await expect(page.getByLabel("Completed attendance month")).toBeVisible();
  await page.getByRole("button", { name: "Back to payments" }).click();
  await page.getByRole("button", { name: "Prepare other payments" }).click();
  await expect(page.getByLabel("What are you paying?")).toBeVisible();
  await page.getByRole("button", { name: "Back to payments" }).click();
  await expect(page.getByRole("button", { name: "Earnings statements" })).toBeVisible();
  await expect(page.getByRole("button", { name: /practice a transfer/i })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
});
