import { expect, test, type Page } from "@playwright/test";

import { FIXTURE_ID, mockMobileApi } from "./helpers/mobile-fixtures";

// Synthetic fixtures only: one returning client with a finished loan and a new
// one on the same lead, calls filed per application, and client history.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

const LEAD_ID = "60000000-0000-4000-8000-000000000001";
const OLD_APP = "61000000-0000-4000-8000-000000000001";
const NEW_APP = "61000000-0000-4000-8000-000000000002";

function application(id: string, name: string, status: string, openedAt: string) {
  return {
    id,
    loan_type_id: FIXTURE_ID,
    loan_type_name: name,
    bank_id: null,
    bank_name: "HDFC Bank",
    amount_requested: "2500000.00",
    status,
    opened_at: openedAt,
    txns: [],
  };
}

function call(id: string, notes: string, request: { kind: string; id: string } | null) {
  return {
    id,
    lead_uuid: LEAD_ID,
    disposition: "connected",
    interest_level: "warm",
    notes,
    follow_up_at: null,
    created_at: "2026-11-12T10:00:00Z",
    request,
  };
}

async function mockWorkspace(page: Page) {
  await mockMobileApi(page, "telecaller");
  const posted: unknown[] = [];
  await page.route(`**/api/v1/telecaller/leads/${LEAD_ID}`, (route) =>
    route.fulfill({
      json: {
        id: LEAD_ID,
        name: "Ravi Kumar",
        mobile: "+919876543210",
        business_line: "loans",
        status: "working",
        requirement: null,
        last_disposition: "connected",
        next_follow_up_at: null,
        created_at: "2026-01-10T09:00:00Z",
        updated_at: "2026-11-13T09:00:00Z",
        latest_request: {
          kind: "loan_application",
          id: NEW_APP,
          title: "Home Loan",
          status: "submitted_to_bank",
          applied_at: "2026-11-10T05:15:00Z",
        },
        activities: [
          call("a1", "Asked about the new home loan rate", { kind: "loan_application", id: NEW_APP }),
          call("a2", "Old car loan disbursed, thanked client", {
            kind: "loan_application",
            id: OLD_APP,
          }),
          call("a3", "General catch-up call", null),
        ],
        loan_applications: [
          application(NEW_APP, "Home Loan", "submitted_to_bank", "2026-11-10T05:15:00Z"),
          application(OLD_APP, "Car Loan", "disbursed", "2026-02-01T06:00:00Z"),
        ],
        financial_enquiries: [],
        property_enquiries: [],
        site_visits: [],
        property_deals: [],
        tasks: [],
      },
    }),
  );
  await page.route(`**/api/v1/telecaller/leads/${LEAD_ID}/activities`, async (route) => {
    posted.push(route.request().postDataJSON());
    await route.fulfill({ status: 201, json: call("a4", "logged", null) });
  });
  await page.route(`**/api/v1/telecaller/leads/${LEAD_ID}/client-history`, (route) =>
    route.fulfill({
      json: {
        business_line: "loans",
        leads: [
          {
            lead_id: LEAD_ID,
            status: "working",
            created_at: "2026-01-10T09:00:00Z",
            requests: [
              {
                kind: "loan_application",
                id: NEW_APP,
                title: "Home Loan",
                status: "submitted_to_bank",
                applied_at: "2026-11-10T05:15:00Z",
              },
            ],
            activities: [call("a1", "Asked about the new home loan rate", null)],
          },
          {
            lead_id: "60000000-0000-4000-8000-000000000009",
            status: "closed",
            created_at: "2025-06-01T09:00:00Z",
            requests: [],
            activities: [call("h1", "Earlier journey: client not interested then", null)],
          },
        ],
      },
    }),
  );
  return posted;
}

async function openLead(page: Page, baseURL: string, width = 1440, leadId = LEAD_ID) {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL }]);
  await page.setViewportSize({ width, height: 900 });
  await page.goto(`/dashboard/leads/${leadId}`, { waitUntil: "domcontentloaded" });
}

// --- Round 5 (items 11, 12): lead lifecycle rules ---------------------------

const RULES_LEAD = "60000000-0000-4000-8000-000000000021";
const RULES_APP = "61000000-0000-4000-8000-000000000021";
const CLOSED_TEXT = "This lead is closed. It can't be changed or reopened.";
// Round 6 S10b: a negative latest call refuses only Convert.
const NOT_INTERESTED =
  "The last decisive call was Not interested. Before converting, log a connected call or a callback request.";
