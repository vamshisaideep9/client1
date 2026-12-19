import { expect, test, type Locator, type Page, type Route } from "@playwright/test";

import type { UserRole } from "@/lib/auth";

import { FIXTURE_ID, mockMobileApi } from "./helpers/mobile-fixtures";

// Client feedback round 6, S14: a validation problem shows under the input it
// belongs to, focus moves to the first one, editing that input clears it, what
// was typed stays, and a problem without an input is the form's message.
// Synthetic fixtures only; the API is mocked and enforces every rule itself.
test.use({ contextOptions: { reducedMotion: "reduce" }, viewport: { width: 390, height: 844 } });
test.setTimeout(150_000);

// A toast is a list item in the notification region, never a field message.
const TOAST = "[data-sonner-toast]";
const SERVER_FAULT = "Something went wrong on our end. Please try again in a moment.";

/** A 422 in the API's shape: each problem with its location in the request. */
function refuse(route: Route, issues: { at: (string | number)[]; message: string }[]) {
  return route.fulfill({
    status: 422,
    json: { detail: issues.map(({ at, message }) => ({ loc: at, msg: message, type: "value_error" })) },
  });
}

async function signIn(page: Page, baseURL: string | undefined, role: UserRole) {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, role);
}

/** The message is tied to this input, announced, and just below it. */
async function expectFieldError(input: Locator, message: string) {
  await expect(input).toHaveAttribute("aria-invalid", "true");
  const ids = (await input.getAttribute("aria-describedby"))?.split(" ") ?? [];
  const error = input.page().locator(ids.map((id) => `[id="${id}"]`).join(", ")).filter({ hasText: message });
  await expect(error).toHaveText(message);
  const field = (await input.boundingBox())!;
  const text = (await error.boundingBox())!;
  expect(text.y).toBeGreaterThanOrEqual(field.y + field.height - 1);
  expect(text.y - (field.y + field.height)).toBeLessThan(80);
}

async function expectNoFieldError(...inputs: Locator[]) {
  for (const input of inputs) await expect(input).not.toHaveAttribute("aria-invalid", "true");
}

async function expectFits(page: Page) {
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
  ).toBeLessThanOrEqual(1);
}

