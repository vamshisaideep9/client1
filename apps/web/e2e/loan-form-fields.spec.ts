import { expect, test, type Page } from "@playwright/test";

import seeds from "./fixtures/financial-product-forms.json";
import { mockMobileApi, schemaExample } from "./helpers/mobile-fixtures";

// Client feedback round 6, S10: the date of birth is optional, work experience
// is years and months side by side, and business forms say "Type of
// Ownership". Fully mocked API with the frozen round 6 seed forms; fictional
// records only.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(150_000);

const PERSONAL_TYPE = "a0000000-0000-4000-8000-000000000011";
const BUSINESS_TYPE = "a0000000-0000-4000-8000-000000000012";
const PERSONAL_APP = "b0000000-0000-4000-8000-000000000011";
const OLD_APP = "b0000000-0000-4000-8000-000000000012";

type Seed = (typeof seeds)[number];

function seed(name: string): Seed {
  const found = seeds.find((item) => item.name === name);
  if (!found) throw new Error(`No seed form for ${name}`);
  return found;
}

function product(id: string, name: string) {
  const { label, category, form_schema } = seed(name);
  return { ...schemaExample("LoanTypeRead"), id, name, label, category, form_version: 2, form_schema };
}

function application(id: string, formSchema: unknown, answers: Record<string, string>) {
  return {
    id,
    application_ref: "LN-00000077",
    loan_type: { id: PERSONAL_TYPE, label: "Personal Loan", category: "loan" },
    status: "new",
    status_reason: null,
    amount_requested: "300000.00",
    amount_sanctioned: null,
    interest_rate: null,
    processing_fee: null,
    fee_outcome: null,
    opened_at: "2026-12-16T09:00:00Z",
    closed_at: null,
    form_version: 2,
    form_schema_snapshot: formSchema,
    form_answers: answers,
    provider_offer_snapshot: null,
  };
}

async function signInAsClient(page: Page, baseURL: string) {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
  await mockMobileApi(page, "client");
  await page.route("**/api/v1/loans/loan-types", (route) =>
    route.fulfill({
      json: { loan_types: [product(PERSONAL_TYPE, "personal-loan"), product(BUSINESS_TYPE, "business-loan")] },
    }),
  );
}

async function fillPersonalLoan(page: Page, months: string) {
  await page.getByLabel("Current Location").fill("Pune");
  await page.getByLabel("Current PIN Code").fill("411045");
  await page.getByRole("combobox", { name: /Employment Type/ }).click();
  await page.getByRole("option", { name: "Salaried" }).click();
  await page.getByLabel("Net Monthly Salary").fill("75000");
  await page.getByLabel("Total Work Experience (Years)").fill("5");
  await page.getByLabel("Total Work Experience (Months)").fill(months);
  await page.getByLabel("Requested Loan Amount").fill("300000");
}

async function expectSideBySide(page: Page) {
  const years = await page.getByLabel("Total Work Experience (Years)").boundingBox();
  const months = await page.getByLabel("Total Work Experience (Months)").boundingBox();
  expect(years && months).toBeTruthy();
  expect(Math.abs(years!.y - months!.y)).toBeLessThanOrEqual(2);
  expect(months!.x).toBeGreaterThan(years!.x + years!.width - 1);
}

