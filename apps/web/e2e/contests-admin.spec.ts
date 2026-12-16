import { expect, test, type Page } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// Synthetic fixtures only (CS-027): Sub Admin contest authoring and the
// platform Admin's approval, winners and prize desk. No live backend.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

const NOW = "2026-11-17T09:30:00Z";
const DRAFT = "50000000-0000-4000-8000-000000000001";
const PENDING = "50000000-0000-4000-8000-000000000002";
const FINAL = "50000000-0000-4000-8000-000000000003";
const AGENT_RESULT = "60000000-0000-4000-8000-000000000001";
const STAFF_RESULT = "60000000-0000-4000-8000-000000000002";
const SELF = "50000000-0000-4000-8000-000000000004";
const TEAM = "90000000-0000-4000-8000-000000000001";
// A Sub Admin on legacy access: company contests only (no team of their own).
const LEGACY_AUTHORING = { company_funding: true, self_funding: false, teams: [] };

function contest(id: string, status: string, overrides: Record<string, unknown> = {}) {
  return {
    id,
    title: "Personal loan sprint",
    description: "Disburse personal loans this month.",
    terms: "Prizes are paid after the end date.",
    business_line: "loans",
    audience: "agent",
    team_member_role: null,
    metric: "amount",
    criteria: {
      version: 1,
      loans: {
        loan_type_ids: [],
        bank_ids: [],
        counted_stage: "disbursed",
        count_at_least: 1,
        count_at_most: 5,
        amount_at_least_paise: 500000000,
        case_amount_min_paise: null,
        case_amount_max_paise: null,
      },
      real_estate: null,
      activity: null,
      eligibility: { min_tenure_days: 0, kyc_verified: true },
    },
    win_mode: "threshold",
    top_n: null,
    prize_paise: 1000000,
    manager_prize_paise: null,
    member_prize_paise: null,
    member_min_contribution: null,
    budget_cap_paise: null,
    starts_on: "2026-12-01",
    ends_on: "2026-12-31",
    status,
    created_by_uuid: "70000000-0000-4000-8000-000000000001",
    created_by_name: "Meera Rao",
    is_mine: true,
    submitted_at: null,
    checker_name: null,
    reviewed_at: null,
    review_note: null,
    live_at: null,
    ended_at: null,
    finalized_at: null,
    cancelled_at: null,
    cancel_reason: null,
    version: 1,
    created_at: NOW,
    updated_at: NOW,
    ...overrides,
  };
}

function standingRow(overrides: Record<string, unknown>) {
  return {
    result_id: AGENT_RESULT,
    kind: "individual",
    participant_type: "agent",
    agent_profile_uuid: "80000000-0000-4000-8000-000000000001",
    name: "Asha Rao",
    team_name: null,
    rank: 1,
    metric_value: 650000000,
    achieved_count: 4,
    achieved_amount_paise: 650000000,
    progress: { count: 4, amount_paise: 650000000 },
    qualified: true,
    won: true,
    prize_paise: 1000000,
    excluded_reason: null,
    payment_status: "unpaid",
    payout_uuid: null,
    paid_reference: null,
    paid_marked_at: null,
    ...overrides,
  };
}

async function expectNoHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(1);
}