const OPEN_WORK = "LN-00000012 is still in progress. Finish or close it first.";

type Lifecycle = {
  read_only: boolean;
  status_choices: { status: string; allowed: boolean; reason: string | null }[];
};

function rulesLead(status: string, lifecycle: Lifecycle, lastDisposition = "connected") {
  return {
    id: RULES_LEAD,
    lead_ref: "LD-00000021",
    name: "Meena Iyer",
    mobile: "+919812345678",
    business_line: "loans",
    status,
    requirement: null,
    last_disposition: lastDisposition,
    next_follow_up_at: null,
    created_at: "2026-10-01T09:00:00Z",
    updated_at: "2026-12-10T09:00:00Z",
    latest_request: {
      kind: "loan_application",
      id: RULES_APP,
      title: "Home Loan",
      status: "disbursed",
      applied_at: "2026-10-05T05:15:00Z",
    },
    activities: [{ ...call("r1", "Client said no for now", null), disposition: lastDisposition }],
    loan_applications: [application(RULES_APP, "Home Loan", "disbursed", "2026-10-05T05:15:00Z")],
    financial_enquiries: [],
    property_enquiries: [],
    site_visits: [],
    property_deals: [],
    tasks: [],
    lifecycle,
    lead_progress: "under_process",
  };
}

async function mockRulesLead(
  page: Page,
  lead: ReturnType<typeof rulesLead>,
  patchReply: { status: number; json: unknown } = { status: 200, json: lead },
) {
  await mockMobileApi(page, "telecaller");
  const writes: { method: string; path: string; body: unknown }[] = [];
  await page.route(`**/api/v1/telecaller/leads/${RULES_LEAD}**`, async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (request.method() !== "GET") {
      writes.push({ method: request.method(), path, body: request.postDataJSON() });
      return route.fulfill(patchReply);
    }
    if (path.endsWith("/client-history")) {
      return route.fulfill({ json: { business_line: "loans", leads: [] } });
    }
    return route.fulfill({ json: lead });
  });
  return writes;
}

