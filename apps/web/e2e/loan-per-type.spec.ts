import { expect, test, type Page } from "@playwright/test";

import { mockMobileApi, schemaExample } from "./helpers/mobile-fixtures";

// Client feedback round 5, item 15: one active loan application per loan
// product. Fully mocked API; fictional records only.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(150_000);

const HOME_TYPE = "a0000000-0000-4000-8000-000000000001";
const PERSONAL_TYPE = "a0000000-0000-4000-8000-000000000002";
const HOME_APP = "b0000000-0000-4000-8000-000000000001";
const PERSONAL_APP = "b0000000-0000-4000-8000-000000000002";
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nWQAAAAASUVORK5CYII=",
  "base64",
);

function product(id: string, name: string, label: string) {
  return {
    ...schemaExample("LoanTypeRead"),
    id,
    name,
    label,
    category: "loan",
    form_version: 1,
    form_schema: {
      sections: [
        {
          key: "details",
          title: "Application details",
          fields: [{ key: "requested_amount", label: "Requested amount", input_type: "currency", required: true, options: [] }],
        },
      ],
    },
  };
}

function application(id: string, typeId: string, label: string, ref: string, status: string, openedAt: string) {
  return {
    id,
    application_ref: ref,
    loan_type: { id: typeId, label, category: "loan" },
    status,
    status_reason: null,
    amount_requested: "500000.00",
    amount_sanctioned: null,
    interest_rate: null,
    processing_fee: null,
    fee_outcome: null,
    opened_at: openedAt,
    closed_at: null,
    form_version: 1,
    form_schema_snapshot: null,
    form_answers: null,
    provider_offer_snapshot: null,
  };
}

const homeInProgress = application(HOME_APP, HOME_TYPE, "Home Loan", "LN-00000042", "under_review", "2026-11-20T09:00:00Z");
const personalNew = application(PERSONAL_APP, PERSONAL_TYPE, "Personal Loan", "LN-00000051", "new", "2026-12-10T09:00:00Z");

async function signInAsClient(page: Page, baseURL: string) {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
  await mockMobileApi(page, "client");
  await page.route("**/api/v1/loans/loan-types", (route) =>
    route.fulfill({
      json: { loan_types: [product(HOME_TYPE, "home-loan", "Home Loan"), product(PERSONAL_TYPE, "personal-loan", "Personal Loan")] },
    }),
  );
}

test("a Client applies for a second loan product while another is in progress", async ({ page, baseURL }) => {
  await signInAsClient(page, baseURL!);
  const created: unknown[] = [];
  await page.route("**/api/v1/loans/applications", async (route) => {
    if (route.request().method() === "POST") {
      created.push(route.request().postDataJSON());
      await route.fulfill({ status: 201, json: personalNew });
      return;
    }
    await route.fulfill({ json: { applications: [homeInProgress] } });
  });

  await page.goto(`/dashboard/apply?product=${PERSONAL_TYPE}`);
  await expect(page.getByRole("heading", { name: "Personal Loan" })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("is in progress")).toHaveCount(0);
  await page.getByLabel("Requested amount").fill("300000");
  await page.getByRole("button", { name: "Submit application" }).click();

  await expect
    .poll(() => created)
    .toEqual([
      expect.objectContaining({ loan_type_id: PERSONAL_TYPE, answers: expect.objectContaining({ requested_amount: "300000" }) }),
    ]);
  // A cold `next dev` compiles the loan detail route on first visit.
  await expect(page).toHaveURL(new RegExp(`/dashboard/loans/${PERSONAL_APP}$`), { timeout: 120_000 });
});