test("a leave request shows each problem under its input", async ({ page, baseURL }, info) => {
  const now = "2026-11-21T04:30:00Z";
  await page.clock.setFixedTime(new Date(now));
  await signIn(page, baseURL, "employee");
  let sent = 0;
  await page.route("**/api/v1/attendance/**", (route) => {
    if (new URL(route.request().url()).pathname.endsWith("/leave")) {
      sent += 1;
      if (sent === 1) {
        return refuse(route, [
          { at: ["body", "end_day"], message: "Attendance is not set up for all of these days." },
          { at: ["body", "leave_type"], message: "This leave type is not available." },
        ]);
      }
      return route.fulfill({ status: 409, json: { detail: "You already have a request for these days." } });
    }
    return route.fulfill({
      json: {
        policy: {
          version: 1, effective_from: "2026-01-01", session_clock: true, weekly_off: [6], shift_start_minute: 570,
          shift_minutes: 540, grace_minutes: 15, half_day_minutes: 240, full_day_minutes: 480,
          leave_quotas: { casual: 24, sick: 24 },
        },
        server_time: now, work_day: "2026-11-21", today: null, days: [], holidays: [], requests: [],
        balance_year: 2026,
        balances: [{ leave_type: "casual", allocated_units: 24, used_units: 4, paid: true }],
        leave_types: [
          { leave_type: "casual", code: "CL", label: "Casual leave", paid: true },
          { leave_type: "sick", code: "SL", label: "Sick leave", paid: true },
        ],
        comp_off_days: [],
      },
    });
  });
  await page.goto("/dashboard/attendance", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Request leave" }).click({ timeout: 25_000 });
  const dialog = page.getByRole("dialog", { name: "Request leave" });
  const type = dialog.getByLabel("Leave type");
  const first = dialog.getByLabel("First day");
  const last = dialog.getByLabel("Last day");
  const reason = dialog.getByLabel("Reason");
  const submit = dialog.getByRole("button", { name: "Submit request" });

  // Nothing is sent while a date is in the past or the reason is missing.
  await first.fill("2026-11-20");
  await submit.click();
  await expectFieldError(first, "Choose today or a later date.");
  await expectFieldError(reason, "Enter a reason of at least three characters.");
  await expect(first).toBeFocused();
  expect(sent).toBe(0);
  await page.screenshot({ path: info.outputPath("leave-errors-390.png") });
  await first.fill("2026-11-23");
  await expectNoFieldError(first);
  await expect(reason).toHaveAttribute("aria-invalid", "true");

  // The API's problems land under the inputs it names, in the form's order.
  await last.fill("2026-11-24");
  await reason.fill("Family function");
  await submit.click();
  await expectFieldError(type, "This leave type is not available.");
  await expectFieldError(last, "Attendance is not set up for all of these days.");
  await expect(type).toBeFocused();
  await expectNoFieldError(first, reason);
  await expect(reason).toHaveValue("Family function");
  await expect(last).toHaveValue("2026-11-24");
  await type.selectOption("sick");
  await expectNoFieldError(type);
  await expect(last).toHaveAttribute("aria-invalid", "true");

  // A conflict is about the request, not one input.
  await submit.click();
  await expect(dialog.getByRole("alert")).toHaveText(
    "This request could not be sent: You already have a request for these days.",
  );
  await expectNoFieldError(type, first, last, reason);
  await expect(reason).toHaveValue("Family function");
  await expectFits(page);
});

test("a team form shows each problem under its input", async ({ page, baseURL }, info) => {
  await signIn(page, baseURL, "admin");
  const managers = ["Nisha", "Arjun"].map((first, index) => ({
    staff_profile_uuid: `30000000-0000-4000-8000-00000000001${index}`,
    first_name: first, last_name: "Rao", staff_code: `SA-000${index + 2}`, status: "active",
    business_line: null, loan_specialty_id: null, loan_specialty_label: null,
  }));
  let sent = 0;
  await page.route("**/api/v1/admin/teams**", (route) => {
    if (new URL(route.request().url()).pathname.endsWith("/eligible")) {
      return route.fulfill({ json: { managers, members: [] } });
    }
    if (route.request().method() === "POST") {
      sent += 1;
      if (sent === 1) {
        return refuse(route, [
          { at: ["body", "manager_staff_profile_uuid"], message: "This Sub Admin already manages a team in this business line." },
        ]);
      }
      return route.fulfill({ status: 503, json: { detail: "Unavailable" } });
    }
    return route.fulfill({ json: { teams: [], can_edit: true } });
  });
  await page.goto("/dashboard/teams", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "New team" }).first().click({ timeout: 25_000 });
  const dialog = page.getByRole("dialog", { name: "New team" });
  const name = dialog.getByLabel("Team name");
  const manager = dialog.getByRole("combobox", { name: "Manager (Sub Admin)" });
  const submit = dialog.getByRole("button", { name: "Create team" });
  await expect(manager).toBeEnabled();

  await submit.click();
  await expectFieldError(name, "Give the team a name.");
  await expectFieldError(manager, "Choose the Sub Admin who manages this team.");
  await expect(name).toBeFocused();
  expect(sent).toBe(0);
  await name.fill("South callers");
  await expectNoFieldError(name);
  await expect(manager).toHaveAttribute("aria-invalid", "true");

  await manager.click();
  await page.getByRole("option", { name: "Nisha Rao · SA-0002" }).click();
  await expectNoFieldError(manager);
  await submit.click();
  await expectFieldError(manager, "This Sub Admin already manages a team in this business line.");
  await expect(manager).toBeFocused();
  await expect(name).toHaveValue("South callers");
  await page.screenshot({ path: info.outputPath("team-errors-390.png") });

  await manager.click();
  await page.getByRole("option", { name: "Arjun Rao · SA-0003" }).click();
  await expectNoFieldError(manager);
  await submit.click();
  await expect(dialog.getByRole("alert")).toHaveText(SERVER_FAULT);
  await expectNoFieldError(name, manager);
  await expect(name).toHaveValue("South callers");
  await expectFits(page);
});