test("a Sub Admin drafts a contest, sees the at-most rule and submits it", async ({ page, baseURL }) => {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "sub_admin");
  const bodies: Record<string, unknown>[] = [];
  let rows = [contest(DRAFT, "draft", { title: "Existing draft" })];
  await page.route("**/api/v1/loans/banks", (route) => route.fulfill({ json: { banks: [] } }));
  await page.route("**/api/v1/contests**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (url.pathname.endsWith("/authoring-options")) return route.fulfill({ json: LEGACY_AUTHORING });
    if (url.pathname === "/api/v1/contests" && method === "GET") {
      return route.fulfill({ json: { contests: rows, total: rows.length } });
    }
    if (url.pathname === "/api/v1/contests" && method === "POST") {
      const body = route.request().postDataJSON() as Record<string, unknown>;
      bodies.push(body);
      const created = contest(PENDING, "draft", { ...body, criteria: body.criteria });
      rows = [created, ...rows];
      return route.fulfill({ status: 201, json: created });
    }
    if (url.pathname.endsWith("/submit")) {
      rows = rows.map((row) => (row.id === PENDING ? { ...row, status: "pending_approval" } : row));
      return route.fulfill({ json: rows.find((row) => row.id === PENDING) });
    }
    return route.fallback();
  });

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/contests", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { name: "Contests", exact: true })).toBeVisible();
  await expect(page.getByText("Existing draft")).toBeVisible();

  await page.getByRole("button", { name: "New contest" }).click();
  const dialog = page.getByRole("dialog", { name: "New contest" });
  await dialog.getByLabel("Title").fill("December disbursals");
  await dialog.getByLabel("Cases, at most (optional)").fill("5");
  await dialog.getByLabel("Prize per winner").fill("10000");
  await dialog.getByRole("button", { name: "Save draft" }).click();
  await expect(dialog.getByText(/rewards doing less/)).toBeVisible();
  expect(bodies).toHaveLength(0);

  await dialog.getByLabel("Cases, at least").fill("1");
  await dialog.getByLabel("Total amount, at least").fill("50,00,000");
  await dialog.getByRole("button", { name: "Save draft" }).click();
  await expect.poll(() => bodies.length).toBe(1);
  expect(bodies[0]).toMatchObject({
    title: "December disbursals",
    audience: "agent",
    prize_paise: 1000000,
    criteria: { version: 1, loans: { count_at_least: 1, count_at_most: 5, amount_at_least_paise: 500000000 } },
  });

  const detail = page.getByRole("dialog", { name: /December disbursals/ });
  await expect(detail.getByText("Each winner gets ₹10,000.")).toBeVisible();
  await detail.getByRole("button", { name: "Submit for approval" }).click();
  await expect(page.getByText("Submitted for approval")).toBeVisible();

  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 390, height: 844 });
  await expectNoHorizontalOverflow(page);
});

test("server rule errors show under their inputs; only the rest reach the toast", async ({ page, baseURL }) => {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "sub_admin");
  const located = {
    status: 422,
    json: {
      detail: [
        { loc: ["body", "budget_cap_paise"], msg: "The budget cap is below a single prize.", type: "value_error" },
        {
          loc: ["body", "criteria", "loans", "case_amount_max_paise"],
          msg: "The per-case maximum amount is below the minimum.",
          type: "value_error",
        },
      ],
    },
  };
  const formLevel = {
    status: 422,
    json: { detail: [{ loc: ["body", "criteria"], msg: "Contest criteria require an explicit version.", type: "value_error" }] },
  };
  let posts = 0;
  await page.route("**/api/v1/loans/banks", (route) => route.fulfill({ json: { banks: [] } }));
  await page.route("**/api/v1/contests**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (url.pathname.endsWith("/authoring-options")) return route.fulfill({ json: LEGACY_AUTHORING });
    if (url.pathname === "/api/v1/contests" && method === "GET") {
      return route.fulfill({ json: { contests: [], total: 0 } });
    }
    if (url.pathname === "/api/v1/contests" && method === "POST") {
      posts += 1;
      return route.fulfill(posts === 1 ? located : formLevel);
    }
    return route.fallback();
  });

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/contests", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "New contest" }).click();
  const dialog = page.getByRole("dialog", { name: "New contest" });
  await dialog.getByLabel("Title").fill("December disbursals");
  await dialog.getByLabel("Each case at most").fill("100");
  await dialog.getByLabel("Cases, at least").fill("1");
  await dialog.getByLabel("Prize per winner").fill("10000");
  await dialog.getByLabel("Budget cap (optional)").fill("5000");
  await dialog.getByRole("button", { name: "Save draft" }).click();

  const caseMax = dialog.getByLabel("Each case at most");
  const cap = dialog.getByLabel("Budget cap (optional)");
  await expect(caseMax).toHaveAttribute("aria-invalid", "true");
  await expect(caseMax).toHaveAccessibleDescription("The per-case maximum amount is below the minimum.");
  await expect(cap).toHaveAttribute("aria-invalid", "true");
  await expect(cap).toHaveAccessibleDescription("The budget cap is below a single prize.");
  await expect(dialog.getByText("The budget cap is below a single prize.")).toBeVisible();
  await expect(caseMax).toBeFocused();
  await expect(page.getByText("Could not save the contest")).toHaveCount(0);

  // Editing an input clears its error; an error with no input goes to the toast.
  await caseMax.fill("200");
  await expect(caseMax).not.toHaveAttribute("aria-invalid", "true");
  await dialog.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByText("Could not save the contest")).toBeVisible();
  await expect(page.getByText("Contest criteria require an explicit version.")).toBeVisible();
  await expect(cap).not.toHaveAttribute("aria-invalid", "true");
  expect(posts).toBe(2);
});

