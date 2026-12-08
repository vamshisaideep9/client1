import { expect, test } from "@playwright/test";
import type { components } from "@contracts/generated/schema";
import { mockMobileApi } from "./helpers/mobile-fixtures";

test("staff can save their personal record and see masked payroll information", async ({
  page, baseURL,
}) => {
  await mockMobileApi(page, "employee");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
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
