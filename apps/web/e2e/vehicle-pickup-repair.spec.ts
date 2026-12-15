import { expect, test } from "@playwright/test";
import type { VehicleArrangement } from "../lib/admin-api";
import { mockMobileApi } from "./helpers/mobile-fixtures";

for (const status of ["arranged", "assigned"] as const) {
  test(`Admin repairs an incomplete ${status} pickup`, async ({ page, baseURL }) => {
    await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
    await mockMobileApi(page, "admin");
    const now = new Date().toISOString();
    const pickup: VehicleArrangement = {
      id: "31000000-0000-4000-8000-000000000001",
      site_visit_uuid: "31000000-0000-4000-8000-000000000002",
      property_title: "Pickup repair test", property_locality: "Old Town", property_city: "Hyderabad",
      pickup_location: "Main station", pickup_at: now, status,
      vehicle_make_model: "Test sedan", vehicle_registration: "TEST01",
      driver_name: null, driver_mobile: "+919000000001",
      assigned_employee_profile_uuid: status === "assigned" ? "31000000-0000-4000-8000-000000000003" : null,
      assigned_employee_name: status === "assigned" ? "Test Officer" : null,
      completed_at: null, cancelled_at: null, cancellation_reason: null, created_at: now, updated_at: now,
    };
    let saved: unknown;
    await page.route("**/api/v1/admin/vehicle-arrangements**", async (route) => {
      if (route.request().method() === "PATCH") {
        saved = route.request().postDataJSON();
        pickup.driver_name = "Test Driver";
        return route.fulfill({ json: pickup });
      }
      return route.fulfill({ json: { arrangements: [pickup] } });
    });

    await page.goto("/dashboard/vehicle-arrangements");
    await page.getByText(pickup.property_title, { exact: true }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByLabel("Registration number")).toHaveValue("TEST01");
    await dialog.getByLabel("Driver name").fill("Test Driver");
    await dialog.getByRole("button", { name: "Save transport details" }).click();
    await expect(dialog).toBeHidden();
    expect(saved).toEqual({ driver_name: "Test Driver" });

    await page.getByText(pickup.property_title, { exact: true }).click();
    await expect(dialog.getByText("Test Driver", { exact: false }).first()).toBeVisible();
    await expect(dialog.getByRole("button", { name: "Save transport details" })).toHaveCount(0);
  });
}