test("the Admin approves, confirms winners and pays or records prizes", async ({ page, baseURL }) => {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "admin");
  const calls: string[] = [];
  let rows = [
    contest(PENDING, "pending_approval", { is_mine: false, title: "December disbursals" }),
    contest(FINAL, "finalized", {
      is_mine: false,
      title: "November sprint",
      audience: "team",
      team_member_role: "telecaller",
      metric: "calls_logged",
      criteria: { version: 1, loans: null, real_estate: null, activity: { calls_logged_at_least: 100 }, eligibility: { min_tenure_days: 0, kyc_verified: false } },
      prize_paise: null,
      manager_prize_paise: 500000,
      member_prize_paise: 100000,
      member_min_contribution: 40,
      checker_name: "Arun Admin",
    }),
  ];
  await page.route("**/api/v1/contests**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    calls.push(`${method} ${url.pathname}`);
    if (url.pathname === "/api/v1/contests" && method === "GET") {
      return route.fulfill({ json: { contests: rows, total: rows.length } });
    }
    if (url.pathname.endsWith("/approve")) {
      rows = rows.map((row) => (row.id === PENDING ? { ...row, status: "approved" } : row));
      return route.fulfill({ json: rows[0] });
    }
    if (url.pathname.endsWith("/standings")) {
      return route.fulfill({
        json: {
          contest: rows[1],
          source: "snapshot",
          computed_at: NOW,
          rows: [standingRow({ kind: "team", participant_type: "team", name: "North callers", agent_profile_uuid: null, result_id: "60000000-0000-4000-8000-000000000009", prize_paise: 0, payment_status: "none", metric_value: 160 })],
          team_people: [
            standingRow({ result_id: STAFF_RESULT, kind: "team_manager", participant_type: "staff", agent_profile_uuid: null, name: "Meera Rao", team_name: "North callers", metric_value: 160, prize_paise: 500000 }),
            standingRow({ result_id: AGENT_RESULT, kind: "team_member", participant_type: "staff", agent_profile_uuid: null, name: "Bala Rao", team_name: "North callers", metric_value: 30, won: false, prize_paise: 0, payment_status: "none", excluded_reason: "below_member_minimum" }),
          ],
          winners: 1,
          prize_total_paise: 500000,
          paid_total_paise: 0,
        },
      });
    }
    if (url.pathname.endsWith("/mark-paid")) {
      return route.fulfill({ json: { result_id: STAFF_RESULT, payment_status: "paid", paid_marked_at: NOW, paid_reference: "November payroll" } });
    }
    return route.fallback();
  });

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/contest-approvals", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { name: "Contest approvals" })).toBeVisible();
  await expect(page.getByText("1 waiting on you")).toBeVisible();
  await page.getByText("December disbursals").click();
  const review = page.getByRole("dialog", { name: /December disbursals/ });
  await expect(review.getByText("Between 1 case and 5 cases.")).toBeVisible();
  await review.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Contest approved")).toBeVisible();
  expect(calls).toContain(`POST /api/v1/contests/${PENDING}/approve`);
  await page.keyboard.press("Escape");

  await page.getByRole("tab", { name: /Closed/ }).click();
  await page.getByText("November sprint").click();
  const winners = page.getByRole("dialog", { name: /November sprint/ });
  await expect(winners.getByText("Winners and prizes")).toBeVisible();
  await expect(winners.getByText("Below the member minimum")).toBeVisible();
  await winners.getByRole("button", { name: "Mark paid" }).click();
  await page.getByLabel(/How it was paid/).fill("November payroll");
  await page.getByRole("button", { name: "Mark paid" }).last().click();
  await expect.poll(() => calls.some((call) => call.endsWith(`/results/${STAFF_RESULT}/mark-paid`))).toBe(true);

  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 390, height: 844 });
  await expectNoHorizontalOverflow(page);
});