test("a staff account shows each problem under its input, and leaves a taken contact on the form", async ({ page, baseURL }, info) => {
  await signIn(page, baseURL, "admin");
  await page.route("**/api/v1/admin/loan-types", (route) =>
    route.fulfill({ json: { loan_types: [{ id: FIXTURE_ID, label: "Home Loan", active: true, category: "loan" }] } }),
  );
  let sent = 0;
  await page.route("**/api/v1/admin/users/create", (route) => {
    sent += 1;
    if (sent === 1) {
      return refuse(route, [
        { at: ["body", "loan_specialty_id"], message: "Choose an active product." },
        { at: ["body", "staff_code"], message: "A staff code could not be made." },
      ]);
    }
    return route.fulfill({
      status: 409,
      json: { detail: "This mobile number already has an active staff account." },
    });
  });
  await page.goto("/dashboard/users", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Create staff account", exact: true }).click({ timeout: 25_000 });
  const firstName = page.getByLabel(/^First name/);
  const lastName = page.getByLabel(/^Last name/);
  const mobile = page.getByLabel(/^Mobile number/);
  const email = page.getByLabel(/^Email/);
  const department = page.getByLabel(/^Department/);
  const submit = page.getByRole("button", { name: "Create account", exact: true });
  await page.getByLabel(/^Role/).click();
  await page.getByRole("option", { name: "Telecaller", exact: true }).click();

  await submit.click();
  await expectFieldError(firstName, "First name is required.");
  await expectFieldError(department, "Choose a department.");
  await expect(firstName).toBeFocused();
  await firstName.fill("Synthetic");
  await expectNoFieldError(firstName);
  await expect(lastName).toHaveAttribute("aria-invalid", "true");
  expect(sent).toBe(0);

  await lastName.fill("Caller");
  await mobile.fill("9812345678");
  await email.fill("synthetic@example.test");
  await department.click();
  await page.getByRole("option", { name: "Loans", exact: true }).click();
  const product = page.getByLabel("Product specialty (optional)");
  await product.click();
  await page.getByRole("option", { name: "Home Loan", exact: true }).click();
  await submit.click();
  await expectFieldError(product, "Choose an active product.");
  await expect(product).toBeFocused();
  // A problem with no input here is said for the form, not dropped.
  await expect(page.getByRole("alert").filter({ hasText: "A staff code could not be made." })).toBeVisible();
  await expect(mobile).toHaveValue(/98123\s?45678/);
  await page.screenshot({ path: info.outputPath("staff-account-errors-390.png") });
  await product.click();
  await page.getByRole("option", { name: "No specialty", exact: true }).click();
  await expectNoFieldError(product);

  // The API gives one answer for a taken mobile or email, so no input is marked.
  await submit.click();
  await expect(
    page.getByRole("alert").filter({ hasText: "This mobile number already has an active staff account." }),
  ).toBeVisible();
  await expectNoFieldError(firstName, lastName, mobile, email, department, product);
  await expect(email).toHaveValue("synthetic@example.test");
  await expectFits(page);
});

test("a loan application keeps an unknown problem and a lost connection on the form", async ({ page, baseURL }, info) => {
  await signIn(page, baseURL, "client");
  let sent = 0;
  await page.route("**/api/v1/loans/applications", (route) => {
    if (route.request().method() !== "POST") return route.fulfill({ json: { applications: [] } });
    sent += 1;
    if (sent > 1) return route.abort();
    return refuse(route, [
      { at: ["body", "answers", "requested_amount"], message: "Requested amount must be at least 50000." },
      { at: ["body", "answers", "guarantor_name"], message: "Guarantor name is required." },
    ]);
  });
  await page.goto(`/dashboard/apply?product=${FIXTURE_ID}`);
  const amount = page.getByLabel("Requested amount");
  const employment = page.getByRole("combobox", { name: /Employment type/ });
  const notes = page.getByLabel("Additional details");
  const submit = page.getByRole("button", { name: "Submit application" });
  await expect(amount).toBeVisible({ timeout: 60_000 });

  await submit.click();
  await expect(amount).toBeFocused();
  await expect(amount).toHaveAttribute("aria-invalid", "true");
  await expect(employment).toHaveAttribute("aria-invalid", "true");
  expect(sent).toBe(0);
  await amount.fill("100");
  await expectNoFieldError(amount);
  // Editing one input leaves the other's problem in place.
  await expect(employment).toHaveAttribute("aria-invalid", "true");
  await employment.click();
  await page.getByRole("option", { name: "Salaried" }).click();
  await notes.fill("Synthetic details");

  await submit.click();
  await expectFieldError(amount, "Requested amount must be at least 50000.");
  await expect(amount).toBeFocused();
  const form = page.getByRole("alert").filter({ hasText: "Guarantor name is required." });
  await expect(form).toHaveText("Guarantor name is required.");
  await expect(page.locator(TOAST)).toHaveCount(0);
  await page.screenshot({ path: info.outputPath("loan-errors-390.png"), fullPage: true });

  await amount.fill("60000");
  await expectNoFieldError(amount);
  await submit.click();
  await expect(page.getByRole("alert").filter({ hasText: /connection|network|reach/i })).toBeVisible();
  await expect(form).toHaveCount(0);
  await expectNoFieldError(amount, employment, notes);
  await expect(notes).toHaveValue("Synthetic details");
  await expectFits(page);
});

test("staff personal details show each problem under its input", async ({ page, baseURL }, info) => {
  await signIn(page, baseURL, "employee");
  let sent = 0;
  await page.route("**/api/v1/finance/me/profile", (route) => {
    if (route.request().method() === "PUT") {
      sent += 1;
      if (sent === 1) {
        return refuse(route, [
          { at: ["body", "nominee", "date_of_birth"], message: "Enter a valid nominee date of birth." },
          { at: ["body", "personal_email"], message: "Enter a valid email address." },
        ]);
      }
      return route.fulfill({ status: 409, json: { detail: "Your profile has changed. Refresh and try again." } });
    }
    return route.fulfill({
      json: {
        statutory: { staff_code: "DEMO-17", name: "Demo Officer" },
        departments: [],
        personal: { version: 1 },
        nominee_age: null,
      },
    });
  });
  await page.goto("/dashboard/my-profile", { waitUntil: "domcontentloaded" });
  const email = page.getByLabel("Personal email");
  const mobile = page.getByLabel("Mobile number");
  const submit = page.getByRole("button", { name: "Save personal details" });
  await page.getByRole("button", { name: "Add nominee" }).click({ timeout: 25_000 });
  const nominee = page.getByLabel("Nominee name");
  const birth = page.getByLabel("Nominee date of birth");
  const relationship = page.getByRole("combobox", { name: "Relationship", exact: true });
  const gender = page.getByLabel("Nominee gender");

  await mobile.fill("12345");
  await submit.click();
  await expectFieldError(mobile, "Enter 10 to 15 digits, with + in front for a country code.");
  await expectFieldError(nominee, "Nominee name is required.");
  await expectFieldError(birth, "Enter the nominee’s date of birth.");
  await expectFieldError(relationship, "Choose the nominee’s relationship.");
  await expectFieldError(gender, "Choose the nominee’s gender.");
  await expect(mobile).toBeFocused();
  expect(sent).toBe(0);
  await page.screenshot({ path: info.outputPath("personal-details-errors-390.png"), fullPage: true });

  await mobile.fill("+919800000000");
  await expectNoFieldError(mobile);
  await expect(nominee).toHaveAttribute("aria-invalid", "true");
  await email.fill("demo@example.org");
  await nominee.fill("Demo Nominee");
  await birth.fill("1997-02-01");
  await relationship.selectOption("spouse");
  await gender.selectOption("female");
  await expectNoFieldError(nominee, birth, relationship, gender);
  await submit.click();
  await expectFieldError(email, "Enter a valid email address.");
  await expectFieldError(birth, "Enter a valid nominee date of birth.");
  await expect(email).toBeFocused();
  await expect(nominee).toHaveValue("Demo Nominee");

  await email.fill("demo.officer@example.org");
  await expectNoFieldError(email);
  await submit.click();
  await expect(page.locator("#personal-form-error")).toHaveText("Your profile has changed. Refresh and try again.");
  await expectNoFieldError(email, mobile, nominee, birth, relationship, gender);
  await expect(nominee).toHaveValue("Demo Nominee");
  await expectFits(page);
});

test("a Client's profile shows the API's problems under its selects", async ({ page, baseURL }) => {
  await signIn(page, baseURL, "client");
  let sent = 0;
  await page.route(
    (url) => url.pathname === "/api/v1/auth/me",
    (route) => {
      if (route.request().method() === "PATCH") {
        sent += 1;
        if (sent > 1) return route.fulfill({ status: 503, json: { detail: "Unavailable" } });
        return refuse(route, [
          { at: ["body", "marital_status"], message: "Choose a listed marital status." },
          { at: ["body", "gender"], message: "Choose a listed gender." },
        ]);
      }
      return route.fulfill({
        json: {
          first_name: "Mobile", last_name: "Reviewer", mobile: "+919876543210", email: "mobile@example.test",
          email_verified: true, gender: null, pincode: null, place: null,
          profiles: [{ business_line: "loans", customer_code: "MOBILE-0001" }],
        },
      });
    },
  );
  await page.goto("/dashboard/settings", { waitUntil: "domcontentloaded" });
  const occupation = page.getByLabel("Occupation");
  const marital = page.getByLabel("Marital status");
  const gender = page.getByRole("combobox", { name: "Gender" });
  await occupation.fill("Teacher", { timeout: 25_000 });
  const submit = page.getByRole("button", { name: "Save changes" });
  await submit.click();
  await expectFieldError(marital, "Choose a listed marital status.");
  await expectFieldError(gender, "Choose a listed gender.");
  await expect(marital).toBeFocused();
  await expect(page.locator(TOAST)).toHaveCount(0);

  // Editing one optional detail leaves the others' problems in place.
  await marital.selectOption("single");
  await occupation.fill("Head teacher");
  await expectNoFieldError(marital);
  await expect(gender).toHaveAttribute("aria-invalid", "true");
  await submit.click();
  await expect(page.locator(TOAST).filter({ hasText: SERVER_FAULT })).toBeVisible();
  await expectNoFieldError(marital, gender, occupation);
  await expect(occupation).toHaveValue("Head teacher");
  await expectFits(page);
});

test("a payment destination shows each problem under its input", async ({ page, baseURL }) => {
  await signIn(page, baseURL, "employee");
  let sent = 0;
  await page.route("**/api/v1/finance/me/documents", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/finance/me/destination?**", (route) => {
    if (route.request().method() !== "PUT") return route.fulfill({ json: [] });
    sent += 1;
    if (sent > 1) return route.fulfill({ status: 503, json: { detail: "Unavailable" } });
    return refuse(route, [
      { at: ["body", "destination", "ifsc"], message: "Enter an 11-character IFSC, like HDFC0001234." },
    ]);
  });
  await page.goto("/dashboard/my-pay", { waitUntil: "domcontentloaded" });
  const form = page.getByRole("region", { name: "Payment destination" });
  const account = form.getByLabel("Account number");
  const ifsc = form.getByLabel("IFSC");
  const submit = form.getByRole("button", { name: "Submit for verification" });
  await account.fill("12", { timeout: 25_000 });
  await submit.click();
  await expectFieldError(account, "Enter a 6 to 18 digit account number.");
  await expectFieldError(ifsc, "Enter an 11-character IFSC, like HDFC0001234.");
  await expect(account).toBeFocused();
  expect(sent).toBe(0);

  await account.fill("50100123456789");
  await ifsc.fill("hdfc0001234");
  await expectNoFieldError(account, ifsc);
  await submit.click();
  await expectFieldError(ifsc, "Enter an 11-character IFSC, like HDFC0001234.");
  await expect(ifsc).toBeFocused();
  await expect(account).toHaveValue("50100123456789");
  await ifsc.fill("HDFC0001234");
  await expectNoFieldError(ifsc);
  await submit.click();
  await expect(form.getByRole("alert")).toHaveText(SERVER_FAULT);
  await expectNoFieldError(account, ifsc);

  // Another method starts without the last one's messages.
  await form.getByLabel("Payment method").selectOption("vpa");
  await expect(form.getByRole("alert")).toHaveCount(0);
  await expectFits(page);
});