test("the same loan product is blocked while its application is in progress", async ({ page, baseURL }, info) => {
  await signInAsClient(page, baseURL!);
  let posts = 0;
  await page.route("**/api/v1/loans/applications", async (route) => {
    if (route.request().method() === "POST") posts += 1;
    await route.fulfill({ json: { applications: [homeInProgress] } });
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/dashboard/apply?product=${HOME_TYPE}`);
  const notice = page.getByRole("heading", { name: "Your Home Loan application is in progress" });
  await expect(notice).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("LN-00000042")).toBeVisible();
  await expect(page.getByText("Under review", { exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "View application" })).toHaveAttribute("href", `/dashboard/loans/${HOME_APP}`);
  await expect(page.getByRole("button", { name: "Submit application" })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(391);
  await page.screenshot({ path: info.outputPath("apply-same-product-blocked-390.png"), fullPage: true });

  await page.getByRole("button", { name: "Choose another product" }).click();
  await expect(page).toHaveURL(/\/dashboard\/explore/, { timeout: 60_000 });
  expect(posts).toBe(0);
});

test("a same-product 409 names the product and shows the application in progress", async ({ page, baseURL }) => {
  await signInAsClient(page, baseURL!);
  let started = false;
  await page.route("**/api/v1/loans/applications", async (route) => {
    if (route.request().method() === "POST") {
      // Started elsewhere (another tab) after this page loaded.
      started = true;
      await route.fulfill({
        status: 409,
        json: { detail: "You already have an active Personal Loan application in progress." },
      });
      return;
    }
    await route.fulfill({ json: { applications: started ? [personalNew] : [] } });
  });

  await page.goto(`/dashboard/apply?product=${PERSONAL_TYPE}`);
  await page.getByLabel("Requested amount").fill("300000", { timeout: 60_000 });
  await page.getByRole("button", { name: "Submit application" }).click();
  await expect(page.getByText("You already have an active Personal Loan application in progress.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Your Personal Loan application is in progress" })).toBeVisible();
});

test("loan media goes to the application the Client picks", async ({ page, baseURL }, info) => {
  await signInAsClient(page, baseURL!);
  await page.route("**/api/v1/loans/applications", (route) =>
    route.fulfill({ json: { applications: [personalNew, homeInProgress] } }),
  );
  await page.route("**/api/v1/loans/documents", (route) =>
    route.fulfill({
      json: {
        documents: [
          {
            ...schemaExample("LoanDocumentRead"),
            id: "c0000000-0000-4000-8000-000000000001",
            loan_application_uuid: HOME_APP,
            doc_type: "bank_statement",
            verified: false,
            review_note: null,
            uploaded_at: "2026-11-21T09:00:00Z",
            content_type: "application/pdf",
            size_bytes: 2048,
            processing_status: "ready",
            preview_url: null,
            playback_url: null,
            download_url: null,
          },
        ],
      },
    }),
  );
  const presigned: string[] = [];
  const confirmed: string[] = [];
  await page.route("**/api/v1/loans/applications/*/documents/presign", async (route) => {
    presigned.push(new URL(route.request().url()).pathname);
    await route.fulfill({
      json: { object_key: "staging/e2e/photo.png", upload_url: "/e2e-storage-upload", fields: { key: "staging/e2e/photo.png" }, max_bytes: 5_242_880 },
    });
  });
  await page.route("**/e2e-storage-upload", (route) => route.fulfill({ status: 204, body: "" }));
  await page.route("**/api/v1/loans/applications/*/documents", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    confirmed.push(new URL(route.request().url()).pathname);
    await route.fulfill({
      status: 201,
      json: { ...schemaExample("LoanDocumentRead"), loan_application_uuid: HOME_APP, doc_type: "other", content_type: "image/png" },
    });
  });

  await page.goto("/dashboard/documents");
  await expect(page.getByText("You have 2 open loan applications.", { exact: false })).toBeVisible({ timeout: 60_000 });
  // Each group names its application by product and reference.
  await expect(page.getByRole("heading", { name: "Home Loan" })).toBeVisible();
  await expect(page.getByText("LN-00000042").first()).toBeVisible();

  const picker = page.getByRole("combobox", { name: "Attach to application" });
  await expect(picker).toHaveText(/Personal Loan · LN-00000051/);
  await picker.focus();
  await page.keyboard.press("Enter");
  await page.getByRole("option", { name: /Home Loan · LN-00000042/ }).click();
  await expect(picker).toHaveText(/Home Loan · LN-00000042/);
  await page.screenshot({ path: info.outputPath("documents-application-picker.png"), fullPage: true });

  await page.locator('input[type="file"]:not([capture])').setInputFiles({ name: "photo.png", mimeType: "image/png", buffer: PNG });
  await expect(page.getByText("Loan media uploaded")).toBeVisible({ timeout: 30_000 });
  expect(presigned).toEqual([`/api/v1/loans/applications/${HOME_APP}/documents/presign`]);
  expect(confirmed).toEqual([`/api/v1/loans/applications/${HOME_APP}/documents`]);
});