test("an Admin can update live copy and award an Agent item", async ({ page, baseURL }) => {
  await page.clock.setFixedTime(new Date(NOW));
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "admin");
  const item = { label: "Headphones", details: "Office collection", estimated_value_paise: 400000 };
  let edited = contest(PENDING, "live", {
    is_mine: false, title: "Live November sprint", starts_on: "2026-11-16",
    ends_on: "2026-11-18", start_time: "12:30:00", end_time: "17:30:00",
  });
  const final = contest(FINAL, "finalized", {
    is_mine: false, title: "Autumn item sprint", prize_kind: "item",
    prize_paise: null, item_prize: item,
  });
  let edit: Record<string, unknown> | undefined;
  let reference: string | undefined;
  await page.route("**/api/v1/contests**", async (route) => {
    const { pathname } = new URL(route.request().url());
    if (pathname.endsWith("/standings")) {
      return route.fulfill({
        json: {
          contest: pathname.includes(FINAL) ? final : edited,
          source: "snapshot", computed_at: NOW, team_people: [],
          rows: pathname.includes(FINAL) ? [standingRow({
            item_prize: item, prize_paise: 0, payment_status: reference ? "paid" : "unpaid",
          })] : [],
          winners: 1, prize_total_paise: 0, paid_total_paise: 0,
        },
      });
    }
    if (pathname.endsWith("/mark-paid")) {
      reference = route.request().postDataJSON().reference;
      return route.fulfill({ json: { result_id: AGENT_RESULT, payment_status: "paid" } });
    }
    if (route.request().method() === "PUT") {
      edit = route.request().postDataJSON();
      edited = { ...edited, ...edit, version: 2 };
      return route.fulfill({ json: edited });
    }
    return route.fulfill({ json: { contests: [edited, final], total: 2 } });
  });
  for (const width of [390, 1440]) {
    await page.setViewportSize({ width, height: 850 });
    await page.goto("/dashboard/contest-approvals", { waitUntil: "domcontentloaded" });
    await page.getByRole("tab", { name: /Upcoming & live/ }).click();
    await page.getByText(edited.title, { exact: true }).click();
    await page.getByRole("button", { name: "Edit contest" }).click();
    const dialog = page.getByRole("dialog", { name: "Edit contest" });
    await expect(dialog.getByLabel("Start time (IST)")).toBeDisabled();
    await expect(dialog.getByLabel("End time (IST)")).toBeEnabled();
    await dialog.getByLabel("End time (IST)").fill("18:30");
    await dialog.getByRole("button", { name: "Save changes" }).click();
    await expect(dialog).toBeHidden();
    expect(edit).toMatchObject({ end_time: "18:30", expected_version: width === 390 ? 1 : 2 });
    await page.keyboard.press("Escape");
    await expectNoHorizontalOverflow(page);
  }
  await page.getByRole("tab", { name: /Closed/ }).click();
  await page.getByText("Autumn item sprint", { exact: true }).click();
  const winners = page.getByRole("dialog", { name: /Autumn item sprint/ });
  await expect(winners.getByText("Awaiting award")).toBeVisible();
  await expect(winners.getByRole("button", { name: "Pay prize" })).toHaveCount(0);
  await winners.getByRole("button", { name: "Mark as awarded" }).click();
  const award = page.getByRole("dialog", { name: /Record this item/ });
  await award.getByLabel(/Award reference/).fill("Office collection");
  await award.getByRole("button", { name: "Mark as awarded" }).click();
  await expect.poll(() => reference).toBe("Office collection");
  await expect(winners.getByText("Awarded", { exact: true })).toBeVisible();
});

