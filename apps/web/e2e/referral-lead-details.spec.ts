import { expect, test, type Page } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// Round 6 S13: the referred lead, loan status and final loan amount in the
// referring Client's "Details" dialog, and the final amount in the Agent's own
// lead detail. Synthetic fixtures only.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(60_000);

const CLOSED = "85000000-0000-4000-8000-000000000011";
const PENDING = "85000000-0000-4000-8000-000000000012";
const UNREGISTERED = "85000000-0000-4000-8000-000000000013";
const PROPERTY = "85000000-0000-4000-8000-000000000014";
const LEAD_ID = "20000000-0000-4000-8000-000000000021";

function referral(id: string, mobile: string, patch: Record<string, unknown> = {}) {
  return {
    id,
    referred_mobile_masked: mobile,
    business_line: null,
    conversion_status: "pending",
    bonus_amount_paise: null,
    converted_at: null,
    created_at: "2026-11-01T06:00:00Z",
    converted_item: null,
    eligibility: "eligible",
    eligibility_reason: null,
    eligibility_reason_label: null,
    ...patch,
  };
}

const ROWS = [
  referral(CLOSED, "***1111", {
    business_line: "loans",
    conversion_status: "paid",
    bonus_amount_paise: 50_000,
    converted_at: "2026-12-01T06:00:00Z",
    converted_item: { kind: "loan", title: "Home Loan", location: null, property_type: null, property_id: null },
  }),
  referral(PENDING, "***2222"),
  referral(UNREGISTERED, "***3333"),
  referral(PROPERTY, "***4444", {
    business_line: "real_estate",
    conversion_status: "accrued",
    bonus_amount_paise: 75_000,
    converted_at: "2026-11-20T06:00:00Z",
    converted_item: {
      kind: "property",
      title: "Lakeview 3BHK",
      location: "Gachibowli, Hyderabad",
      property_type: "Apartment",
      property_id: "86000000-0000-4000-8000-000000000099",
    },
  }),
];

const loan = {
  application_ref: "LN-00000012",
  product_label: "Home Loan",
  status: "closed",
  applied_at: "2026-11-02T06:00:00Z",
  submitted_at: "2026-11-05T06:00:00Z",
  approved_at: "2026-11-12T06:00:00Z",
  disbursed_at: "2026-11-20T06:00:00Z",
  closed_at: "2026-12-01T06:00:00Z",
  final_loan_amount: "2400000.50",
};

const lead = {
  lead_ref: "LD-00000042",
  business_line: "loans",
  product_label: "Home Loan",
  lead_progress: "converted",
};

const DETAILS: Record<string, Record<string, unknown>> = {
  [CLOSED]: { referred_name: "Meera Nair", lead_state: "available", lead, loan, bonus_paid_at: "2026-12-10T06:00:00Z" },
  [PENDING]: {
    referred_name: "Ravi Teja",
    lead_state: "available",
    lead: { ...lead, lead_ref: "LD-00000043", lead_progress: "under_process" },
    loan: {
      ...loan,
      application_ref: "LN-00000013",
      status: "sanctioned",
      disbursed_at: null,
      closed_at: null,
      final_loan_amount: null,
    },
    bonus_paid_at: null,
  },
  [UNREGISTERED]: { referred_name: null, lead_state: "not_registered", lead: null, loan: null, bonus_paid_at: null },
  [PROPERTY]: {
    referred_name: "Sana Khan",
    lead_state: "available",
    lead: { ...lead, lead_ref: "LD-00000044", business_line: "real_estate", product_label: null },
    loan: null,
    bonus_paid_at: null,
  },
};

const path = (pathname: string) => (url: URL) => url.pathname === pathname;

async function openReferrals(page: Page, baseURL: string) {
  await mockMobileApi(page, "client");
  await page.route(path("/api/v1/referrals/me"), (route) =>
    route.fulfill({
      json: {
        code: "AB12CD34",
        eligible: true,
        ineligible_reason: null,
        stats: { total: 4, pending: 2, converted: 0, accrued: 1, paid: 1, void: 0, accrued_amount_paise: 75_000, paid_amount_paise: 50_000 },
      },
    }),
  );
  await page.route(path("/api/v1/referrals"), (route) => route.fulfill({ json: { referrals: ROWS } }));
  await page.route(path("/api/v1/referrals/eligibility"), (route) =>
    route.fulfill({ json: { eligible: 4, not_eligible: 0, duplicate: 0, not_accepted: 0 } }),
  );
  await page.route(path("/api/v1/referrals/attempts"), (route) => route.fulfill({ json: { total: 0, attempts: [] } }));
  for (const row of ROWS) {
    await page.route(path(`/api/v1/referrals/${row.id}`), (route) =>
      route.fulfill({ json: { ...row, ...DETAILS[row.id] } }),
    );
  }
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
  await page.goto("/dashboard/referrals", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { name: "Referrals", exact: true })).toBeVisible();
}

