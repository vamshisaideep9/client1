import { expect, test } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// Synthetic fixtures only. Client feedback round 5 (item 11): a closed lead is
// final for the Admin too. Its details open read-only, with no correction
// reason or Save, and nothing is sent.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

const LEAD = "94000000-0000-4000-8000-000000000001";

test("an Admin sees a closed lead's details read-only", async ({ page, baseURL }, testInfo) => {
  await mockMobileApi(page, "admin", "loans");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.route("**/api/v1/admin/leads/assigned**", (route) => route.fulfill({ json: [] }));
  const writes: string[] = [];
  await page.route(`**/api/v1/admin/leads/${LEAD}/details`, (route) => {
    if (route.request().method() !== "GET") {
      writes.push(route.request().method());
      return route.fulfill({ status: 409, json: { detail: "This lead is closed." } });
    }
    return route.fulfill({
      json: {
        id: LEAD,
        lead_ref: "LD-00000901",
        business_line: "loans",
        status: "closed",
        name: "Closed Lead",
        requirement: { notes: "Client finished with us." },
        field_owners: {},
        editable_fields: [],
        updated_at: "2026-12-10T08:00:00Z",
        requests: [],
        chat_inquiries: [],
      },
    });
  });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/dashboard/admin-leads?lead=${LEAD}`, { waitUntil: "domcontentloaded" });

  const dialog = page.getByRole("dialog", { name: "Lead details" });
  await expect(dialog).toBeVisible({ timeout: 60_000 });
  await expect(dialog.getByTestId("lead-closed-notice")).toHaveText(
    "This lead is closed. It can't be changed or reopened.",
  );
  await expect(dialog.getByRole("textbox", { name: "Lead name" })).toHaveAttribute("readonly", "");
  await expect(dialog.getByRole("textbox", { name: "Journey notes" })).toHaveAttribute("readonly", "");
  await expect(dialog.getByLabel(/Correction reason/)).toHaveCount(0);
  await expect(dialog.getByRole("button", { name: "Save correction" })).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("admin-closed-lead-1440.png") });
  expect(writes).toEqual([]);
});
