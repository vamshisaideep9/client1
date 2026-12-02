import { expect, test } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

// Fictional fixtures only (CS-033): a Team Manager sees read-only team payroll and
// requests amounts; an Account Manager accepts or rejects them.
test.setTimeout(120_000);
const TEAM_ID = "20000000-0000-4000-8000-000000000011";
const OFFICER = "30000000-0000-4000-8000-000000000011";
const NOW = "2026-11-15T09:30:00Z";

const member = (first: string, code: string, id: string) => ({
  staff_profile_uuid: id,
  first_name: first,
  last_name: "Demo",
  staff_code: code,
  status: "active",
  business_line: "loans",
  added_at: NOW,
});

const team = {
  id: TEAM_ID,
  name: "Field officers",
  business_line: "loans",
  member_role: "employee",
  manager: member("Manager", "SA-0011", "30000000-0000-4000-8000-000000000019"),
  members: [member("Officer", "OF-0011", OFFICER)],
  archived_at: null,
  created_at: NOW,
  updated_at: NOW,
};

test("a Team Manager reads team payroll and requests a petrol allowance", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "sub_admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const sent: unknown[] = [];
  const requests: unknown[] = [];
  await page.route("**/api/v1/manager/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/v1/manager/teams") return route.fulfill({ json: { teams: [team] } });
    if (path === "/api/v1/manager/payroll/requests") {
      const body = route.request().postDataJSON();
      sent.push(body);
      const created = {
        id: "50000000-0000-4000-8000-000000000011",
        staff_profile_id: OFFICER,
        member_name: "Officer Demo",
        staff_code: "OF-0011",
        role: "employee",
        team_name: "Field officers",
        business_line: "loans",
        month: body.month,
        kind: body.kind,
        amount_paise: body.amount_paise,
        note: body.note,
        requested_by_name: "Manager Demo",
        mine: true,
        status: "pending",
        created_at: NOW,
      };
      requests.push(created);
      return route.fulfill({ status: 201, json: created });
    }
    if (path === "/api/v1/manager/payroll") {
      return route.fulfill({
        json: {
          month: "2026-11-01",
          teams: [
            {
              id: TEAM_ID,
              name: "Field officers",
              business_line: "loans",
              member_role: "employee",
              can_request: true,
              members: [
                {
                  staff_profile_id: OFFICER,
                  name: "Officer Demo",
                  staff_code: "OF-0011",
                  role: "employee",
                  run_state: "draft",
                  included: true,
                  gross_paise: 2_150_000,
                  net_paise: 1_950_000,
                  transfer_status: null,
                  requests,
                },
              ],
            },
          ],
        },
      });
    }
    return route.fulfill({ status: 404, json: { detail: "Not found" } });
  });
  await page.goto("/dashboard/team", { waitUntil: "domcontentloaded" });
  await page.getByRole("tab", { name: "Payroll" }).click();
  const panel = page.getByRole("region", { name: "Team payroll" });
  await expect(panel.getByText("Officer Demo")).toBeVisible();
  await expect(panel.getByText("₹21,500")).toBeVisible();
  await expect(panel.getByText("₹19,500")).toBeVisible();
  await panel.getByRole("combobox", { name: /Request/ }).selectOption("petrol_allowance");
  await panel.getByLabel("Amount (₹)").fill("1500");
  await panel.getByLabel("Reason").fill("Extra site visits");
  await panel.getByRole("button", { name: "Request amount" }).click();
  await expect(panel.getByRole("status")).toContainText("Request sent");
  expect(sent).toEqual([
    expect.objectContaining({ kind: "petrol_allowance", amount_paise: 150_000 }),
  ]);
  await expect(panel.getByText(/Petrol Allowance · ₹1,500/)).toBeVisible();
});

test("an Account Manager accepts a request with a changed amount", async ({ page, baseURL }) => {
  await mockMobileApi(page, "admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const decisions: unknown[] = [];
  const request = {
    id: "50000000-0000-4000-8000-000000000012",
    staff_profile_id: OFFICER,
    member_name: "Officer Demo",
    staff_code: "OF-0011",
    role: "employee",
    team_name: "Field officers",
    business_line: "loans",
    month: "2026-11-01",
    kind: "performance_bonus",
    amount_paise: 500_000,
    note: "Top performer",
    requested_by_name: "Manager Demo",
    status: "pending",
    created_at: NOW,
  };
  await page.route("**/api/v1/attendance/months/**", (route) =>
    route.fulfill({
      json: { month: "2026-11-01", can_close: false, totals: [], revisions: [] },
    }),
  );
  await page.route("**/api/v1/finance/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/decision")) {
      decisions.push(route.request().postDataJSON());
      return route.fulfill({ json: { ...request, status: "accepted", approved_paise: 400_000 } });
    }
    if (path.endsWith("/requests")) {
      return route.fulfill({ json: decisions.length ? [] : [request] });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Payroll", exact: true }).click();
  const inbox = page.getByRole("region", { name: "Team Manager requests" });
  await expect(inbox.getByText(/Performance Bonus · ₹5,000/)).toBeVisible();
  await inbox.getByLabel("Amount (₹)").fill("4000");
  await expect(inbox.getByRole("button", { name: "Accept" })).toBeDisabled();
  await inbox.getByLabel(/Note/).fill("Capped at the team budget");
  await inbox.getByRole("button", { name: "Accept" }).click();
  await expect(inbox.getByRole("status")).toContainText("Request accepted");
  expect(decisions).toEqual([
    { decision: "accept", amount_paise: 400_000, note: "Capped at the team budget" },
  ]);
});