async function openDetails(page: Page, mobile: string) {
  await page.locator("table tbody tr").filter({ hasText: mobile }).getByRole("button", { name: "Details" }).click();
  const dialog = page.getByRole("dialog", { name: `Referral ${mobile}` });
  await expect(dialog).toBeVisible();
  return dialog;
}

/** Neither the page nor the open dialog scrolls sideways. */
async function expectNoSidewaysScroll(page: Page) {
  const overflow = await page.evaluate(() => {
    const dialog = document.querySelector('[data-slot="dialog-content"]');
    return Math.max(
      document.documentElement.scrollWidth - window.innerWidth,
      dialog ? dialog.scrollWidth - dialog.clientWidth : 0,
    );
  });
  expect(overflow).toBeLessThanOrEqual(0);
}

for (const width of [1440, 390]) {
  test.describe(`${width} px`, () => {
    test.beforeEach(async ({ page }) => {
      await page.setViewportSize({ width, height: width > 600 ? 1000 : 844 });
    });

    test("a closed loan shows the lead, dates, final amount and paid bonus", async ({ page, baseURL }, testInfo) => {
      await openReferrals(page, baseURL!);
      const dialog = await openDetails(page, "***1111");
      const referred = dialog.getByRole("region", { name: "Referred lead" });
      await expect(referred).toContainText("Meera Nair");
      await expect(referred).toContainText("***1111");
      await expect(referred).toContainText("LD-00000042");
      await expect(referred).toContainText("Home Loan");
      await expect(referred.getByTestId("lead-progress")).toHaveText("Converted");

      const status = dialog.getByRole("region", { name: "Loan status" });
      await expect(status).toContainText("LN-00000012");
      for (const label of ["Applied", "Submitted to bank", "Approved", "Disbursed", "Closed"]) {
        await expect(status.getByText(label, { exact: true }).first()).toBeVisible();
      }
      await expect(status).toContainText("Final loan amount");
      await expect(status).toContainText("₹24,00,000.50");

      const reward = dialog.getByRole("region", { name: "Your referral bonus" });
      await expect(reward.getByRole("listitem").filter({ hasText: "(done)" })).toHaveCount(4);
      await expect(reward).toContainText("10 Dec 2026");
      await expect(reward).toContainText("₹500");
      await expectNoSidewaysScroll(page);
      await page.screenshot({ path: testInfo.outputPath(`referral-closed-${width}.png`) });
      await reward.scrollIntoViewIfNeeded();
      await page.screenshot({ path: testInfo.outputPath(`referral-closed-bonus-${width}.png`) });

      await page.keyboard.press("Escape");
      await expect(dialog).toBeHidden();
      await expect(
        page.locator("table tbody tr").filter({ hasText: "***1111" }).getByRole("button", { name: "Details" }),
      ).toBeFocused();
    });

    test("an open loan has no amount, and other states explain themselves", async ({ page, baseURL }, testInfo) => {
      await openReferrals(page, baseURL!);
      const open = await openDetails(page, "***2222");
      const status = open.getByRole("region", { name: "Loan status" });
      await expect(status).toContainText("Approved");
      await expect(status).toContainText("Shown once the loan is closed");
      await expect(open.getByText("₹")).toHaveCount(0);
      await expect(open).toContainText("Not earned yet");
      await page.screenshot({ path: testInfo.outputPath(`referral-open-${width}.png`) });
      await page.keyboard.press("Escape");

      const unregistered = await openDetails(page, "***3333");
      await expect(unregistered).toContainText("They have not registered yet");
      await expect(unregistered.getByRole("listitem").filter({ hasText: "(done)" })).toHaveCount(0);
      await expect(unregistered.getByRole("region", { name: "Loan status" })).toHaveCount(0);
      await page.screenshot({ path: testInfo.outputPath(`referral-not-registered-${width}.png`) });
      await page.keyboard.press("Escape");

      const property = await openDetails(page, "***4444");
      await expect(property).toContainText("Lakeview 3BHK");
      await expect(property.getByRole("link", { name: "View listing" })).toBeVisible();
      await expect(property).toContainText("LD-00000044");
      await expect(property).toContainText("Property deal closed");
      await expect(property.getByRole("region", { name: "Loan status" })).toHaveCount(0);
      await expectNoSidewaysScroll(page);
      await page.screenshot({ path: testInfo.outputPath(`referral-property-${width}.png`) });
    });

    test("the dialog loads, reports a failure and recovers on retry", async ({ page, baseURL }, testInfo) => {
      await openReferrals(page, baseURL!);
      let failing = true;
      let release = () => {};
      const held = new Promise<void>((resolve) => (release = resolve));
      await page.route(path(`/api/v1/referrals/${CLOSED}`), async (route) => {
        if (!failing) return route.fallback();
        await held;
        return route.fulfill({ status: 500, json: { detail: "boom" } });
      });
      const dialog = await openDetails(page, "***1111");
      await expect(dialog.getByRole("status")).toContainText("Loading lead details");
      // The bonus comes from the list, so it is already there.
      await expect(dialog.getByRole("region", { name: "Your referral bonus" })).toContainText("₹500");
      release();
      await expect(dialog.getByRole("button", { name: "Try again" })).toBeVisible();
      await expect(dialog).toContainText("Home Loan");
      await page.screenshot({ path: testInfo.outputPath(`referral-error-${width}.png`) });
      failing = false;
      await dialog.getByRole("button", { name: "Try again" }).click();
      await expect(dialog.getByRole("region", { name: "Referred lead" })).toContainText("Meera Nair");
    });

    test("the Agent sees the final amount on the closed loan only", async ({ page, baseURL }, testInfo) => {
      await mockMobileApi(page, "agent");
      await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
      await page.route(path(`/api/v1/agent/leads/${LEAD_ID}`), (route) =>
        route.fulfill({
          json: {
            id: LEAD_ID,
            lead_ref: "LD-00000042",
            name: "Meera Nair",
            mobile: "+919812345678",
            business_line: "loans",
            status: "converted",
            requirement: null,
            registered: true,
            editable: false,
            resubmittable: false,
            expires_at: null,
            expired_at: null,
            created_at: "2026-11-01T06:00:00Z",
            updated_at: "2026-12-01T06:00:00Z",
          },
        }),
      );
      const application = {
        id: "80000000-0000-4000-8000-000000000031",
        application_ref: "LN-00000012",
        product_label: "Home Loan",
        bank_name: "HDFC Bank",
        status: "closed",
        amount_requested: "3000000.00",
        amount_sanctioned: "2500000.00",
        final_loan_amount: "2400000.50",
        opened_at: "2026-11-02T06:00:00Z",
        closed_at: "2026-12-01T06:00:00Z",
        disbursed_at: "2026-11-20T06:00:00Z",
      };
      await page.route(path(`/api/v1/agent/leads/${LEAD_ID}/history`), (route) =>
        route.fulfill({
          json: {
            lead_id: LEAD_ID,
            status: "converted",
            created_at: "2026-11-01T06:00:00Z",
            applications: [
              application,
              {
                ...application,
                id: "80000000-0000-4000-8000-000000000032",
                application_ref: "LN-00000013",
                product_label: "Car Loan",
                status: "disbursed",
                amount_sanctioned: "700000.00",
                final_loan_amount: null,
                closed_at: null,
              },
            ],
            service_enquiries: [],
            deals: [],
            enquiries: [],
            site_visits: [],
            calls: [],
            timeline: [],
            hidden_fields: [],
          },
        }),
      );
      await page.goto(`/dashboard/leads/${LEAD_ID}`, { waitUntil: "domcontentloaded" });
      const items = page.getByRole("list", { name: "Applications and deals" }).getByRole("listitem");
      const closed = items.filter({ hasText: "LN-00000012" });
      await expect(closed).toContainText("Final loan amount ₹24,00,000.50");
      // Since 2026-12-18 the requested and sanctioned amounts stay next to it.
      await expect(closed).toContainText("Requested ₹30,00,000");
      await expect(closed).toContainText("Sanctioned ₹25,00,000");
      await expect(closed).toContainText("Closed");
      const open = items.filter({ hasText: "LN-00000013" });
      await expect(open).toContainText("Disbursed");
      await expect(open).not.toContainText("Final loan amount");
      await expectNoSidewaysScroll(page);
      await page.screenshot({ path: testInfo.outputPath(`agent-final-amount-${width}.png`), fullPage: true });
    });
  });
}
