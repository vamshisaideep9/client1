import { expect, test, type Page } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// Synthetic fixtures only: Main Admin team management and the Sub Admin
// manager's "My team" pages, edits, notes and filters (CS-019, CS-020).
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

const TEAM_ID = "20000000-0000-4000-8000-000000000001";
const ASHA = "30000000-0000-4000-8000-000000000001";
const BALA = "30000000-0000-4000-8000-000000000002";
const MANAGER = "30000000-0000-4000-8000-000000000009";
const LEAD = "40000000-0000-4000-8000-000000000001";
const NOW = "2026-11-15T09:30:00Z";

function person(id: string, first: string, code: string) {
  return {
    staff_profile_uuid: id,
    first_name: first,
    last_name: "Rao",
    staff_code: code,
    status: "active",
    business_line: "loans",
  };
}

const team = {
  id: TEAM_ID,
  name: "North callers",
  business_line: "loans",
  member_role: "telecaller",
  manager: person(MANAGER, "Meera", "SA-0001"),
  members: [
    { ...person(ASHA, "Asha", "TC-0001"), added_at: NOW },
    { ...person(BALA, "Bala", "TC-0002"), added_at: NOW },
  ],
  archived_at: null,
  created_at: NOW,
  updated_at: NOW,
};

const kpis = (calls: number, rate: number | null) => [
  { key: "calls", label: "Calls logged", value: calls, unit: "count", hint: null },
  { key: "connect_rate", label: "Connect rate", value: rate, unit: "percent", hint: null },
  { key: "active_leads", label: "Active leads", value: 4, unit: "count", hint: null },
  { key: "converted", label: "Converted", value: 1, unit: "count", hint: null },
  { key: "overdue_follow_ups", label: "Overdue follow-ups", value: 0, unit: "count", hint: null },
];

function analytics(range: number) {
  return {
    role: "telecaller",
    range_days: range,
    date_from: "2026-10-17",
    date_to: "2026-11-15",
    bucket: "day",
    kpis: kpis(31, 48.4),
    trend: {
      title: "Calls per day",
      description: "Every call they logged, by outcome.",
      series: [{ key: "connected", label: "Connected" }],
      points: [{ day: "2026-11-15", values: { connected: 3 } }],
    },
    breakdowns: [],
    funnel: null,
  };
}

const PRIYA_LEAD = "40000000-0000-4000-8000-000000000002";
type Signals = {
  loan_statuses: string[];
  last_disposition: string | null;
  last_interest_level: string | null;
  referrer: { kind: string; reference_id: string } | null;
};
const NO_SIGNALS: Signals = { loan_statuses: [], last_disposition: null, last_interest_level: null, referrer: null };

function leadRow(
  id: string,
  name: string,
  mobile: string,
  holder: string,
  first: string,
  signals: Signals = NO_SIGNALS,
  leadRef = "LD-00000101",
) {
  return {
    id,
    lead_ref: leadRef,
    name,
    mobile,
    status: "working",
    business_line: "loans",
    created_at: NOW,
    updated_at: NOW,
    requests: [{ kind: "loan_application", id, title: "Home Loan", status: "Docs collected", applied_at: NOW }],
    last_call: { disposition: "callback_requested", interest_level: "warm", follow_up_at: NOW, created_at: NOW },
    assigned_to: { staff_profile_uuid: holder, first_name: first, last_name: "Rao" },
    signals,
    hidden_fields: [],
  };
}

const KIRAN = leadRow(LEAD, "Kiran Kumar", "+919800000001", ASHA, "Asha");
const PRIYA = leadRow(PRIYA_LEAD, "Priya Shah", "+919811122233", BALA, "Bala", {
  loan_statuses: ["under_review"],
  last_disposition: "connected",
  last_interest_level: "hot",
  referrer: { kind: "agent", reference_id: "AG-1042" },
}, "LD-00000102");

