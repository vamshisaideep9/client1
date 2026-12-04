import { expect, test, type Page } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// Synthetic fixtures only. Round 4, slice 5: loan applications (LN-), property
// deals (RE-) and card / insurance enquiries (CC- / IN-) show the reference the
// API formats, and the Admin lists find a row by it.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

const HOME = "71000000-0000-4000-8000-000000000001";
const FIRST = "75000000-0000-4000-8000-000000000001";
const SECOND = "75000000-0000-4000-8000-000000000002";

async function signIn(page: Page, baseURL: string, role: "admin" | "client") {
  await mockMobileApi(page, role, "loans");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
}

function adminApplication(id: string, code: string, ref: string) {
  return {
    id,
    application_ref: ref,
    lead_uuid: id,
    customer_code: code,
    business_line: "loans",
    loan_type_id: HOME,
    loan_type_label: "Home Loan",
    bank_id: null,
    bank_name: null,
    amount_requested: "900000.00",
    amount_sanctioned: null,
    interest_rate: null,
    processing_fee: null,
    fee_outcome: null,
    status: "new",
    status_reason: null,
    opened_at: "2026-11-10T04:00:00Z",
    closed_at: null,
    form_version: null,
    form_schema_snapshot: null,
    form_answers: null,
  };
}

test("Admin loan applications show and search the LN- reference", async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await signIn(page, baseURL!, "admin");
  await page.route("**/api/v1/admin/loans**", (route) =>
    route.fulfill({
      json: {
        applications: [
          adminApplication(FIRST, "CL-FIRST", "LN-00000042"),
          adminApplication(SECOND, "CL-SECOND", "LN-00000007"),
        ],
      },
    }),
  );
  await page.goto("/dashboard/loan-applications", { waitUntil: "domcontentloaded" });
  await expect(page.getByText("LN-00000042")).toBeVisible();
  await expect(page.getByText("LN-00000007")).toBeVisible();

  const search = page.getByLabel("Search loan applications");
  await search.fill("ln-42");
  await expect(page.getByText("CL-FIRST")).toBeVisible();
  await expect(page.getByText("CL-SECOND")).toHaveCount(0);
  // Another prefix with the same digits is not this application.
  await search.fill("RE-42");
  await expect(page.getByText("CL-FIRST")).toHaveCount(0);
  await search.fill("LN 7");
  await expect(page.getByText("CL-SECOND")).toBeVisible();
  await expect(page.getByText("CL-FIRST")).toHaveCount(0);

  await page.getByText("CL-SECOND").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: "Copy application reference LN-00000007" })).toBeVisible();
});

test("Admin property deals show and search the RE- reference", async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await signIn(page, baseURL!, "admin");
  const deal = (id: string, title: string, ref: string) => ({
    id,
    deal_ref: ref,
    lead_uuid: id,
    customer_code: `CL-${ref}`,
    property_title: title,
    business_line: "real_estate",
    status: "new",
    status_reason: null,
    price_quoted: null,
    booking_amount: null,
    site_visit_uuid: null,
    opened_at: "2026-11-10T04:00:00Z",
    closed_at: null,
  });
  await page.route("**/api/v1/admin/property-deals**", (route) =>
    route.fulfill({
      json: { deals: [deal(FIRST, "Lakeview Towers", "RE-00000003"), deal(SECOND, "Hillside Villas", "RE-00000011")] },
    }),
  );
  await page.goto("/dashboard/property-deals", { waitUntil: "domcontentloaded" });
  await expect(page.getByText("RE-00000003")).toBeVisible();
  await page.getByLabel("Search property deals").fill("re-11");
  await expect(page.getByText("Hillside Villas")).toBeVisible();
  await expect(page.getByText("Lakeview Towers")).toHaveCount(0);
});

test("a client sees their application's LN- reference on the list and the detail page", async ({
  page,
  baseURL,
}) => {
  await signIn(page, baseURL!, "client");
  const application = {
    id: FIRST,
    application_ref: "LN-00000123",
    loan_type: { id: HOME, label: "Home Loan", category: "loan" },
    status: "submitted_to_bank",
    status_reason: null,
    amount_requested: "500000.00",
    amount_sanctioned: null,
    interest_rate: null,
    processing_fee: null,
    fee_outcome: null,
    opened_at: "2026-11-01T12:00:00Z",
    closed_at: null,
    form_version: null,
    form_schema_snapshot: null,
    form_answers: null,
    provider_offer_snapshot: null,
  };
  await page.route("**/api/v1/loans/applications", (route) =>
    route.fulfill({ json: { applications: [application] } }),
  );
  await page.route(`**/api/v1/loans/applications/${FIRST}`, (route) => route.fulfill({ json: application }));

  await page.goto("/dashboard", { waitUntil: "domcontentloaded" });
  const row = page.getByRole("row", { name: "Open Home Loan application" });
  await expect(row.getByText("LN-00000123")).toBeVisible();

  await page.goto(`/dashboard/loans/${FIRST}`, { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { name: "Home Loan", level: 1 })).toBeVisible();
  await expect(page.getByText("Application ref")).toBeVisible();
  await expect(page.getByRole("button", { name: "Copy application reference LN-00000123" })).toBeVisible();
});
