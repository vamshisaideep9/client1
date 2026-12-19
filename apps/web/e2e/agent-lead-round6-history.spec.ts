import { expect, test, type Page } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// User decision of 2026-12-18: the introducing Agent sees round 6 on their own
// leads. That covers progress with its "Needs review" flag and filter, the
// requested, sanctioned and final amounts, each disbursed loan with its
// cheques, a final amount still awaiting confirmation, and the new call
// outcomes. Synthetic fixtures only.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

const REVIEWED = "83000000-0000-4000-8000-000000000101";
const WORKING = "83000000-0000-4000-8000-000000000102";
const OPEN = "83000000-0000-4000-8000-000000000103";

function agentLead(id: string, name: string, patch: Record<string, unknown> = {}) {
  return {
    id,
    lead_ref: `LD-000001${id.slice(-2)}`,
    name,
    mobile: `+9198123001${id.slice(-2)}`,
    business_line: "loans",
    status: "working",
    requirement: null,
    registered: true,
    editable: false,
    resubmittable: false,
    resubmit_count: 0,
    reassign_count: 0,
    expires_at: "2027-01-10T00:00:00Z",
    expired_at: null,
    created_at: "2026-11-10T00:00:00Z",
    updated_at: "2026-11-10T00:00:00Z",
    eligibility: "eligible",
    eligibility_reason: null,
    eligibility_reason_label: null,
    facets: { loans: [], deals: [] },
    lead_progress: "open",
    needs_review: false,
    ...patch,
  };
}

const LEADS = [
  agentLead(REVIEWED, "Meera Nair", { status: "converted", lead_progress: "converted", needs_review: true }),
  agentLead(WORKING, "Ravi Teja", { lead_progress: "under_process" }),
  agentLead(OPEN, "Sana Khan", { status: "assigned", lead_progress: "open" }),
];

const CLOSED_LOAN = {
  id: "80000000-0000-4000-8000-000000000101",
  application_ref: "LN-00000101",
  product_label: "Home Loan",
  bank_name: "Canara Bank",
  status: "closed",
  amount_requested: "3000000.00",
  amount_sanctioned: "2500000.00",
  final_loan_amount: "1500000.00",
  final_amount_pending: false,
  disbursements: [
    {
      product: "Home Loan",
      bank: "Canara Bank",
      disbursed_on: "2026-11-20",
      kind: "bt_fresh",
      bt_amount: "1200000.00",
      direct_amount: "300000.00",
      bt_cheque: "deposited",
      direct_cheque: "deposited",
    },
  ],
  opened_at: "2026-11-02T06:00:00Z",
  closed_at: "2026-12-01T06:00:00Z",
  disbursed_at: "2026-11-20T06:00:00Z",
};

const PENDING_LOAN = {
  ...CLOSED_LOAN,
  id: "80000000-0000-4000-8000-000000000102",
  application_ref: "LN-00000102",
  product_label: "Loan Against Property",
  status: "disbursed",
  amount_requested: "900000.00",
  amount_sanctioned: "800000.00",
  final_loan_amount: null,
  final_amount_pending: true,
  disbursements: [
    {
      product: "Loan Against Property",
      bank: "Bank of a Very Long Regional Cooperative Name",
      disbursed_on: "2026-12-05",
      kind: "fresh",
      bt_amount: "0.00",
      direct_amount: "800000.00",
      bt_cheque: null,
      direct_cheque: "returned",
    },
  ],
  opened_at: "2026-11-25T06:00:00Z",
  closed_at: null,
  disbursed_at: "2026-12-05T06:00:00Z",
};

const CALLS = [
  ["number_not_exist", "Number now unreachable after closure", "2026-12-10T06:00:00Z"],
  ["not_connected", "Line dropped twice", "2026-12-09T06:00:00Z"],
  ["connected", "Happy with the disbursal", "2026-12-02T06:00:00Z"],
].map(([disposition, notes, created_at], index) => ({
  id: `87000000-0000-4000-8000-00000000010${index}`,
  disposition,
  interest_level: null,
  notes,
  follow_up_at: null,
  created_at,
  staff_name: "Tara Caller",
}));

function history(patch: Record<string, unknown> = {}) {
  return {
    lead_id: REVIEWED,
    status: "converted",
    created_at: "2026-11-01T06:00:00Z",
    applications: [CLOSED_LOAN, PENDING_LOAN],
    service_enquiries: [],
    deals: [],
    enquiries: [],
    site_visits: [],
    calls: CALLS,
    timeline: [],
    hidden_fields: [],
    ...patch,
  };
}

const path = (pathname: string) => (url: URL) => url.pathname === pathname;

async function signIn(page: Page, baseURL: string) {
  await mockMobileApi(page, "agent", "loans");
  await page.route(path("/api/v1/agent/leads"), (route) => route.fulfill({ json: LEADS }));
  await page.route(path("/api/v1/agent/lead-eligibility"), (route) =>
    route.fulfill({ json: { eligible: 3, not_eligible: 0, duplicate: 0, not_accepted: 0 } }),
  );
  await page.route(path("/api/v1/agent/lead-attempts"), (route) => route.fulfill({ json: { total: 0, attempts: [] } }));
  await page.route(path(`/api/v1/agent/leads/${REVIEWED}`), (route) => route.fulfill({ json: LEADS[0] }));
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
}

async function openLead(page: Page, baseURL: string, payload: Record<string, unknown>) {
  await signIn(page, baseURL);
  await page.route(path(`/api/v1/agent/leads/${REVIEWED}/history`), (route) => route.fulfill({ json: payload }));
  await page.goto(`/dashboard/leads/${REVIEWED}`, { waitUntil: "domcontentloaded" });
  const requests = page.getByRole("list", { name: "Applications and deals" });
  await expect(requests).toBeVisible();
  return requests.getByRole("listitem").filter({ has: page.getByText(/^LN-/) });
}