async function mockManager(page: Page, teams: unknown[]) {
  await mockMobileApi(page, "sub_admin");
  const calls = { moves: [] as unknown[], edits: [] as unknown[], notes: [] as unknown[], overview: [] as string[] };
  const savedNotes: unknown[] = [];
  await page.route("**/api/v1/manager/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    const method = route.request().method();
    if (path === "/api/v1/manager/teams") return route.fulfill({ json: { teams } });
    if (path.endsWith("/overview")) {
      calls.overview.push(url.search);
      const members = [
        { member: team.members[0], kpis: kpis(31, 48.4) },
        { member: team.members[1], kpis: kpis(21, null) },
      ];
      return route.fulfill({
        json: {
          team,
          range_days: 30,
          date_from: url.searchParams.get("date_from"),
          date_to: url.searchParams.get("date_to"),
          totals: kpis(52, 41.2),
          members,
          report: { ...analytics(30), kpis: kpis(52, 41.2) },
        },
      });
    }
    if (path.endsWith("/analytics")) return route.fulfill({ json: analytics(30) });
    if (path.endsWith(`/teams/${TEAM_ID}/work`)) {
      return route.fulfill({ json: { team_id: TEAM_ID, kind: "leads", leads: [KIRAN, PRIYA], tasks: [] } });
    }
    if (path.endsWith("/work")) {
      return route.fulfill({ json: { member: team.members[0], kind: "leads", leads: [KIRAN], tasks: [] } });
    }
    if (path.endsWith("/notes") && method === "POST") {
      const body = route.request().postDataJSON();
      calls.notes.push({ path, body });
      const note = { id: `6000000${savedNotes.length}-0000-4000-8000-000000000001`, author_name: "Meera Rao", body: body.body, follow_up_at: body.follow_up_at ?? null, created_at: NOW };
      savedNotes.unshift(note);
      return route.fulfill({ status: 201, json: note });
    }
    if (method === "PATCH") {
      calls.edits.push({ path, body: route.request().postDataJSON() });
      return route.fulfill({ json: { id: LEAD, status: "converted", due_at: null } });
    }
    if (path.endsWith(`/leads/${LEAD}`)) {
      return route.fulfill({
        json: {
          lead: KIRAN,
          assigned_to: team.members[0],
          notes: savedNotes,
          activities: [
            {
              id: "50000000-0000-4000-8000-000000000001", lead_uuid: LEAD,
              disposition: "callback_requested", interest_level: "warm",
              notes: "Asked us to call after salary credit.", follow_up_at: NOW, created_at: NOW, request: null,
            },
          ],
        },
      });
    }
    if (path.endsWith("/reassign")) {
      calls.moves.push({ path, body: route.request().postDataJSON() });
      return route.fulfill({ json: { id: LEAD, assigned_staff_profile_uuid: BALA, status: "assigned" } });
    }
    return route.fulfill({ status: 404, json: { detail: "Not found" } });
  });
  return calls;
}

async function signIn(page: Page, baseURL: string | undefined) {
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
}