// Round 6: self-funded Team Manager contests. Synthetic fixtures only.
function selfContest(status: string, overrides: Record<string, unknown> = {}) {
  return contest(SELF, status, {
    title: "Team lunch sprint",
    audience: "team",
    team_member_role: "telecaller",
    metric: "calls_logged",
    criteria: {
      version: 1, loans: null, real_estate: null,
      activity: { calls_logged_at_least: 20 },
      eligibility: { min_tenure_days: 0, kyc_verified: false },
    },
    prize_kind: "item",
    prize_paise: null,
    member_item_prize: { label: "Team lunch", details: "Friday at the canteen", estimated_value_paise: null },
    member_min_contribution: 10,
    funding: "self",
    team_ids: [TEAM],
    teams: [{ id: TEAM, name: "North callers" }],
    funded_by_name: "Meera Rao",
    ...overrides,
  });
}

test("a Team Manager drafts a self-funded contest for their own team", async ({ page, baseURL }) => {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "sub_admin");
  await page.route("**/api/v1/auth/me", (route) =>
    route.fulfill({ json: {
      first_name: "Meera", last_name: "Rao", email: "tm@example.test", email_verified: true, profiles: [],
      sub_admin_access: { status: "active", version: 1, grants: [{ assignment: "team_manager", business_line: "loans", actions: ["view"] }] },
    } }),
  );
  const bodies: Record<string, unknown>[] = [];
  let rows: Record<string, unknown>[] = [];
  let posts = 0;
  await page.route("**/api/v1/contests**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (url.pathname.endsWith("/authoring-options")) {
      return route.fulfill({ json: {
        company_funding: false,
        self_funding: true,
        teams: [{ id: TEAM, name: "North callers", business_line: "loans", member_role: "telecaller" }],
      } });
    }
    if (url.pathname === "/api/v1/contests" && method === "GET") {
      return route.fulfill({ json: { contests: rows, total: rows.length } });
    }
    if (url.pathname === "/api/v1/contests" && method === "POST") {
      posts += 1;
      const body = route.request().postDataJSON() as Record<string, unknown>;
      bodies.push(body);
      if (posts === 1) {
        return route.fulfill({ status: 422, json: { detail: [{
          loc: ["body", "team_ids"],
          msg: "Choose teams you manage in this department for these members.",
          type: "value_error",
        }] } });
      }
      const created = selfContest("draft", body);
      rows = [created];
      return route.fulfill({ status: 201, json: created });
    }
    return route.fallback();
  });

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/contests", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { name: "Contests", exact: true })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("Run self-funded contests for your own teams", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "New contest" }).click();
  const dialog = page.getByRole("dialog", { name: "New contest" });
  // Self funded is the only choice: no money inputs at all.
  await expect(dialog.getByText("Self funded by me.", { exact: false })).toBeVisible();
  await expect(dialog.getByRole("radiogroup")).toHaveCount(0);
  for (const label of ["Prize type", "Prize per member", "Manager prize", "Budget cap (optional)", "Manager item"]) {
    await expect(dialog.getByLabel(label)).toHaveCount(0);
  }
  await expect(dialog.getByLabel(/estimated value/)).toHaveCount(0);
  await expect(dialog.getByLabel("North callers")).toBeChecked();

  await dialog.getByLabel("Title").fill("Team lunch sprint");
  await dialog.getByLabel("Calls logged, at least").fill("20");
  await dialog.getByRole("button", { name: "Save draft" }).click();
  const item = dialog.getByRole("textbox", { name: "Item each member wins (required)", exact: true });
  await expect(item).toHaveAttribute("aria-invalid", "true");
  await expect(item).toHaveAccessibleDescription(/Name the item each member wins, such as a team lunch\./);
  expect(bodies).toHaveLength(0);

  await item.fill("Team lunch");
  await dialog.getByLabel(/Member minimum/).fill("10");
  await dialog.getByRole("button", { name: "Save draft" }).click();
  // The server's team issue lands under the team picker, not in a toast.
  const team = dialog.getByLabel("North callers");
  await expect(team).toHaveAttribute("aria-invalid", "true");
  await expect(dialog.getByText("Choose teams you manage in this department for these members.")).toBeVisible();
  await expect(page.getByText("Could not save the contest")).toHaveCount(0);

  await dialog.getByRole("button", { name: "Save draft" }).click();
  await expect.poll(() => bodies.length).toBe(2);
  expect(bodies[1]).toMatchObject({
    funding: "self",
    team_ids: [TEAM],
    audience: "team",
    prize_kind: "item",
    prize_paise: null,
    manager_prize_paise: null,
    member_prize_paise: null,
    budget_cap_paise: null,
    manager_item_prize: null,
    member_item_prize: { label: "Team lunch", estimated_value_paise: null },
  });
  const detail = page.getByRole("dialog", { name: /Team lunch sprint/ });
  await expect(detail.getByText("Self-funded by Meera Rao")).toBeVisible();
  await expect(detail.getByText(/The company pays nothing for this contest/)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("cell", { name: /Self-funded by Meera Rao/ })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await expectNoHorizontalOverflow(page);
});

