import { expect, test } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

const DAY = "2026-11-21";
const NOW = "2026-11-21T04:30:00Z";
const STAFF = "51000000-0000-4000-8000-000000000001";
const REQUEST = "61000000-0000-4000-8000-000000000001";
const REVIEWER = "51000000-0000-4000-8000-000000000002";

test("an Admin configures attendance and reviews a staff leave request", async ({ page, baseURL }) => {
  test.setTimeout(120_000);
  await page.clock.setFixedTime(new Date(NOW));
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "admin");
  const leave = {
    id: REQUEST, staff_profile_id: STAFF, kind: "leave", status: "pending",
    start_day: DAY, end_day: DAY, reason: "Appointment",
    leave_type: "annual", half_day: true, requested_check_in: null, requested_check_out: null,
    approved_units: {}, decisions: [], created_at: NOW,
  };
  let awaitingAdmin = true;
  let configured = false;
  let decision: Record<string, unknown> | null = null;
  let policy: Record<string, unknown> | null = null;
  let puts = 0;
  let assignment: Record<string, unknown> | null = null;
  await page.route("**/api/v1/attendance/**", async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname.endsWith("/policy")) {
      if (route.request().method() === "PUT") {
        const body = route.request().postDataJSON();
        puts += 1;
        // The API's 422 for a rule field, located at that field.
        if (body.late_penalty_rule?.then === 0) return route.fulfill({ status: 422, json: { detail: [
          { loc: ["body", "late_penalty_rule", "then"], msg: "Value error, Choose none, ¼ day, ½ day or 1 day.", type: "value_error" },
        ] } });
        policy = body;
        configured = true;
      }
      return route.fulfill({ json: {
        active: configured ? { ...policy, version: 1, effective_from: DAY } : null, scheduled: null,
        can_configure_leave_rules: true,
      } });
    }
    if (pathname.endsWith("/holidays")) {
      const line = new URL(route.request().url()).searchParams.get("business_line");
      return route.fulfill({ json: line === "real_estate" ? [{ day: DAY, name: "Real estate holiday" }] : [] });
    }
    if (pathname.endsWith("/employment/reviewers")) return route.fulfill({ json: [
      { staff_profile_id: REVIEWER, name: "Synthetic Reviewer", staff_code: "SA-1", role: "sub_admin" },
    ] });
    if (pathname.endsWith(`/employment/${STAFF}`)) {
      if (route.request().method() === "PUT") assignment = route.request().postDataJSON();
      return route.fulfill({ json: assignment ? { ...assignment, staff_profile_id: STAFF, version: 1 } : null });
    }
    if (pathname.endsWith("/review")) return route.fulfill({ json: {
      request: leave, action: awaitingAdmin ? "awaiting_admin" : "decision",
    } });
    if (pathname.endsWith("/decision")) {
      decision = route.request().postDataJSON();
      return route.fulfill({ json: { ...leave, status: "approved" } });
    }
    if (pathname.endsWith("/requests"))
      return route.fulfill({ json: { requests: decision ? [] : [leave], total: decision ? 0 : 1 } });
    return route.fulfill({ json: {
      configured, members: [{ staff_profile_id: STAFF, name: "Synthetic Staff", staff_code: "ST-1", role: "employee" }],
      total: 1, days: [],
    } });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/dashboard/attendance-management", { waitUntil: "domcontentloaded" });
  await expect(page.getByText(/Admin setup is pending/)).toBeVisible({ timeout: 25_000 });
  const editAssignment = page.getByRole("button", { name: "Edit attendance assignment for Synthetic Staff" });
  await editAssignment.click();
  const assignmentDialog = page.getByRole("dialog", { name: "Attendance assignment" });
  await assignmentDialog.getByLabel("Employment start").fill(DAY);
  await assignmentDialog.getByLabel("Calendar").selectOption("real_estate");
  await assignmentDialog.getByLabel("Direct attendance reviewer (optional)").selectOption(REVIEWER);
  await assignmentDialog.getByRole("button", { name: "Save assignment" }).click();
  await expect(editAssignment).toBeFocused();
  await expect(page.getByText("Attendance assignment saved.")).toBeVisible();
  expect(assignment).toEqual({ start_day: DAY, end_day: null, business_line: "real_estate", reviewer_id: REVIEWER, expected_version: 0 });
  await page.getByRole("tab", { name: "Policy & holidays" }).click();
  await page.getByLabel("Calendar", { exact: true }).selectOption("real_estate");
  await expect(page.getByText(/Real estate holiday/)).toBeVisible();
  await expect(page.getByLabel("Shift start (IST)")).toHaveValue("09:30");
  await page.getByLabel("Shift start (IST)").fill("09:00");
  await page.getByLabel("Shift duration hours").fill("8");
  await page.getByLabel("Shift duration minutes").fill("0");
  await expect(page.locator("#policy-shift_minutes-total")).toHaveText("8h 0m");
  await page.getByLabel("Grace period (minutes)").fill("10");
  await page.getByLabel("Half-day minimum hours").fill("3");
  await page.getByLabel("Half-day minimum minutes").fill("30");
  await expect(page.locator("#policy-half_day_minutes-total")).toHaveText("3h 30m");
  await page.getByLabel("Full-day minimum hours").fill("6");
  await page.getByLabel("Full-day minimum minutes").fill("0");
  await page.getByLabel("Annual leave days by type").fill("annual=12.5");
  await page.getByRole("button", { name: "Save policy" }).click();
  await expect(page.getByText("Attendance is now open.")).toBeVisible();
  expect(policy).toMatchObject({
    shift_start_minute: 540, shift_minutes: 480, grace_minutes: 10, half_day_minutes: 210,
    full_day_minutes: 360, leave_quotas: { annual: 25 },
  });
  await page.getByText("Monthly leave rules", { exact: true }).click();
  await page.getByLabel("Use the session clock").check();
  await page.getByLabel("Use monthly accrual").check();
  await page.getByLabel("Days earned each month").fill("1.5");
  await page.getByLabel("Maximum days carried").fill("2");
  await page.getByLabel("Require certificate after (calendar days)").fill("3");
  await page.getByLabel("Certificate retention (days from upload)").fill("30");
  await page.getByRole("button", { name: "Save policy" }).click();
  await expect(page.getByText("Attendance is now open.")).toBeVisible();
  expect(policy).toMatchObject({ session_clock: true, certificate_retention_days: 30,
    monthly_leave_rules: { annual: { accrual_units: 3, carry_units: 4, certificate_after_days: 3 } },
    late_penalty_rule: { free: 3, steps: [4, 2], then: 1 },
  });
  // Round 6: the late-login loss-of-pay rule, with a preview and errors under its fields.
  const lateFree = page.getByLabel("Free late logins each month");
  await expect(lateFree).toHaveValue("3");
  await expect(page.getByText("Preview: The first 3 late logins each month are free. The 4th costs 1 day, the 5th ½ day, every later one ¼ day.")).toBeVisible();
  const sentBefore = puts;
  await lateFree.fill("40");
  await page.getByRole("button", { name: "Save policy" }).click();
  await expect(page.locator("#late-free-error")).toHaveText("Free late logins must be 31 or less.");
  await expect(lateFree).toBeFocused();
  await expect(lateFree).toHaveAttribute("aria-invalid", "true");
  expect(puts).toBe(sentBefore);
  await lateFree.fill("4");
  await expect(page.locator("#late-free-error")).toHaveCount(0);
  await page.getByLabel("Next late login").selectOption({ label: "¼ day" });
  await page.getByLabel("The one after").selectOption({ label: "1 day" });
  const later = page.getByLabel("Every later late login");
  await later.selectOption({ label: "None" });
  await page.getByRole("button", { name: "Save policy" }).click();
  await expect(page.locator("#late-later-error")).toHaveText("Choose none, ¼ day, ½ day or 1 day.");
  await expect(later).toBeFocused();
  await expect(page.getByRole("status").filter({ hasText: "Check the late-login loss of pay fields." })).toBeVisible();
  await later.selectOption({ label: "1 day" });
  await expect(page.locator("#late-later-error")).toHaveCount(0);
  await expect(page.getByText("Preview: The first 4 late logins each month are free. The 5th costs ¼ day, every later one 1 day.")).toBeVisible();
  await page.getByRole("button", { name: "Save policy" }).click();
  await expect(page.getByText("Attendance is now open.")).toBeVisible();
  expect(policy).toMatchObject({ late_penalty_rule: { free: 4, steps: [1], then: 4 } });
  await page.getByRole("tab", { name: "Requests" }).click();
  await page.getByRole("button", { name: "Review", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Leave request" });
  await expect(dialog.getByText("Recommendation recorded. Awaiting a separate Admin decision.")).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Save recommendation" })).toHaveCount(0);
  await dialog.getByRole("button", { name: "Close", exact: true }).first().click();
  awaitingAdmin = false;
  await page.getByRole("button", { name: "Review", exact: true }).click();
  await dialog.getByLabel("Decision", { exact: true }).selectOption("approved");
  await expect(dialog.getByLabel("Review note (optional)")).toBeEmpty();
  await dialog.getByRole("button", { name: "Save decision" }).click();
  await expect(page.getByText("Attendance decision saved.")).toBeVisible();
  expect(decision).toEqual({ status: "approved", note: "", expected_decisions: 0, stage: "decision" });
  for (const width of [390, 1440]) {
    await page.setViewportSize({ width, height: 850 });
    await page.getByRole("tab", { name: "Monthly grid" }).click();
    await expect(page.getByRole("region", { name: "Monthly attendance grid" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
  }
});

test("a reviewer sees a missed or wrong punch and an earlier punch correction", async ({ page, baseURL }) => {
  test.setTimeout(120_000);
  await page.clock.setFixedTime(new Date(NOW));
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "admin");
  const base = {
    staff_profile_id: STAFF, status: "pending", start_day: "2026-11-19", end_day: "2026-11-19",
    leave_type: null, half_day: false, approved_units: {}, decisions: [], created_at: NOW,
  };
  const missed = {
    ...base, id: REQUEST, kind: "adjustment", adjustment_type: "missed_punch", two_stage: true,
    reason: "The logout was missed", requested_check_in: null, requested_check_out: null,
  };
  const earlier = {
    ...base, id: "61000000-0000-4000-8000-000000000002", kind: "correction", adjustment_type: null, two_stage: false,
    reason: "Submitted before round 5", requested_check_in: "2026-11-19T04:00:00Z", requested_check_out: "2026-11-19T13:00:00Z",
  };
  let decision: Record<string, unknown> | null = null;
  await page.route("**/api/v1/attendance/**", async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname.endsWith("/policy")) return route.fulfill({ json: {
      active: { version: 1, effective_from: "2026-01-01", session_clock: true, weekly_off: [6], shift_start_minute: 570,
        shift_minutes: 540, grace_minutes: 15, half_day_minutes: 240, full_day_minutes: 480, leave_quotas: { casual: 24 } },
      scheduled: null, can_configure_leave_rules: true,
    } });
    if (pathname.endsWith("/review")) {
      const request = pathname.includes(earlier.id) ? earlier : missed;
      return route.fulfill({ json: { request, action: request === missed ? "recommendation" : "decision" } });
    }
    if (pathname.endsWith("/decision")) {
      decision = route.request().postDataJSON();
      return route.fulfill({ json: missed });
    }
    if (pathname.endsWith("/requests")) return route.fulfill({ json: { requests: [missed, earlier], total: 2 } });
    return route.fulfill({ json: {
      configured: true, members: [{ staff_profile_id: STAFF, name: "Synthetic Staff", staff_code: "ST-1", role: "employee" }],
      total: 1, days: [],
    } });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/dashboard/attendance-management", { waitUntil: "domcontentloaded" });
  await expect(page.getByText("Review work dates, leave requests and attendance regularizations.")).toBeVisible({ timeout: 25_000 });
  await page.getByRole("tab", { name: "Requests" }).click();
  const missedRow = page.getByRole("listitem").filter({ hasText: "Missed/wrong punch · Synthetic Staff" });
  const earlierRow = page.getByRole("listitem").filter({ hasText: "Punch correction (earlier) · Synthetic Staff" });
  await expect(missedRow).toBeVisible();
  await expect(earlierRow).toBeVisible();

  await missedRow.getByRole("button", { name: "Review" }).click();
  const missedDialog = page.getByRole("dialog", { name: "Missed/wrong punch" });
  await expect(missedDialog.getByText("Approval marks this day present. The recorded login and logout times stay unchanged.")).toBeVisible();
  await expect(missedDialog.getByText(/Requested times/)).toHaveCount(0);
  await missedDialog.getByLabel("Recommendation", { exact: true }).selectOption("approved");
  await missedDialog.getByRole("button", { name: "Save recommendation" }).click();
  await expect(page.getByText("Attendance recommendation saved.")).toBeVisible();
  expect(decision).toEqual({ status: "approved", note: "", expected_decisions: 0, stage: "recommendation" });

  await earlierRow.getByRole("button", { name: "Review" }).click();
  const earlierDialog = page.getByRole("dialog", { name: "Punch correction (earlier)" });
  await expect(earlierDialog.getByText(/^Requested times: .+ – .+ IST$/)).toBeVisible();
  await earlierDialog.getByRole("button", { name: "Close", exact: true }).first().click();
  await expect(earlierDialog).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
});
