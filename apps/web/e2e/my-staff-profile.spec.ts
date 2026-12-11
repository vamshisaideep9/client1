import { expect, test, type Page } from "@playwright/test";
import type { components } from "@contracts/generated/schema";
import { mockMobileApi } from "./helpers/mobile-fixtures";

type Hierarchy = components["schemas"]["MyHierarchy"];
// Fictional people and codes only.
const officer = { name: "Demo Officer", role_label: "Officer", designation: "Field Officer", code: "DEMO-17" };
const hierarchy: Hierarchy = {
  me: officer,
  departments: [
    {
      department: "loans",
      team: "Loan servicing",
      chain: [
        { relation: "Team Manager", name: "Demo Manager", role_label: "Sub Admin", designation: null, code: "DEMO-SUB-3" },
        { relation: "Supervising Admin", name: "Demo Branch Admin", role_label: "Admin", designation: "Regional Head", code: "DEMO-ADM-2" },
        { relation: "Main Admin", name: "Demo Founder", role_label: "Main Admin", designation: null, code: "DEMO-MAIN-1" },
      ],
      teams: [],
      agents: [],
    },
    {
      department: "real_estate",
      team: null,
      chain: [{ relation: "Main Admin", name: "Demo Founder", role_label: "Main Admin", designation: null, code: "DEMO-MAIN-1" }],
      teams: [],
      agents: [],
    },
  ],
  sub_admins: [],
};

async function mockHierarchy(page: Page, data: Hierarchy = hierarchy) {
  await page.route("**/api/v1/finance/me/hierarchy", (route) => route.fulfill({ json: data }));
}

test("staff see every level of their job hierarchy with IDs", async ({ page, baseURL }) => {
  await mockMobileApi(page, "employee");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockHierarchy(page);
  await page.goto("/dashboard/my-profile");
  const panel = page.locator("section").filter({
    has: page.getByRole("heading", { name: "Job hierarchy", exact: true }),
  });
  const loans = panel.getByRole("list", { name: "Reporting chain in Loans, from the top" });
  await expect(loans.getByRole("listitem")).toHaveText([
    /Main Admin.*Demo Founder.*DEMO-MAIN-1/,
    /Supervising Admin.*Demo Branch Admin.*DEMO-ADM-2.*Admin · Regional Head/,
    /Team Manager.*Demo Manager.*DEMO-SUB-3.*Sub Admin/,
    /You.*Demo Officer.*DEMO-17.*Officer · Field Officer/,
  ]);
  await expect(loans.locator('[aria-current="true"]')).toContainText("Demo Officer");
  await expect(panel.getByText("Loan servicing", { exact: true })).toBeVisible();
  const estate = panel.getByRole("list", { name: "Reporting chain in Real Estate, from the top" });
  await expect(estate.getByRole("listitem")).toHaveText([/Main Admin.*DEMO-MAIN-1/, /You.*DEMO-17/]);
  await expect(panel.getByRole("heading", { name: "Reports to you" })).toHaveCount(0);

  // A Sub Admin also sees who reports to them.
  await mockHierarchy(page, {
    me: { name: "Demo Manager", role_label: "Sub Admin", designation: null, code: "DEMO-SUB-3" },
    departments: [{
      department: "loans",
      team: null,
      chain: hierarchy.departments[0].chain.slice(1),
      teams: [{ name: "Loan servicing", department: "loans", member_role: "employee", members: [officer] }],
      agents: [{ name: "Demo Agent", code: "DEMO-AG-9" }],
    }],
    sub_admins: [],
  });
  await page.reload();
  await expect(panel.getByRole("heading", { name: "Reports to you" })).toBeVisible();
  await expect(panel.getByRole("list", { name: "Loan servicing members" })).toContainText("DEMO-17");
  await expect(panel.getByRole("list", { name: "Agents you manage" })).toContainText("DEMO-AG-9");
});

test("staff can save their personal record and see masked payroll information", async ({
  page, baseURL,
}) => {
  await mockMobileApi(page, "employee");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockHierarchy(page);
  let personal: components["schemas"]["StaffPersonalDetails"] = { version: 0 };
  await page.route("**/api/v1/finance/me/profile", async (route) => {
    if (route.request().method() === "PUT") {
      personal = { ...route.request().postDataJSON(), version: personal.version + 1 };
    }
    await route.fulfill({ json: {
      statutory: { staff_code: "DEMO-17", name: "Demo Officer", pan_masked: "ABCDE****F", aadhaar_last_four: "0123" },
      departments: [{ department: "loans", team: "Loan servicing", manager: "Demo Manager", payment_hint: "Bank •••• 6789" }],
      personal,
      nominee_age: personal.nominee ? 29 : null,
    } });
  });
  await page.goto("/dashboard/my-profile");
  await expect(page.getByText("Demo Manager", { exact: true })).toBeVisible();
  await expect(page.getByText("•••• •••• 0123", { exact: true })).toBeVisible();
  await expect(page.getByText("ABCDE****F", { exact: true })).toBeVisible();
  await expect(page.getByText("Bank •••• 6789", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Manage payment destination in Payroll" }))
    .toHaveAttribute("href", "/dashboard/my-pay#payment-destination");

  await page.getByLabel("Marital status").selectOption("married");
  await page.getByLabel("Marriage date").fill("2020-01-10");
  await page.getByLabel("Personal email").fill("example@example.org");
  await page.getByRole("button", { name: "Add nominee" }).click();
  await page.getByLabel("Nominee name").fill("Demo Nominee");
  await page.getByLabel("Nominee date of birth").fill("1997-02-01");
  await page.getByRole("combobox", { name: "Relationship", exact: true }).selectOption("spouse");
  await page.getByLabel("Nominee gender").selectOption("female");
  await page.getByRole("button", { name: "Save personal details" }).click();
  await expect(page.getByText("Personal details saved.")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Nominee name")).toHaveValue("Demo Nominee");
  await expect(page.getByText("Nominee age: 29")).toBeVisible();
  await page.getByLabel("Marital status").selectOption("single");
  await expect(page.getByLabel("Marriage date")).toHaveCount(0);
  await page.getByRole("button", { name: "Remove nominee" }).click();
  await page.getByRole("button", { name: "Save personal details" }).click();
  await expect(page.getByText("Personal details saved.")).toBeVisible();
  expect(personal.marriage_date).toBeNull();
  expect(personal.nominee).toBeNull();
});