test("a manager filters team analytics by period and call outcome", async ({ page, baseURL }, testInfo) => {
  const calls = await mockManager(page, [team]);
  await signIn(page, baseURL);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/team", { waitUntil: "domcontentloaded" });

  await expect(page.getByRole("heading", { name: "My team" })).toBeVisible();
  await expect(page.locator('nav[aria-label="Workspace"]:visible').getByRole("link", { name: "My team" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Key figures" }).getByText("41.2%")).toBeVisible();
  await expect(page.getByText("Every call they logged, by outcome.")).toBeVisible();
  // The period travels as calendar dates, like every analytics dashboard.
  expect(calls.overview[0]).toMatch(/date_from=\d{4}-\d{2}-\d{2}&date_to=\d{4}-\d{2}-\d{2}/);
  const table = page.getByRole("table", { name: /figures per member/ });
  await expect(table.getByRole("row")).toHaveCount(3);

  const filters = page.getByRole("group", { name: "Analytics filters" });
  await filters.getByRole("button", { name: "More filters" }).click();
  await page.getByRole("button", { name: /^Filter by call status/ }).click();
  await page.getByRole("checkbox", { name: "Connected", exact: true }).click();
  await page.getByRole("checkbox", { name: "Busy", exact: true }).click();
  await expect
    .poll(() => calls.overview.some((query) => query.includes("call_status=connected&call_status=busy")))
    .toBe(true);
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");

  await filters.getByRole("button", { name: "Members" }).click();
  await page.getByRole("checkbox", { name: "Bala Rao" }).click();
  await expect.poll(() => calls.overview.some((query) => query.includes(`member=${BALA}`))).toBe(true);
  await page.keyboard.press("Escape");
  await page.screenshot({ path: testInfo.outputPath("my-team-overview-1440.png"), fullPage: true });
});

test("a manager filters the team's work, changes a lead and leaves a note", async ({ page, baseURL }, testInfo) => {
  const calls = await mockManager(page, [team]);
  await signIn(page, baseURL);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/team", { waitUntil: "domcontentloaded" });
  await page.getByRole("tab", { name: "Work" }).click();

  const list = page.getByRole("list", { name: "Leads" });
  await expect(list.getByRole("listitem")).toHaveCount(2);
  await expect(list).toContainText("Agent · AG-1042");

  const filters = page.getByRole("group", { name: "Work filters" });
  // Several team members can be chosen (round 4); one here.
  await filters.getByRole("button", { name: "Filter by team member" }).click();
  await page.getByRole("checkbox", { name: "Bala Rao" }).click();
  await page.keyboard.press("Escape");
  await expect(list.getByRole("listitem")).toHaveCount(1);
  await expect(list).toContainText("Priya Shah");
  // The filter lives in the URL, so a reload keeps it.
  await expect(page).toHaveURL(/[?&]member=/);
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByRole("list", { name: "Leads" }).getByRole("listitem")).toHaveCount(1);
  await page.getByRole("button", { name: "Clear all" }).click();
  await expect(list.getByRole("listitem")).toHaveCount(2);
  await expect(list).toContainText("LD-00000101");
  await filters.getByLabel("Search client name, mobile or lead ref").fill("98000");
  await expect(list.getByRole("listitem")).toHaveCount(1);
  await expect(list).toContainText("Kiran Kumar");
  await filters.getByLabel("Search client name, mobile or lead ref").fill("ld-102");
  await expect(list.getByRole("listitem")).toHaveCount(1);
  await expect(list).toContainText("Priya Shah");
  await filters.getByLabel("Search client name, mobile or lead ref").fill("");
  await filters.getByRole("button", { name: "More filters" }).click();
  await page.getByRole("combobox", { name: "Filter by lead interest" }).click();
  await page.getByRole("option", { name: "Hot" }).click();
  await expect(list.getByRole("listitem")).toHaveCount(1);
  await expect(list).toContainText("Priya Shah");
  await page.screenshot({ path: testInfo.outputPath("my-team-work-1440.png"), fullPage: true });
  await page.keyboard.press("Escape");
  await expect(filters.getByRole("list", { name: "Active filters" })).toContainText("Lead interest: Hot");
  await page.getByRole("button", { name: "Clear all" }).click();

  await page.getByRole("button", { name: "Edit Kiran Kumar" }).click();
  const edit = page.getByRole("dialog", { name: "Change lead status" });
  await edit.getByRole("combobox", { name: "New status" }).click();
  await page.getByRole("option", { name: "Converted" }).click();
  await edit.getByRole("button", { name: "Save" }).click();
  await expect.poll(() => calls.edits.length).toBe(1);
  expect(calls.edits[0]).toEqual({
    path: `/api/v1/manager/teams/${TEAM_ID}/leads/${LEAD}`,
    body: { status: "converted" },
  });

  await page.getByRole("button", { name: "Details for Kiran Kumar" }).click();
  const details = page.getByRole("dialog", { name: "Kiran Kumar" });
  await expect(details.getByText("Asked us to call after salary credit.")).toBeVisible();
  await details.getByLabel("Add a note for the team member").fill("Call before noon; they prefer Telugu.");
  await details.getByRole("button", { name: "Add note" }).click();
  await expect.poll(() => calls.notes.length).toBe(1);
  expect(calls.notes[0]).toEqual({
    path: `/api/v1/manager/teams/${TEAM_ID}/leads/${LEAD}/notes`,
    body: { body: "Call before noon; they prefer Telugu." },
  });
  await expect(details.getByRole("list", { name: "Manager notes" })).toContainText("they prefer Telugu");
  await page.screenshot({ path: testInfo.outputPath("lead-details-1440.png") });
});

test("a manager moves a member's lead to a teammate", async ({ page, baseURL }, testInfo) => {
  const calls = await mockManager(page, [team]);
  await signIn(page, baseURL);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/dashboard/team/${TEAM_ID}/members/${ASHA}`, { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { name: "Asha Rao" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Leads" })).toContainText("Kiran Kumar");
  // One member's page has no "team member" filter.
  await expect(page.getByRole("button", { name: /^Filter by team member/ })).toHaveCount(0);

  await page.getByRole("button", { name: "Move Kiran Kumar" }).click();
  const dialog = page.getByRole("dialog", { name: "Move to a teammate" });
  await dialog.getByRole("combobox", { name: "Teammate" }).click();
  // Only other active members are offered; the current holder is not.
  await expect(page.getByRole("option")).toHaveCount(1);
  await page.getByRole("option", { name: "Bala Rao" }).click();
  await dialog.getByRole("button", { name: "Move", exact: true }).click();
  await expect.poll(() => calls.moves.length).toBe(1);
  expect(calls.moves[0]).toEqual({
    path: `/api/v1/manager/teams/${TEAM_ID}/leads/${LEAD}/reassign`,
    body: { to_staff_profile_uuid: BALA },
  });
  await expect(page.getByText("Moved to Bala Rao")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("team-member-1440.png"), fullPage: true });
});

test("my team fits a 360px phone", async ({ page, baseURL }, testInfo) => {
  await mockManager(page, [team]);
  await signIn(page, baseURL);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/dashboard/team", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("list", { name: "Team members" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await page.screenshot({ path: testInfo.outputPath("my-team-360.png"), fullPage: true });

  await page.getByRole("tab", { name: "Work" }).click();
  await expect(page.getByRole("list", { name: "Leads" })).toContainText("Priya Shah");
  // Phones keep the lead signals behind "More filters", which opens as a bottom sheet.
  await expect(page.getByRole("combobox", { name: "Filter by lead interest" })).toHaveCount(0);
  await page.getByRole("button", { name: "More filters" }).click();
  await expect(page.getByRole("dialog", { name: "More filters" }).getByRole("combobox", { name: "Filter by lead interest" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await page.screenshot({ path: testInfo.outputPath("my-team-work-360.png"), fullPage: true });

  await page.goto(`/dashboard/team/${TEAM_ID}/members/${ASHA}`, { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("list", { name: "Leads" })).toContainText("Kiran Kumar");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await page.screenshot({ path: testInfo.outputPath("team-member-360.png"), fullPage: true });
});

test("a Sub Admin without a team gets no menu entry and a clear empty page", async ({ page, baseURL }) => {
  await mockManager(page, []);
  await signIn(page, baseURL);
  await page.goto("/dashboard/team", { waitUntil: "domcontentloaded" });
  await expect(page.getByText("You don't manage a team yet")).toBeVisible();
  await expect(page.locator('nav[aria-label="Workspace"]:visible').getByRole("link", { name: "My team" })).toHaveCount(0);
});

test("the Main Admin creates a team and manages its members", async ({ page, baseURL }, testInfo) => {
  await mockMobileApi(page, "admin");
  const created: unknown[] = [];
  await page.route("**/api/v1/admin/teams**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (url.pathname === "/api/v1/admin/teams/eligible") {
      return route.fulfill({
        json: {
          managers: [person("30000000-0000-4000-8000-000000000010", "Nisha", "SA-0002")],
          members: [person("30000000-0000-4000-8000-000000000011", "Chitra", "TC-0003")],
        },
      });
    }
    if (url.pathname === "/api/v1/admin/teams" && method === "POST") {
      const body = route.request().postDataJSON();
      created.push(body);
      return route.fulfill({
        status: 201,
        json: {
          ...team,
          id: "20000000-0000-4000-8000-000000000002",
          name: body.name,
          business_line: body.business_line,
          manager: person(body.manager_staff_profile_uuid, "Nisha", "SA-0002"),
          members: [],
        },
      });
    }
    return route.fulfill({ json: { teams: [team], can_edit: true } });
  });
  await signIn(page, baseURL);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/dashboard/teams", { waitUntil: "domcontentloaded" });

  await expect(page.getByRole("heading", { name: "Teams", exact: true })).toBeVisible();
  await expect(page.getByRole("list", { name: "North callers members" })).toContainText("Asha Rao");
  await expect(page.getByText("No Real Estate teams yet.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove Bala Rao from North callers" })).toBeVisible();

  await page.getByRole("button", { name: "New team" }).click();
  const dialog = page.getByRole("dialog", { name: "New team" });
  await dialog.getByLabel("Team name").fill("South callers");
  await dialog.getByRole("combobox", { name: "Manager (Sub Admin)" }).click();
  await page.getByRole("option", { name: "Nisha Rao · SA-0002" }).click();
  await dialog.getByRole("button", { name: "Create team" }).click();
  await expect.poll(() => created.length).toBe(1);
  expect(created[0]).toEqual({
    name: "South callers",
    business_line: "loans",
    member_role: "telecaller",
    manager_staff_profile_uuid: "30000000-0000-4000-8000-000000000010",
  });
  await expect(page.getByRole("heading", { name: "South callers" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("teams-1440.png"), fullPage: true });

  await page.setViewportSize({ width: 360, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await page.screenshot({ path: testInfo.outputPath("teams-360.png"), fullPage: true });
});

// Round 4, slice 4: a notification link opens the lead's details on My team.
test("a notification link opens a team lead's details on the Work tab", async ({ page, baseURL }) => {
  await mockManager(page, [team]);
  await signIn(page, baseURL);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/dashboard/team?team=${TEAM_ID}&lead=${LEAD}`, { waitUntil: "domcontentloaded" });

  const details = page.getByRole("dialog", { name: "Kiran Kumar" });
  await expect(details.getByText("Asked us to call after salary credit.")).toBeVisible({ timeout: 60_000 });
  await page.keyboard.press("Escape");
  await expect(details).toHaveCount(0);
  await expect(page.getByRole("tab", { name: "Work" })).toHaveAttribute("aria-selected", "true");
  await expect(page).not.toHaveURL(/[?&]lead=/);
  await expect(page).toHaveURL(/[?&]section=work/);
  await expect(page).toHaveURL(new RegExp(`[?&]team=${TEAM_ID}`));

  // Work the team no longer holds closes with a short note, not an error panel.
  await page.goto(`/dashboard/team?team=${TEAM_ID}&section=work&lead=${PRIYA_LEAD.replace(/2$/, "9")}`, {
    waitUntil: "domcontentloaded",
  });
  await expect(page.getByText("This work is not available")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page).not.toHaveURL(/[?&]lead=/);
});

// Round 5 (items 11, 12): a closed team lead is read-only. Round 6 S10b: a
// lead whose latest call was Not interested can't be converted but can be
// closed as not converted.
const NOT_INTERESTED =
  "The last decisive call was Not interested. Before converting, log a connected call or a callback request.";
const CLOSED_LEAD = "40000000-0000-4000-8000-000000000011";
const COLD_LEAD = "40000000-0000-4000-8000-000000000012";
const CLOSED_ROW = {
  ...leadRow(CLOSED_LEAD, "Ravi Teja", "+919800000011", ASHA, "Asha", NO_SIGNALS, "LD-00000111"),
  status: "closed",
  lifecycle: { read_only: true, status_choices: [] },
};
const COLD_ROW = {
  ...leadRow(COLD_LEAD, "Sunil Das", "+919800000012", BALA, "Bala", NO_SIGNALS, "LD-00000112"),
  last_call: { disposition: "not_interested", interest_level: null, follow_up_at: null, created_at: NOW },
  lifecycle: {
    read_only: false,
    status_choices: [
      { status: "converted", allowed: false, reason: NOT_INTERESTED },
      { status: "closed", allowed: true, reason: null },
    ],
  },
  lead_progress: "not_converted",
  needs_review: false,
};

test("closed team leads are read-only and Not interested leads can't be converted", async ({ page, baseURL }, testInfo) => {
  const calls = await mockManager(page, [team]);
  await page.route(`**/api/v1/manager/teams/${TEAM_ID}/work**`, (route) =>
    route.fulfill({ json: { team_id: TEAM_ID, kind: "leads", leads: [CLOSED_ROW, COLD_ROW], tasks: [] } }),
  );
  await page.route(`**/api/v1/manager/teams/${TEAM_ID}/leads/${CLOSED_LEAD}`, (route) =>
    route.fulfill({ json: { lead: CLOSED_ROW, assigned_to: team.members[0], notes: [], activities: [] } }),
  );
  await signIn(page, baseURL);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/dashboard/team?team=${TEAM_ID}&section=work&work=all`, { waitUntil: "domcontentloaded" });

  const list = page.getByRole("list", { name: "Leads" });
  await expect(list.getByRole("listitem")).toHaveCount(2, { timeout: 60_000 });
  // Closed: details only, no edit or move.
  await expect(page.getByRole("button", { name: "Details for Ravi Teja" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Edit Ravi Teja" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Move Ravi Teja" })).toHaveCount(0);

  await page.getByRole("button", { name: "Details for Ravi Teja" }).click();
  const details = page.getByRole("dialog", { name: "Ravi Teja" });
  await expect(details.getByTestId("lead-closed-notice")).toHaveText(
    "This lead is closed. It can't be changed or reopened.",
  );
  await expect(details.getByLabel("Add a note for the team member")).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("team-closed-lead-1440.png") });
  await page.keyboard.press("Escape");
  await expect(details).toHaveCount(0);

  // Not interested: the row reads Not Converted; Converted is offered but
  // disabled with the reason, and Closed stays available.
  await expect(list.getByRole("listitem").filter({ hasText: "Sunil Das" }).getByTestId("lead-progress")).toHaveText(
    "Not Converted",
  );
  await page.getByRole("button", { name: "Edit Sunil Das" }).click();
  const edit = page.getByRole("dialog", { name: "Change lead status" });
  await expect(edit.getByText(NOT_INTERESTED)).toBeVisible();
  const select = edit.getByRole("combobox", { name: "New status" });
  await expect(select).toHaveAccessibleDescription(NOT_INTERESTED);
  await select.click();
  await expect(page.getByRole("option", { name: "Converted" })).toBeDisabled();
  await expect(page.getByRole("option", { name: "Closed" })).toBeEnabled();
  await page.screenshot({ path: testInfo.outputPath("team-not-interested-1440.png") });
  await page.keyboard.press("Escape");
  await edit.getByRole("button", { name: "Save" }).click();
  await expect(edit.getByRole("alert")).toHaveText("Choose the new status.");
  expect(calls.edits).toEqual([]);
});

// Round 5 (item 13): a team lead's details show every application with its
// terms and transactions, and the full call history with what each call was
// about, all read-only.
const APPS_LEAD = "40000000-0000-4000-8000-000000000021";
const APP_ID = "41000000-0000-4000-8000-000000000021";
const CARD_ID = "42000000-0000-4000-8000-000000000021";
const APPS_ROW = leadRow(APPS_LEAD, "Meena Iyer", "+919800000021", ASHA, "Asha", NO_SIGNALS, "LD-00000121");
const caller = (id: string, first: string) => ({ staff_profile_uuid: id, first_name: first, last_name: "Rao" });
const teamCall = (n: number, notes: string, request: unknown, by: unknown) => ({
  id: `50000000-0000-4000-8000-0000000000${20 + n}`,
  lead_uuid: APPS_LEAD,
  disposition: "connected",
  interest_level: "warm",
  notes,
  follow_up_at: null,
  created_at: `2026-11-1${n}T09:30:00Z`,
  request,
  caller: by,
});
const txn = (n: number, bank: string, amount: string, date: string) => ({
  id: `44000000-0000-4000-8000-00000000002${n}`,
  loan_application_uuid: APP_ID,
  bank_name: bank,
  amount,
  interest_rate: "8.25",
  txn_date: date,
  created_at: NOW,
});
const APPS_DETAIL = {
  lead: APPS_ROW,
  assigned_to: team.members[0],
  notes: [],
  loan_applications: [
    {
      id: APP_ID,
      application_ref: "LN-00000021",
      loan_type_id: "43000000-0000-4000-8000-000000000021",
      loan_type_name: "Home Loan",
      bank_id: null,
      bank_name: "Demo Bank",
      amount_requested: "750000",
      amount_sanctioned: "600000",
      interest_rate: "8.25",
      processing_fee: "5000",
      fee_outcome: "cashback",
      status: "sanctioned",
      status_reason: null,
      opened_at: NOW,
      closed_at: null,
      form_version: null,
      form_schema_snapshot: null,
      form_answers: null,
      txns: [
        txn(2, "Second Quote Bank", "600000", "2026-11-14"),
        txn(1, "First Quote Bank", "500000", "2026-11-12"),
      ],
    },
  ],
  financial_enquiries: [
    {
      id: CARD_ID,
      enquiry_ref: "CC-00000021",
      product_name: "Platinum Card",
      product_category: "credit_card",
      status: "submitted",
      submitted_at: NOW,
    },
  ],
  property_enquiries: [],
  site_visits: [],
  property_deals: [],
  tasks: [
    {
      id: "45000000-0000-4000-8000-000000000021",
      lead_uuid: APPS_LEAD,
      task_type: "document_collection",
      status: "completed",
      notes: "Collect salary slips",
      due_at: null,
      assigned_employee_profile_uuid: null,
      created_at: NOW,
    },
  ],
  activities: [
    teamCall(4, "Asked about the card's annual fee.", { kind: "financial_enquiry", id: CARD_ID }, caller(ASHA, "Asha")),
    teamCall(3, "General follow-up after documents.", null, caller(BALA, "Bala")),
    teamCall(2, "Discussed the sanctioned amount.", { kind: "loan_application", id: APP_ID }, caller(ASHA, "Asha")),
  ],
};

test("a manager reads a team lead's applications and full call history, read-only", async ({ page, baseURL }, testInfo) => {
  await mockManager(page, [team]);
  await page.route(`**/api/v1/manager/teams/${TEAM_ID}/work**`, (route) =>
    route.fulfill({ json: { team_id: TEAM_ID, kind: "leads", leads: [APPS_ROW], tasks: [] } }),
  );
  await page.route(`**/api/v1/manager/teams/${TEAM_ID}/leads/${APPS_LEAD}`, (route) =>
    route.fulfill({ json: APPS_DETAIL }),
  );
  await signIn(page, baseURL);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/dashboard/team?team=${TEAM_ID}&section=work`, { waitUntil: "domcontentloaded" });

  await page.getByRole("button", { name: "Details for Meena Iyer" }).click({ timeout: 60_000 });
  const details = page.getByRole("dialog", { name: "Meena Iyer" });
  const applications = details.getByRole("region", { name: "Applications" });
  await expect(applications.getByRole("heading", { name: "Applications", level: 3 })).toBeVisible();
  await expect(applications.getByRole("heading", { name: "Loan application", level: 4 })).toBeVisible();
  await expect(applications).toContainText("LN-00000021");
  await expect(applications).toContainText("Demo Bank");
  await expect(applications.getByRole("heading", { name: "Transaction history", level: 5 })).toBeVisible();
  const history = applications.getByRole("table");
  await expect(history.getByRole("row")).toHaveCount(3);
  await expect(history.getByRole("row").nth(1)).toContainText("Second Quote Bank");
  await expect(history.getByRole("row").nth(2)).toContainText("First Quote Bank");
  await expect(applications).toContainText("Approved amount");
  await expect(applications).toContainText("Platinum Card");
  await expect(applications).toContainText("CC-00000021");
  await expect(applications).toContainText("Collect salary slips");
  // View only: no progress, transaction, deal or task control.
  await expect(applications.getByRole("button")).toHaveCount(0);
  await expect(details.getByText("Application progress")).toHaveCount(0);
  await expect(details.getByRole("button", { name: "Add transaction" })).toHaveCount(0);
  await expect(details.getByRole("button", { name: "Raise field task" })).toHaveCount(0);

  const calls = details.getByRole("region", { name: "Call status" });
  await expect(calls).toContainText("3 calls by your team on this lead, newest first.");
  const items = calls.getByRole("listitem");
  await expect(items).toHaveCount(3);
  await expect(items.nth(0)).toContainText("Asked about the card's annual fee.");
  await expect(items.nth(0)).toContainText("Platinum Card");
  await expect(items.nth(0)).toContainText("By Asha Rao");
  await expect(items.nth(1)).toContainText("General");
  await expect(items.nth(1)).toContainText("By Bala Rao");
  await expect(items.nth(2)).toContainText("Home Loan");
  await expect(calls.getByRole("button")).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("team-lead-applications-1440.png"), fullPage: true });

  // The dialog stays usable on a phone.
  await page.setViewportSize({ width: 360, height: 780 });
  await expect(applications).toContainText("Second Quote Bank");
  await calls.scrollIntoViewIfNeeded();
  await expect(items.nth(2)).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("team-lead-applications-360.png") });
});