test("a closed lead is read-only for its telecaller", async ({ page, baseURL }, testInfo) => {
  const writes = await mockRulesLead(page, rulesLead("closed", { read_only: true, status_choices: [] }));
  await openLead(page, baseURL!, 1440, RULES_LEAD);

  await expect(page.getByTestId("lead-closed-notice")).toHaveText(CLOSED_TEXT);
  // The record stays readable…
  await expect(page.getByRole("heading", { name: "Home Loan" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Full call log" })).toBeVisible();
  // …but nothing on it can change.
  await expect(page.getByRole("group", { name: "Change lead status" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Log a call" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Log call" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Raise field task" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Application progress" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Add transaction" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Field tasks" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("closed-lead-1440.png"), fullPage: true });
  expect(writes).toEqual([]);
});

test("a Not interested lead keeps Convert disabled with the reason and can be closed", async ({ page, baseURL }, testInfo) => {
  const lead = rulesLead(
    "working",
    {
      read_only: false,
      status_choices: [
        { status: "converted", allowed: false, reason: NOT_INTERESTED },
        { status: "closed", allowed: true, reason: null },
      ],
    },
    "not_interested",
  );
  const writes = await mockRulesLead(page, lead, { status: 200, json: { ...lead, status: "closed" } });
  await openLead(page, baseURL!, 1440, RULES_LEAD);

  // The derived progress sits beside the workflow status (round 6 S10b).
  await expect(page.getByTestId("lead-progress")).toHaveText("Under Process");
  const group = page.getByRole("group", { name: "Change lead status" });
  await expect(group.getByRole("button", { name: "Working" })).toHaveAttribute("aria-pressed", "true");
  const convert = group.getByRole("button", { name: "Converted" });
  await expect(convert).toBeDisabled();
  await expect(convert).toHaveAccessibleDescription(NOT_INTERESTED);
  await expect(page.getByTestId("lead-status-reason")).toHaveText(NOT_INTERESTED);
  // Calls can still be logged for follow-up.
  await expect(page.getByRole("button", { name: "Log call" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("not-interested-lead-1440.png") });
  expect(writes).toEqual([]);

  // Closing as not converted is allowed now.
  const close = group.getByRole("button", { name: "Closed" });
  await expect(close).toBeEnabled();
  await close.click();
  await expect.poll(() => writes.map((write) => write.body)).toEqual([{ status: "closed" }]);
});

test("a converted lead offers only Close and shows why closing was refused", async ({ page, baseURL }) => {
  const writes = await mockRulesLead(
    page,
    rulesLead("converted", {
      read_only: false,
      status_choices: [{ status: "closed", allowed: true, reason: null }],
    }),
    { status: 409, json: { detail: OPEN_WORK } },
  );
  await openLead(page, baseURL!, 1440, RULES_LEAD);

  const group = page.getByRole("group", { name: "Change lead status" });
  await expect(group.getByRole("button")).toHaveText(["Converted", "Closed"]);
  await group.getByRole("button", { name: "Closed" }).click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0]).toEqual({
    method: "PATCH",
    path: `/api/v1/telecaller/leads/${RULES_LEAD}`,
    body: { status: "closed" },
  });
  const statusPanel = page.locator("section", { has: page.getByRole("heading", { name: "Lead status" }) });
  await expect(statusPanel.getByRole("alert")).toHaveText(OPEN_WORK);
});

test("a returning client's applications are worked separately", async ({ page, baseURL }) => {
  const posted = await mockWorkspace(page);
  await openLead(page, baseURL!);

  const list = page.getByRole("region", { name: "Applications & requests" }).or(
    page.locator("section", { has: page.getByRole("heading", { name: "Applications & requests" }) }),
  );
  const current = list.getByRole("button", { name: /Home Loan/ });
  await expect(current).toHaveAttribute("aria-pressed", "true");
  await expect(current).toContainText("Applied");
  await expect(current).toContainText("2026");

  // The finished loan is folded away and its calls are not mixed in.
  await expect(list.getByText("Previous applications (1)")).toBeVisible();
  const calls = page.locator("section", { has: page.getByRole("heading", { name: "Calls about this request" }) });
  await expect(calls.getByText("Asked about the new home loan rate")).toBeVisible();
  await expect(calls.getByText("Old car loan disbursed, thanked client")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Car Loan" })).toHaveCount(0);

  await list.getByText("Previous applications (1)").click();
  await list.getByRole("button", { name: /Car Loan/ }).click();
  await expect(calls.getByText("Old car loan disbursed, thanked client")).toBeVisible();
  await expect(calls.getByText("Asked about the new home loan rate")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Car Loan" })).toBeVisible();

  // A new call defaults to the application being worked on.
  await expect(page.locator("#lead-call-about")).toContainText("Car Loan");
  await page.locator("#lead-call-disposition").click();
  await page.getByRole("option", { name: "Busy" }).click();
  await page.getByRole("button", { name: "Log call" }).click();
  await expect.poll(() => posted.length).toBe(1);
  expect(posted[0]).toMatchObject({ disposition: "busy", request: { kind: "loan_application", id: OLD_APP } });
});

test("full-screen call log filters by application and general calls", async ({ page, baseURL }, testInfo) => {
  await mockWorkspace(page);
  await openLead(page, baseURL!);

  await page.getByRole("button", { name: "Full call log" }).click();
  const dialog = page.getByRole("dialog", { name: "Call log" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("radio", { name: /All calls/ }).click();
  await expect(dialog.getByText("General catch-up call")).toBeVisible();
  await expect(dialog.getByText("Old car loan disbursed, thanked client")).toBeVisible();
  await dialog.getByRole("radio", { name: /General/ }).click();
  await expect(dialog.getByText("General catch-up call")).toBeVisible();
  await expect(dialog.getByText("Asked about the new home loan rate")).toHaveCount(0);
  const box = (await dialog.boundingBox())!;
  expect(box.width).toBeGreaterThan(1300);
  await page.screenshot({ path: testInfo.outputPath("call-log-full.png") });
});

test("client history shows every journey with this telecaller", async ({ page, baseURL }) => {
  await mockWorkspace(page);
  await openLead(page, baseURL!);

  await page.getByRole("button", { name: "Client history" }).click();
  const dialog = page.getByRole("dialog", { name: /client history/ });
  await expect(dialog.getByRole("heading", { name: "Current journey" })).toBeVisible();
  await expect(dialog.getByRole("heading", { name: "Earlier journey 1" })).toBeVisible();
  await expect(dialog.getByText("Earlier journey: client not interested then")).toBeVisible();
});

test("the workspace fits a 360px phone", async ({ page, baseURL }, testInfo) => {
  await mockWorkspace(page);
  await openLead(page, baseURL!, 360);
  await expect(page.getByRole("button", { name: /Home Loan/ })).toBeVisible();
  // The call form says which application the call will be filed against.
  await expect(page.locator("#lead-call-about")).toContainText("Home Loan");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await page.screenshot({ path: testInfo.outputPath("workspace-360.png"), fullPage: true });
});

// --- Round 5 (item 5): a property deal from start to end -------------------

const RE_LEAD = "60000000-0000-4000-8000-000000000031";
const RE_DEAL = "62000000-0000-4000-8000-000000000031";
const RE_VISIT = "63000000-0000-4000-8000-000000000031";

function realEstateLead() {
  return {
    id: RE_LEAD,
    lead_ref: "LD-00000031",
    name: "Kiran Rao",
    mobile: "+919900112233",
    business_line: "real_estate",
    status: "working",
    requirement: null,
    last_disposition: "connected",
    next_follow_up_at: null,
    created_at: "2026-10-01T09:00:00Z",
    updated_at: "2026-12-10T09:00:00Z",
    latest_request: {
      kind: "property_deal",
      id: RE_DEAL,
      title: "Skyline Heights",
      status: "booked",
      applied_at: "2026-11-01T05:00:00Z",
    },
    activities: [],
    loan_applications: [],
    financial_enquiries: [],
    property_enquiries: [],
    site_visits: [],
    property_deals: [
      {
        id: RE_DEAL,
        deal_ref: "RE-00000031",
        property_title: "Skyline Heights",
        property_location: "Kondapur, Hyderabad",
        price_quoted: "9500000.00",
        booking_amount: "250000.00",
        status: "booked",
        site_visit_uuid: RE_VISIT,
        opened_at: "2026-11-01T05:00:00Z",
        closed_at: null,
      },
    ],
    tasks: [],
    lifecycle: { read_only: false, status_choices: [] },
  };
}

const RE_DEAL_DETAIL = {
  id: RE_DEAL,
  deal_ref: "RE-00000031",
  lead_uuid: RE_LEAD,
  status: "booked",
  opened_at: "2026-11-01T05:00:00Z",
  closed_at: null,
  price_quoted: "9500000.00",
  booking_amount: "250000.00",
  listing: {
    id: "64000000-0000-4000-8000-000000000031",
    title: "Skyline Heights",
    location: "Kondapur, Hyderabad",
    type: "Apartment",
    price_display: "₹95 L",
    listing_intent: "sale",
    category: "apartments",
    property_subtype: null,
    bhk: 3,
    area_sqft: 1650,
    furnishing: "semi",
    construction_status: "ready",
    developer_name: null,
    meta: null,
    cover_image_url: null,
  },
  enquiries: [],
  site_visits: [
    {
      id: RE_VISIT,
      property_ref: "64000000-0000-4000-8000-000000000031",
      title: "Skyline Heights",
      locality: "Kondapur",
      city: "Hyderabad",
      preferred_date: "2026-11-05",
      preferred_time_slot: "morning",
      status: "done",
      created_at: "2026-10-30T05:00:00Z",
      pickup: {
        status: "completed",
        scheduled_at: "2026-11-05T04:00:00Z",
        completed_at: "2026-11-05T05:30:00Z",
        cancelled_at: null,
      },
    },
  ],
  timeline: [
    { from_status: null, status: "new", at: "2026-11-01T05:00:00Z", actor_role: "telecaller", source: "live" },
    {
      from_status: "new",
      status: "site_visit_done",
      at: "2026-11-05T09:00:00Z",
      actor_role: "telecaller",
      source: "live",
    },
    {
      from_status: "site_visit_done",
      status: "booked",
      at: "2026-11-09T09:00:00Z",
      actor_role: "admin",
      reason: "Token paid at the site office",
      source: "live",
    },
  ],
  tasks: [],
  activities: [
    {
      ...call("re1", "Confirmed the booking date", { kind: "property_deal", id: RE_DEAL }),
      lead_uuid: RE_LEAD,
    },
  ],
};

async function mockRealEstateLead(page: Page, detail: { status: number; json: unknown }) {
  await mockMobileApi(page, "telecaller", "real_estate");
  const dealReads: string[] = [];
  await page.route(`**/api/v1/telecaller/leads/${RE_LEAD}**`, (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/client-history")) {
      return route.fulfill({ json: { business_line: "real_estate", leads: [] } });
    }
    return route.fulfill({ json: realEstateLead() });
  });
  await page.route(`**/api/v1/telecaller/property-deals/${RE_DEAL}`, (route) => {
    dealReads.push(route.request().method());
    return route.fulfill(detail);
  });
  return dealReads;
}

test("View full deal opens the deal from start to end", async ({ page, baseURL }, testInfo) => {
  const dealReads = await mockRealEstateLead(page, { status: 200, json: RE_DEAL_DETAIL });
  await openLead(page, baseURL!, 1440, RE_LEAD);

  const trigger = page.getByRole("button", { name: "View full deal" });
  await trigger.click();
  const dialog = page.getByRole("dialog", { name: "Skyline Heights · full deal" });
  await expect(dialog).toBeVisible();
  for (const name of ["Property", "Enquiry & site visits", "Stage timeline", "Money", "Tasks", "Calls"]) {
    await expect(dialog.getByRole("heading", { name, exact: true })).toBeVisible();
  }
  await expect(dialog.getByText("Pickup completed")).toBeVisible();
  const stages = dialog.getByRole("list", { name: "Stage timeline" }).getByRole("listitem");
  await expect(stages).toHaveCount(3);
  await expect(stages.nth(0)).toContainText("New");
  await expect(stages.nth(2)).toContainText("Booked");
  await expect(stages.nth(2)).toContainText("Reason: Token paid at the site office");
  await expect(dialog.getByText("₹95,00,000")).toBeVisible();
  await expect(dialog.getByText("Confirmed the booking date")).toBeVisible();
  // Read-only: nothing in the dialog changes the deal.
  await expect(dialog.getByRole("button", { name: /Update|Save/ })).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("full-deal-1440.png") });

  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(trigger).toBeFocused();
  expect(dealReads.every((method) => method === "GET")).toBe(true);
});

test("View full deal says when the deal is no longer available", async ({ page, baseURL }) => {
  await mockRealEstateLead(page, { status: 404, json: { detail: "Property deal not found." } });
  await openLead(page, baseURL!, 1440, RE_LEAD);

  await page.getByRole("button", { name: "View full deal" }).click();
  const dialog = page.getByRole("dialog", { name: "Skyline Heights · full deal" });
  await expect(dialog.getByText("This deal is no longer available.")).toBeVisible();
  await expect(dialog.getByRole("heading", { name: "Stage timeline" })).toHaveCount(0);
});

// Synthetic intake and payment records. The browser must send only the edited section.
test("loan information validates nested fields and counts a credit card once at 360px",async({page,baseURL},testInfo)=>{
  const lead=rulesLead("working",{read_only:false,status_choices:[]});
  lead.lead_progress="open";
  lead.loan_applications[0].status=lead.latest_request.status="contacted";
  await mockRulesLead(page,lead);
  const requests: unknown[]=[];
  await page.route("**/api/v1/telecaller/loan-applications/"+RULES_APP,async route=>{
    requests.push(route.request().postDataJSON());
    if(requests.length===1) return route.fulfill({status:422,json:{detail:[
      {loc:["body","information","employment","salaried","pin"],msg:"Check your work PIN."}
    ]}});
    return route.fulfill({json:{}});
  });
  await openLead(page,baseURL!,360,RULES_LEAD);
  await page.getByText(/Loan information · Complete/).click();
  const save=page.getByRole("button",{name:"Save loan information"});
  await save.click();
  await expect(page.getByLabel("Gender")).toBeFocused();
  await page.getByLabel("Employment type").selectOption("self_employed");
  await expect(page.getByLabel(/GST turnover/)).toHaveCount(6);
  await expect(page.getByLabel(/ITR income/)).toHaveCount(2);
  await page.getByLabel("Employment type").selectOption("salaried");
  await page.getByRole("button",{name:"Add loan or card"}).click();
  await page.getByLabel("Loan or card type").selectOption("cc");
  const field=(key:string)=>page.locator('[name="information.'+key+'"]');
  for(const [key,val] of Object.entries({
    gender:"Female",marital_status:"Single",qualification:"Graduate",dob:"1990-02-02",
    address:"Sample address",pin:"500001","employment.employer":"Example",
    "employment.net_monthly_salary":"35000","employment.total_months":"4",
    "employment.location":"Sample","employment.pin":"50001",
    "debts.0.bank":"Example","debts.0.outstanding":"123.25","debts.0.emi":"100.15"
  }))await field(key).fill(val);
  await field("employment.total_months.months").selectOption("3");
  await expect(page.getByText("Outstanding ₹123.25 · Monthly EMI ₹100.15")).toBeVisible();
  await save.click();
  await expect(field("employment.pin")).toBeFocused();
  await expect(page.getByText("Check your work PIN.")).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await page.screenshot({path:testInfo.outputPath("intake.png")});
  await field("employment.pin").fill("500001");
  await save.click();
  await expect.poll(()=>requests.length).toBe(2);
  expect(requests[1]).toMatchObject({information:{employment:{total_months:51},debts:[{kind:"cc",emi:"100.15"}]}});
});

test("disbursement review locks a returned cheque until replacement and confirmation",async({page,baseURL},testInfo)=>{
  const lead=rulesLead("working",{read_only:false,status_choices:[]});
  const app=lead.loan_applications[0];
  app.status=lead.latest_request.status="agreement_submitted_to_bank";
  Object.assign(app,{bank_id:FIXTURE_ID,amount_sanctioned:"18000.00"});
  await mockRulesLead(page,lead);
  const requests: unknown[]=[];
  await page.route("**/api/v1/telecaller/loan-applications/"+RULES_APP,async route=>{
    const body=route.request().postDataJSON();
    requests.push(body);
    app.status=lead.latest_request.status=body.status;
    Object.assign(app,{details:{disbursements:body.disbursements,pending_confirmation:body.status==="disbursed", final_loan_amount:body.final_loan_amount}});
    return route.fulfill({json:{}});
  });
  await openLead(page,baseURL!,1440,RULES_LEAD);
  const status=page.locator("#loan-progress-status-"+RULES_APP);
  await status.click();
  await page.getByRole("option",{name:"Disbursed",exact:true}).click();
  await page.getByLabel("Disbursement type").selectOption("bt_fresh");
  await page.getByLabel("Disbursement date").fill("2026-01-02");
  await page.getByLabel("Annual interest (%)",{exact:true}).fill("8.5");
  await page.getByLabel("Tenure in months").fill("36");
  await page.getByLabel("Balance transfer amount").fill("10000.10");
  await page.getByLabel("Direct amount").fill("1000.20");
  await page.getByLabel("Balance transfer cheque").selectOption("deposited");
  await page.getByLabel("Direct cheque").selectOption("returned");
  const save=page.getByRole("button",{name:"Save changes",exact:true});
  await page.getByLabel("Direct amount").fill("1e3");
  await save.click();
  await expect(page.getByLabel("Direct amount")).toBeFocused();
  await page.getByLabel("Direct amount").fill("1000.20");
  await save.click();
  const dialog=page.getByRole("dialog",{name:"Review disbursements"});
  await expect(dialog).toContainText("Total ₹11000.30");
  expect(requests).toHaveLength(0);
  await page.screenshot({path:testInfo.outputPath("review.png")});
  await dialog.getByRole("button",{name:"Save disbursements"}).click();
  await expect(page.getByText(/Disbursements · confirmation pending/)).toBeVisible();
  await status.click();
  await page.getByRole("option",{name:"Closed",exact:true}).click();
  const confirm=page.getByLabel(/Confirm final loan amount/);
  await expect(confirm).toBeDisabled();
  await expect(page.getByLabel("Direct amount")).toBeDisabled();
  await save.click();
  await expect(page.getByText("Record each deposited replacement before closing.")).toBeVisible();
  await page.getByLabel("Direct cheque").selectOption("deposited");
  await save.click();
  await expect(page.getByText("Confirm the final loan amount to close this application.")).toBeVisible();
  expect(requests).toHaveLength(1);
  await confirm.check();
  await save.click();
  await expect(page.getByText("Final loan amount ₹11000.30")).toBeVisible();
  expect(requests[1]).toMatchObject({status:"closed",final_loan_amount:"11000.30",disbursements:[{direct_cheque:"deposited"}]});
});