test("a legacy Sub Admin who runs a team chooses who funds the contest", async ({ page, baseURL }) => {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "sub_admin");
  await page.route("**/api/v1/loans/banks", (route) => route.fulfill({ json: { banks: [] } }));
  await page.route("**/api/v1/contests**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/authoring-options")) {
      return route.fulfill({ json: {
        company_funding: true,
        self_funding: true,
        teams: [{ id: TEAM, name: "North callers", business_line: "loans", member_role: "telecaller" }],
      } });
    }
    if (url.pathname === "/api/v1/contests") return route.fulfill({ json: { contests: [], total: 0 } });
    return route.fallback();
  });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/contests", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "New contest" }).click();
  const dialog = page.getByRole("dialog", { name: "New contest" });
  const company = dialog.getByRole("radio", { name: /Company funded/ });
  const self = dialog.getByRole("radio", { name: /Self funded by me/ });
  await expect(company).toBeChecked();
  await expect(dialog.getByLabel("Prize per winner")).toBeVisible();
  await self.click();
  await expect(self).toBeChecked();
  await expect(dialog.getByLabel("Prize per winner")).toHaveCount(0);
  await expect(dialog.getByLabel("Budget cap (optional)")).toHaveCount(0);
  await expect(dialog.getByLabel("Who takes part")).toBeDisabled();
  await expect(dialog.getByLabel("North callers")).toBeChecked();
  await company.click();
  await expect(dialog.getByLabel("Prize type")).toBeVisible();
  await expect(dialog.getByLabel("North callers")).toHaveCount(0);
});

test("the Admin sees who funds a self-funded contest before approving it", async ({ page, baseURL }) => {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "admin");
  const calls: string[] = [];
  let rows: Record<string, unknown>[] = [selfContest("pending_approval", { is_mine: false })];
  await page.route("**/api/v1/contests**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    calls.push(`${method} ${url.pathname}`);
    if (url.pathname === "/api/v1/contests" && method === "GET") {
      return route.fulfill({ json: { contests: rows, total: rows.length } });
    }
    if (url.pathname.endsWith("/approve")) {
      rows = rows.map((row) => ({ ...row, status: "approved", checker_name: "Arun Admin" }));
      return route.fulfill({ json: rows[0] });
    }
    return route.fallback();
  });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/contest-approvals", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { name: "Contest approvals" })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByRole("cell", { name: /Self-funded by Meera Rao/ })).toBeVisible();
  await page.getByText("Team lunch sprint").click();
  const review = page.getByRole("dialog", { name: /Team lunch sprint/ });
  await expect(review.getByText("Self-funded by Meera Rao")).toBeVisible();
  await expect(review.getByText(/North callers/)).toBeVisible();
  await expect(review.getByText(/The company pays nothing for this contest/)).toBeVisible();
  await review.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Contest approved")).toBeVisible();
  expect(calls).toContain(`POST /api/v1/contests/${SELF}/approve`);
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 390, height: 844 });
  await expectNoHorizontalOverflow(page);
});