test("a contact change shows a wrong password under it and a rate limit on the form", async ({ page, baseURL }) => {
  await signIn(page, baseURL, "client");
  // Mocked API: no account or credential exists.
  const typed = ["mock", "secret", "not", "real"].join("-");
  const answers = [
    { status: 403, json: { detail: "Current password is incorrect." } },
    { status: 429, json: { detail: "Too many attempts. Please try again later." } },
  ];
  await page.route(
    (url) => url.pathname === "/api/v1/auth/contact-change/active",
    (route) => route.fulfill({ json: { change: null } }),
  );
  await page.route(
    (url) => url.pathname === "/api/v1/auth/contact-change/start",
    (route) => route.fulfill(answers.shift()!),
  );
  await page.goto("/dashboard/settings", { waitUntil: "domcontentloaded" });
  const card = page.getByRole("region", { name: "Phone and email" });
  await card.getByRole("button", { name: "Change phone" }).click({ timeout: 25_000 });
  const dialog = page.getByRole("dialog");
  const password = dialog.getByLabel("Current password");
  const submit = dialog.getByRole("button", { name: "Continue" });
  await submit.click();
  await expectFieldError(password, "Current password is required.");
  await expect(password).toBeFocused();
  await password.fill(typed);
  await expectNoFieldError(password);
  await submit.click();
  await expectFieldError(password, "Current password is incorrect.");
  await expect(password).toBeFocused();
  await password.fill(`${typed}-again`);
  await expectNoFieldError(password);
  await submit.click();
  await expect(dialog.locator("#contact-change-form-error")).toHaveText("Too many attempts. Please try again later.");
  await expectNoFieldError(password);
  await expect(password).toHaveValue(`${typed}-again`);
  await expectFits(page);
});
