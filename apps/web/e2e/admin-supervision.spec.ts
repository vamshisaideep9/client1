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


test("a Real Estate export grant exposes only its departmental export", async ({ page, context, baseURL }) => {
  await context.addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "admin", "real_estate", [{ action: "reports.export", scope: "real_estate" }]);
  const reads: string[] = [];
  page.on("request", req => {
    const path = new URL(req.url()).pathname;
    if (/\/reports\/(leads|loans|deals|agents)$/.test(path)) reads.push(path);
  });
  await page.route("**/reports/leads/export?**", route =>
    route.fulfill({ contentType: "text/csv", body: "department,total\nreal_estate,0\n" }),
  );
  await page.goto("/dashboard/analytics");
  await expect(page.getByRole("tab", { name: "Real Estate", exact: true })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Loans", exact: true })).toHaveCount(0);
  await expect(page.getByRole("tab", { name: "Attendance", exact: true })).toHaveCount(0);
  const download = page.waitForRequest(req => new URL(req.url()).pathname.endsWith("/reports/leads/export"));
  await page.getByRole("button", { name: "Export CSV" }).click();
  expect(new URL((await download).url()).searchParams.get("business_line")).toBe("real_estate");
  expect(reads).toEqual([]);
});

test("an additional Admin sees their position with IDs on Users & staff", async ({ page, context, baseURL }) => {
  await context.addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "admin", "loans", []);
  // Fictional people and codes only.
  await page.route("**/api/v1/finance/me/hierarchy", (route) =>
    route.fulfill({
      json: {
        me: { name: "Demo Branch Admin", role_label: "Admin", designation: null, code: "DEMO-ADM-2" },
        departments: [{
          department: null,
          team: null,
          chain: [{ relation: "Main Admin", name: "Demo Founder", role_label: "Main Admin", designation: null, code: "DEMO-MAIN-1" }],
          teams: [],
          agents: [],
        }],
        sub_admins: [{ name: "Demo Manager", code: "DEMO-SUB-3", designation: null, assignments: ["team_manager"] }],
      },
    }),
  );
  await page.goto("/dashboard/users");
  const position = page.locator("section").filter({
    has: page.getByRole("heading", { name: "Your position", exact: true }),
  });
  await expect(position.getByRole("list", { name: "Reporting chain, from the top" }).getByRole("listitem"))
    .toHaveText([/Main Admin.*Demo Founder.*DEMO-MAIN-1/, /You.*Demo Branch Admin.*DEMO-ADM-2/]);
  await expect(position.getByRole("list", { name: "Sub Admins reporting to you" }))
    .toContainText(/Demo Manager.*DEMO-SUB-3.*Team Manager/);
});