const ESTATE_TEAM = "20000000-0000-4000-8000-000000000002";
const RITA = "30000000-0000-4000-8000-000000000003";
const ESTATE_LEAD = "40000000-0000-4000-8000-000000000031";
const DEAL_ID = "47000000-0000-4000-8000-000000000031";
const estateTeam = {
  ...team,
  id: ESTATE_TEAM,
  name: "Estate callers",
  business_line: "real_estate",
  members: [{ ...person(RITA, "Rita", "TC-0003"), business_line: "real_estate", added_at: NOW }],
};
const ESTATE_ROW = {
  ...leadRow(ESTATE_LEAD, "Arjun Mehta", "+919800000031", RITA, "Rita", NO_SIGNALS, "LD-00000131"),
  business_line: "real_estate",
  requests: [{ kind: "property_deal", id: DEAL_ID, title: "Lakeview Residency", status: "negotiation", applied_at: NOW }],
};

test("a Real Estate manager sees a lead's enquiries, visits and deals without deal controls", async ({ page, baseURL }) => {
  await mockManager(page, [team, estateTeam]);
  await page.route(`**/api/v1/manager/teams/${ESTATE_TEAM}/work**`, (route) =>
    route.fulfill({ json: { team_id: ESTATE_TEAM, kind: "leads", leads: [ESTATE_ROW], tasks: [] } }),
  );
  await page.route(`**/api/v1/manager/teams/${ESTATE_TEAM}/leads/${ESTATE_LEAD}`, (route) =>
    route.fulfill({
      json: {
        lead: ESTATE_ROW,
        assigned_to: estateTeam.members[0],
        notes: [],
        loan_applications: [],
        financial_enquiries: [],
        property_enquiries: [
          {
            id: "46000000-0000-4000-8000-000000000031",
            property_ref: "PR-31",
            title: "Lakeview Residency",
            locality: "Gachibowli",
            city: "Hyderabad",
            message: "Is parking included?",
            status: "new",
            created_at: NOW,
          },
        ],
        site_visits: [
          {
            id: "48000000-0000-4000-8000-000000000031",
            property_ref: "PR-31",
            title: "Lakeview Residency",
            locality: "Gachibowli",
            city: "Hyderabad",
            preferred_date: "2026-11-20",
            preferred_time_slot: "morning",
            status: "confirmed",
            created_at: NOW,
          },
        ],
        property_deals: [
          {
            id: DEAL_ID,
            deal_ref: "RE-00000031",
            property_title: "Lakeview Residency",
            property_location: "Gachibowli, Hyderabad",
            price_quoted: "8000000",
            status: "negotiation",
            site_visit_uuid: null,
            opened_at: NOW,
            closed_at: null,
          },
        ],
        tasks: [],
        activities: [
          {
            id: "50000000-0000-4000-8000-000000000031",
            lead_uuid: ESTATE_LEAD,
            disposition: "connected",
            interest_level: "hot",
            notes: "Negotiating the booking amount.",
            follow_up_at: null,
            created_at: NOW,
            request: { kind: "property_deal", id: DEAL_ID },
            caller: { staff_profile_uuid: RITA, first_name: "Rita", last_name: "Rao" },
          },
        ],
      },
    }),
  );
  await signIn(page, baseURL);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/dashboard/team?team=${ESTATE_TEAM}&section=work&lead=${ESTATE_LEAD}`, {
    waitUntil: "domcontentloaded",
  });

  const details = page.getByRole("dialog", { name: "Arjun Mehta" });
  const applications = details.getByRole("region", { name: "Applications" });
  await expect(applications.getByRole("heading", { name: "Property deals", level: 4 })).toBeVisible({ timeout: 60_000 });
  await expect(applications).toContainText("RE-00000031");
  await expect(applications).toContainText("Is parking included?");
  await expect(applications).toContainText("Visit on");
  await expect(applications.getByRole("button")).toHaveCount(0);
  await expect(details.getByRole("button", { name: "Open deal" })).toHaveCount(0);
  const calls = details.getByRole("region", { name: "Call status" });
  await expect(calls.getByRole("listitem")).toHaveCount(1);
  await expect(calls).toContainText("Lakeview Residency");
  await expect(calls).toContainText("By Rita Rao");
});
