import { expect, test } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

test.setTimeout(120_000);

test("Main Admin reviews a departmental grant on a phone", async ({ page, context, baseURL }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await context.addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "admin");
  const url = "**/api/v1/admin/hierarchy";
  const admin = {
    id: "00000000-0000-4000-a000-000000000022",
    name: "Branch Admin",
    active: true,
    grants: [],
    reviewed: false,
    version: 1,
  };
  await page.route(url, (route) =>
    route.fulfill({
      json: {
        main_id: "00000000-0000-4000-a000-000000000011",
        is_main: true,
        managed: false,
        enforced: false,
        admins: [admin],
        roster: [],
        powers: [],
        catalogue: [
          { action: "reports.view", label: "View reports", scopes: ["loans", "real_estate"] },
        ],
      },
    }),
  );
  await page.route(url + "/admins/*/grants", (route) => route.fulfill({ status: 204 }));
  await page.goto("/dashboard/users");
  await page.getByLabel("Reporting to").selectOption(admin.id);
  await page.getByRole("checkbox", { name: "Loans", exact: true }).check();
  await expect(page.getByText("Grant View reports · Loans")).toBeVisible();
  const saved = page.waitForRequest(
    (req) => req.url().endsWith(admin.id + "/grants") && req.method() === "PUT",
  );
  await page.getByRole("button", { name: "Save reviewed powers" }).click();
  expect((await saved).postDataJSON()).toEqual({
    expected_version: 1,
    grants: [{ action: "reports.view", scope: "loans" }],
  });
});