test("a Client applies without a date of birth, with experience in years and months", async ({ page, baseURL }, info) => {
  await signInAsClient(page, baseURL!);
  const posted: { answers: Record<string, string> }[] = [];
  await page.route("**/api/v1/loans/applications", async (route) => {
    if (route.request().method() === "POST") {
      posted.push(route.request().postDataJSON());
      await route.fulfill({ status: 201, json: application(PERSONAL_APP, seed("personal-loan").form_schema, {}) });
      return;
    }
    await route.fulfill({ json: { applications: [] } });
  });

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/dashboard/apply?product=${PERSONAL_TYPE}`);
  await expect(page.getByRole("heading", { name: "Personal Loan" })).toBeVisible({ timeout: 60_000 });

  // The date of birth is optional: no required marker.
  await expect(page.locator('label[for="product-field-date_of_birth"]')).toHaveText("Date of Birth");
  await expect(page.getByLabel("Date of Birth")).not.toHaveAttribute("required", "");
  await expect(page.locator('label[for="product-field-work_experience_months"]')).toContainText("(required)");
  await expectSideBySide(page);

  await fillPersonalLoan(page, "12");
  await page.getByRole("button", { name: "Submit application" }).click();
  const monthsInput = page.getByLabel("Total Work Experience (Months)");
  const monthsError = page.locator("#product-field-work_experience_months-error");
  await expect(monthsError).toHaveText("Total Work Experience (Months) must be between 0 and 11.");
  await expect(monthsInput).toHaveAttribute("aria-invalid", "true");
  await expect(monthsInput).toHaveAttribute("aria-describedby", /product-field-work_experience_months-error/);
  await expect(monthsInput).toBeFocused();
  expect(posted).toHaveLength(0);

  await page.setViewportSize({ width: 360, height: 800 });
  await expectSideBySide(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(361);
  await page.screenshot({ path: info.outputPath("apply-experience-360.png"), fullPage: true });

  await monthsInput.fill("6");
  await expect(monthsError).toHaveCount(0);
  await page.getByRole("button", { name: "Submit application" }).click();
  await expect.poll(() => posted.length).toBe(1);
  expect(posted[0].answers).toEqual(
    expect.objectContaining({ work_experience_years: "5", work_experience_months: "6", requested_amount: "300000" }),
  );
  expect(posted[0].answers).not.toHaveProperty("date_of_birth");
});

test("server answer errors appear under their inputs", async ({ page, baseURL }) => {
  await signInAsClient(page, baseURL!);
  await page.route("**/api/v1/loans/applications", async (route) => {
    if (route.request().method() === "POST") {
      await route.fulfill({
        status: 422,
        json: {
          detail: [
            {
              loc: ["body", "answers", "date_of_birth"],
              msg: "Date of Birth must correspond to an age between 18 and 100.",
              type: "value_error",
            },
            {
              loc: ["body", "answers", "work_experience_months"],
              msg: "Total Work Experience (Months) must be between 0 and 11.",
              type: "value_error",
            },
          ],
        },
      });
      return;
    }
    await route.fulfill({ json: { applications: [] } });
  });

  await page.goto(`/dashboard/apply?product=${PERSONAL_TYPE}`);
  await expect(page.getByRole("heading", { name: "Personal Loan" })).toBeVisible({ timeout: 60_000 });
  await fillPersonalLoan(page, "6");
  await page.getByRole("button", { name: "Submit application" }).click();

  await expect(page.locator("#product-field-date_of_birth-error")).toHaveText(
    "Date of Birth must correspond to an age between 18 and 100.",
  );
  await expect(page.locator("#product-field-work_experience_months-error")).toHaveText(
    "Total Work Experience (Months) must be between 0 and 11.",
  );
  await expect(page.getByLabel("Date of Birth")).toBeFocused();
  await expect(page).toHaveURL(/\/dashboard\/apply/);
});

test("business forms ask for the Type of Ownership", async ({ page, baseURL }) => {
  await signInAsClient(page, baseURL!);
  await page.route("**/api/v1/loans/applications", (route) => route.fulfill({ json: { applications: [] } }));

  await page.goto(`/dashboard/apply?product=${BUSINESS_TYPE}`);
  await expect(page.getByRole("heading", { name: "Business Loan" })).toBeVisible({ timeout: 60_000 });
  await expect(page.locator('label[for="product-field-business_constitution"]')).toContainText("Type of Ownership");
  await expect(page.getByRole("combobox", { name: /Type of Ownership/ })).toBeVisible();
  await expect(page.getByText("Business Constitution")).toHaveCount(0);
  await expect(page.locator('label[for="product-field-date_of_birth"]')).toHaveText("Date of Birth");
});

test("the application shows experience as years and months, and older ones as years", async ({ page, baseURL }) => {
  await signInAsClient(page, baseURL!);
  const current = application(PERSONAL_APP, seed("personal-loan").form_schema, {
    current_location: "Pune",
    work_experience_years: "5",
    work_experience_months: "6",
    requested_amount: "300000.00",
  });
  // Sent before round 6: the snapshot has no months field.
  const olderSchema = {
    sections: seed("personal-loan").form_schema.sections.map((section) => ({
      ...section,
      fields: (section.fields as { key: string }[]).filter((field) => field.key !== "work_experience_months"),
    })),
  };
  const older = application(OLD_APP, olderSchema, { work_experience_years: "8", requested_amount: "300000.00" });
  await page.route("**/api/v1/loans/applications/*", (route) => {
    const id = new URL(route.request().url()).pathname.split("/").at(-1);
    if (id === PERSONAL_APP) return route.fulfill({ json: current });
    if (id === OLD_APP) return route.fulfill({ json: older });
    return route.fallback();
  });

  await page.goto(`/dashboard/loans/${PERSONAL_APP}`);
  const summary = page.getByText("Submitted application details").locator("..");
  await expect(summary).toBeVisible({ timeout: 120_000 });
  await expect(summary.getByText("Total Work Experience", { exact: true })).toBeVisible();
  await expect(summary.getByText("5 years 6 months")).toBeVisible();
  await expect(summary.getByText("Total Work Experience (Months)")).toHaveCount(0);

  await page.goto(`/dashboard/loans/${OLD_APP}`);
  await expect(page.getByText("Submitted application details")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("8 years", { exact: true })).toBeVisible();
});