const leadRows = (page: Page) => page.getByRole("table", { name: "Introduced leads" }).locator("tbody tr");

async function expectNoSidewaysScroll(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
}

for (const width of [1440, 390]) {
  test.describe(`${width} px`, () => {
    test.beforeEach(async ({ page }) => {
      await page.setViewportSize({ width, height: width > 600 ? 1000 : 844 });
    });

    test("the Agent filters leads by progress and sees which need review", async ({ page, baseURL }, testInfo) => {
      await signIn(page, baseURL!);
      await page.goto("/dashboard/leads", { waitUntil: "domcontentloaded" });
      await expect(page.getByRole("heading", { name: "Leads", exact: true })).toBeVisible();
      await expect(leadRows(page)).toHaveCount(3);
      const meera = leadRows(page).filter({ hasText: "Meera Nair" });
      await expect(meera.getByTestId("lead-progress")).toHaveText("Converted");
      await expect(meera.getByTestId("lead-needs-review")).toContainText("Needs review");
      await expect(page.getByTestId("lead-needs-review")).toHaveCount(1);
      await expectNoSidewaysScroll(page);
      await page.screenshot({ path: testInfo.outputPath(`agent-progress-list-${width}.png`), fullPage: true });

      const more = page.getByRole("dialog", { name: "More filters" });
      for (const [option, name] of [
        ["Needs review", "Meera Nair"],
        ["Under Process", "Ravi Teja"],
      ] as const) {
        await page.getByRole("button", { name: "More filters" }).click();
        await more.getByRole("combobox", { name: "Filter by progress" }).click();
        await page.getByRole("option", { name: option, exact: true }).click();
        await page.keyboard.press("Escape");
        await expect(more).toHaveCount(0);
        await expect(leadRows(page)).toHaveCount(1);
        await expect(leadRows(page).first()).toContainText(name);
        await page.getByRole("button", { name: `Remove filter Progress: ${option}` }).click();
        await expect(leadRows(page)).toHaveCount(3);
      }

      // The choice lives in the URL, so a shared link opens the same view.
      await page.goto("/dashboard/leads?progress=needs_review", { waitUntil: "domcontentloaded" });
      await expect(leadRows(page)).toHaveCount(1);
      await expect(page.getByRole("button", { name: "Remove filter Progress: Needs review" })).toBeVisible();
    });

    test("the lead history shows amounts, disbursements and the new call outcomes", async ({ page, baseURL }, testInfo) => {
      const loans = await openLead(page, baseURL!, history());
      await expect(page.getByTestId("lead-needs-review")).toBeVisible();

      const closed = loans.filter({ hasText: "LN-00000101" });
      await expect(closed).toContainText("Requested ₹30,00,000");
      await expect(closed).toContainText("Sanctioned ₹25,00,000");
      await expect(closed).toContainText("Final loan amount ₹15,00,000");
      const closedDisbursements = closed.getByRole("list", { name: "Disbursements for Home Loan" });
      await expect(closedDisbursements).toContainText("Balance transfer and fresh funds");
      await expect(closedDisbursements).toContainText("Balance transfer ₹12,00,000 · Cheque deposited");
      await expect(closedDisbursements).toContainText("Direct ₹3,00,000 · Cheque deposited");
      await expect(closed).not.toContainText("awaiting confirmation");

      const pending = loans.filter({ hasText: "LN-00000102" });
      await expect(pending).toContainText("Final loan amount awaiting confirmation");
      await expect(pending).not.toContainText("Final loan amount ₹");
      const pendingDisbursements = pending.getByRole("list", { name: "Disbursements for Loan Against Property" });
      await expect(pendingDisbursements).toContainText("New loan");
      await expect(pendingDisbursements).toContainText("Direct ₹8,00,000 · Cheque returned");
      await expect(pendingDisbursements).not.toContainText("Balance transfer");

      const calls = page.locator("section").filter({ has: page.getByRole("heading", { name: "Calls", exact: true }) });
      await expect(calls).toContainText("Number does not exist");
      await expect(calls).toContainText("Not connected");
      await expect(calls).toContainText("Number now unreachable after closure");
      await expectNoSidewaysScroll(page);
      await page.screenshot({ path: testInfo.outputPath(`agent-round6-history-${width}.png`), fullPage: true });
    });

    test("hidden amounts leave the disbursement types and cheques", async ({ page, baseURL }, testInfo) => {
      const hide = (loan: typeof CLOSED_LOAN | typeof PENDING_LOAN) => ({
        ...loan,
        amount_requested: null,
        amount_sanctioned: null,
        final_loan_amount: null,
        final_amount_pending: null,
        disbursements: loan.disbursements.map((row) => ({ ...row, bt_amount: null, direct_amount: null })),
      });
      const loans = await openLead(
        page,
        baseURL!,
        history({ applications: [hide(CLOSED_LOAN), hide(PENDING_LOAN)], hidden_fields: ["deal_amount"] }),
      );
      await expect(page.getByText("Loan and deal amounts are hidden by your Admin.")).toBeVisible();
      await expect(loans.getByText(/₹/)).toHaveCount(0);
      await expect(loans.filter({ hasText: "LN-00000101" })).toContainText("Balance transfer · Cheque deposited");
      await expect(loans.filter({ hasText: "LN-00000102" })).toContainText("Direct · Cheque returned");
      await expect(loans.filter({ hasText: "LN-00000102" })).not.toContainText("awaiting confirmation");
      await expectNoSidewaysScroll(page);
      await page.screenshot({ path: testInfo.outputPath(`agent-round6-hidden-${width}.png`), fullPage: true });
    });
  });
}
