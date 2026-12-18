import { expect, test } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

test("staff can clock in and request a half day after Admin setup", async ({ page, baseURL }) => {
  test.setTimeout(120_000);
  await page.clock.setFixedTime(new Date("2026-11-21T04:30:00Z"));
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "employee");
  await page.addInitScript(() => {
    const start = OscillatorNode.prototype.start;
    OscillatorNode.prototype.start = function (when?: number) {
      document.documentElement.dataset.chimes = `${document.documentElement.dataset.chimes ?? ""}${this.frequency.value.toFixed(0)},`;
      return start.call(this, when);
    };
  });
  await page.setViewportSize({ width: 390, height: 844 });
  let configured = false;
  let clocked = false;
  let rejectCheckout = true;
  let checkedOut = false;
  let leave: Record<string, unknown> | null = null;
  const day = "2026-11-21";
  const now = "2026-11-21T04:30:00Z";
  const profile = "50000000-0000-4000-8000-000000000001";
  const record = {
    staff_profile_id: profile, day, policy_version: 1, status: "checked_in", source: "clock",
    check_in: now, check_out: null, original_check_in: now, original_check_out: null,
    worked_minutes: 0, late: false, leave_units: 0,
  };
  await page.route("**/api/v1/attendance/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/check-in")) {
      clocked = true;
      return route.fulfill({ json: record });
    }
    const completed = { ...record, status: "present", check_out: now, original_check_out: now };
    if (path.endsWith("/check-out")) {
      if (rejectCheckout) return route.fulfill({ status: 409, json: { detail: "Try again." } });
      checkedOut = true;
      return route.fulfill({ json: completed });
    }
    if (path.endsWith("/leave")) {
      leave = route.request().postDataJSON();
      return route.fulfill({ status: 201, json: { id: profile, status: "pending", start_day: day } });
    }
    return route.fulfill({ json: {
      policy: configured ? {
        version: 1, effective_from: day, weekly_off: [],
        shift_start_minute: 600, shift_minutes: 480, grace_minutes: 5,
        half_day_minutes: 180, full_day_minutes: 420, leave_quotas: { annual: 10 },
      } : null,
      server_time: now, work_day: day, today: checkedOut ? completed : clocked ? record : null,
      days: configured ? [
        { ...record, day: "2026-11-02", status: "on_leave", leave_codes: ["CL", "SL"], leave_units: 2 },
        { ...record, day: "2026-11-03", status: "absent", worked_minutes: 0, lop_units: 4 },
      ] : [], holidays: [], requests: [],
      balance_year: 2026, balances: configured ? [{ leave_type: "annual", allocated_units: 10, used_units: 0 }] : [],
    } });
  });
  await page.goto("/dashboard/attendance", { waitUntil: "domcontentloaded" });
  await expect(page.getByText(/Admin setup is pending/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Login", exact: true })).toHaveCount(0);
  configured = true;
  await page.route("**/api/v1/finance/attendance-breakdown?**", async (route) => {
    expect(new URL(route.request().url()).searchParams.get("month")).toBe("2026-11-01");
    return route.fulfill({ json: {
      month: "2026-11-01", business_line: null, name: "Demo Employee", staff_code: "DEMO",
      working_days: 27, payable_days: 27, lop_units: 0, lop_days: 0, paid_days: 27, closed: false,
      summary: [{ code: "LT", label: "Late login", used: 0, unit: "occurrences", allowance: 3,
        rule: "First three unwaived late logins are free.", dates: [], lop_units: 0 }],
      components: [], days: [], issue: "Payroll enrolment is pending.",
    } });
  });
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByTitle("Casual leave")).toHaveText("CLCasual leave");
  await expect(page.getByTitle("Sick leave")).toHaveText("SLSick leave");
  await expect(page.getByTitle("Absent")).toHaveText("AAbsent");
  const legend = page.getByRole("region", { name: "Legend" });
  await expect(legend.getByText("Approved early exit", { exact: true })).toBeVisible();
  await expect(legend.getByText("Short day", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "View attendance calculation" }).click();
  const calculation = page.getByRole("dialog", { name: /Attendance calculation/ });
  await calculation.locator("summary").filter({ hasText: "Late login" }).click();
  await expect(calculation.getByText(/Monthly allowance: 3/)).toContainText("Remaining: 3");
  await page.keyboard.press("Escape");
  await expect(calculation).toBeHidden();
  expect(await legend.evaluate((node) => Boolean(node.compareDocumentPosition(document.querySelector('[aria-label="Attendance calendar"]')!) & Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
  const details = page.getByText("Daily attendance details", { exact: true });
  const history = page.getByRole("list", { name: "Daily attendance history", includeHidden: true });
  await expect(history).toBeHidden();
  await details.focus();
  await page.keyboard.press("Enter");
  await expect(history).toBeVisible();
  await details.click();
  await expect(history).toBeHidden();
  await page.getByRole("button", { name: "Login", exact: true }).click();
  await expect(page.getByRole("button", { name: "Logout", exact: true })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-chimes", "523,659,");
  await page.getByRole("button", { name: "Request leave" }).click();
  const dialog = page.getByRole("dialog", { name: "Request leave" });
  await dialog.getByLabel("Half day on one date").check();
  await dialog.getByLabel("Reason").fill("Scheduled appointment");
  await dialog.getByRole("button", { name: "Submit request" }).click();
  await expect(dialog).toBeHidden();
  expect(leave).toMatchObject({ start_day: day, end_day: day, leave_type: "annual", half_day: true });
  // Without the session clock, Attendance Regularization offers only a missed or wrong punch: a date and a reason.
  await page.getByRole("button", { name: "Attendance Regularization" }).click();
  const regularization = page.getByRole("dialog", { name: "Attendance Regularization" });
  await expect(regularization.getByLabel("Request type")).toHaveCount(0);
  await expect(regularization.getByText("Request type: Missed/wrong punch")).toBeVisible();
  await expect(regularization.getByText(/login or logout was missed or recorded wrongly/)).toBeVisible();
  await expect(regularization.getByLabel("Work date")).toHaveAttribute("max", day);
  await expect(regularization.locator("input[type=datetime-local], input[type=time]")).toHaveCount(0);
  await regularization.getByRole("button", { name: "Cancel" }).click();
  await expect(regularization).toBeHidden();
  // Work on holiday needs the session clock, so it has no button here.
  await expect(page.getByRole("button", { name: "Work on holiday" })).toHaveCount(0);
  await page.getByRole("button", { name: "Logout", exact: true }).click();
  await expect(page.getByText("Try again.")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-chimes", "523,659,");
  rejectCheckout = false;
  await page.getByRole("button", { name: "Logout", exact: true }).click();
  await expect(page.getByText("Attendance logout recorded.")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-chimes", "523,659,659,523,");
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
});

test("a staff member attaches and downloads private leave evidence", async ({ page, baseURL }) => {
  test.setTimeout(120_000);
  const now = "2026-11-21T04:30:00Z";
  const request = "55000000-0000-4000-8000-000000000001";
  await page.clock.setFixedTime(new Date(now));
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "employee");
  await page.setViewportSize({ width: 390, height: 844 });
  const certificate = Buffer.from("%PDF-1.7\nSynthetic browser certificate\n%%EOF");
  let uploaded = false;
  await page.route("**/api/v1/attendance/**", async (route) => {
    if (new URL(route.request().url()).pathname.endsWith(`/requests/${request}/certificate`)) {
      if (route.request().method() === "POST") {
        expect(route.request().headers()["content-type"]).toMatch(/^multipart\/form-data; boundary=/);
        expect(route.request().postDataBuffer()?.includes(certificate)).toBeTruthy();
        uploaded = true;
        return route.fulfill({ status: 204 });
      }
      return route.fulfill({ status: uploaded ? 200 : 404, contentType: "application/pdf", body: uploaded ? certificate : undefined });
    }
    return route.fulfill({ json: {
      policy: { version: 1, effective_from: "2026-11-01", session_clock: true, weekly_off: [6], leave_quotas: { sick: 0 } },
      server_time: now, work_day: "2026-11-21", today: null, days: [], holidays: [], balance_year: 2026,
      balances: [{ leave_type: "sick", allocated_units: 8, used_units: 2, month: "2026-11-01" }],
      requests: [{ id: request, kind: "leave", leave_type: "sick", status: "pending", two_stage: true, certificate_required: true,
        start_day: "2026-11-21", end_day: "2026-11-24", created_at: now, decisions: [] }],
    } });
  });
  await page.goto("/dashboard/attendance", { waitUntil: "domcontentloaded" });
  await expect(page.getByText(/3 days left of 4 \(November 2026\)/)).toBeVisible();
  await page.getByLabel("Medical certificate (PDF, JPEG or PNG, up to 5 MB)").setInputFiles({ name: "certificate.pdf", mimeType: "application/pdf", buffer: certificate });
  await page.getByRole("button", { name: "Upload certificate" }).click();
  await expect(page.getByText("Certificate uploaded.")).toBeVisible();
  const downloadEvent = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download certificate" }).click();
  expect((await downloadEvent).suggestedFilename()).toBe("medical-certificate.pdf");
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
});

const STAFF = "50000000-0000-4000-8000-000000000002";
const NOW = "2026-11-21T04:30:00Z";

function staffDay(day: string, extra: Record<string, unknown>) {
  return {
    staff_profile_id: STAFF, day, policy_version: 1, status: "present", source: "clock",
    check_in: `${day}T04:00:00Z`, check_out: `${day}T12:30:00Z`, original_check_in: null, original_check_out: null,
    system_check_out: null, worked_minutes: 480, late: false, leave_units: 0, early_exit: false, calendar_status: "absent",
    morning_covered: true, afternoon_covered: true, adjustments: [], leave_badges: [], lop_units: 0, ...extra,
  };
}

function myAttendance(today: Record<string, unknown> | null = null) {
  return {
    policy: { version: 1, effective_from: "2026-01-01", session_clock: true, weekly_off: [6], shift_start_minute: 570,
      shift_minutes: 540, grace_minutes: 15, half_day_minutes: 240, full_day_minutes: 480, leave_quotas: { casual: 24, sick: 24 },
      late_penalty_rule: { free: 4, steps: [1], then: 4 } },
    server_time: NOW, work_day: "2026-11-21", today,
    days: [
      staffDay("2026-11-15", { calendar_status: "week_off", adjustments: ["holiday_work"], code: "WOH", codes: ["WOH"] }),
      staffDay("2026-11-19", { status: "absent", check_out: null, worked_minutes: 0, system_check_out: "2026-11-19T18:30:00Z", lop_units: 4, code: "AL", codes: ["AL"] }),
      staffDay("2026-11-20", { late: true, code: "LT", codes: ["LT"] }),
    ],
    holidays: [], requests: [], balance_year: 2026,
    balances: [
      { leave_type: "casual", allocated_units: 24, used_units: 4, paid: true },
      { leave_type: "sick", allocated_units: 24, used_units: 0, paid: true },
      { leave_type: "lop", allocated_units: 0, used_units: 0, paid: false },
    ],
    leave_types: [
      { leave_type: "casual", code: "CL", label: "Casual leave", paid: true },
      { leave_type: "sick", code: "SL", label: "Sick leave", paid: true },
      { leave_type: "lop", code: "LOP", label: "Loss of pay", paid: false },
    ],
    comp_off_days: ["2026-11-15"],
  };
}

test("a calendar day opens the requests that fit it, with comp-off only after approved holiday work", async ({ page, baseURL }, info) => {
  test.setTimeout(150_000);
  await page.clock.setFixedTime(new Date(NOW));
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "employee");
  await page.setViewportSize({ width: 390, height: 844 });
  const regularizations: Record<string, unknown>[] = [];
  let leave: Record<string, unknown> | null = null;
  await page.route("**/api/v1/attendance/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/regularizations")) {
      const body = route.request().postDataJSON();
      regularizations.push(body);
      if (regularizations.length === 1) return route.fulfill({ status: 422, json: { detail: [{ loc: ["body", "end_day"], msg: "Choose a scheduled working day for the comp-off.", type: "value_error" }] } });
      return route.fulfill({ status: 201, json: { id: STAFF, status: "pending", start_day: body.day, end_day: body.end_day } });
    }
    if (path.endsWith("/leave")) {
      leave = route.request().postDataJSON();
      return route.fulfill({ status: 201, json: { id: STAFF, status: "pending", start_day: "2026-11-24" } });
    }
    return route.fulfill({ json: myAttendance() });
  });
  await page.goto("/dashboard/attendance", { waitUntil: "domcontentloaded" });
  await page.getByLabel("Month", { exact: true }).fill("2026-11");
  const calendar = page.getByRole("group", { name: "Attendance calendar" });
  await expect(calendar.getByRole("button", { name: /^19 Nov 2026: Auto logout/ })).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText(/1 auto logout/)).toBeVisible();
  await calendar.screenshot({ path: info.outputPath("attendance-calendar-390.png") });

  // Comp-off for the Sunday whose work on holiday was approved.
  const sunday = calendar.getByRole("button", { name: /^15 Nov 2026/ });
  await sunday.click();
  const compOff = page.getByRole("dialog", { name: "Requests for 15 Nov 2026" });
  // A weekly off offers no missed or wrong punch, so comp-off is the only type.
  await expect(compOff.getByText("Request type: Comp-off")).toBeVisible();
  await expect(compOff.getByLabel("Request type")).toHaveCount(0);
  await expect(compOff.getByLabel("Work date")).toHaveValue("2026-11-15");
  const dayOff = compOff.getByLabel("Day off (optional)");
  await expect(dayOff).toHaveAttribute("min", "2026-11-16");
  await expect(dayOff).toHaveAttribute("max", "2026-12-15");
  await dayOff.fill("2026-11-22");
  await compOff.getByLabel("Reason").fill("Worked the Sunday launch");
  await compOff.getByRole("button", { name: "Submit request" }).click();
  // The refusal is about the day off, so it shows under that date until it changes.
  await expect(compOff.locator("#comp-off-end-error")).toHaveText("Choose a scheduled working day for the comp-off.");
  await expect(dayOff).toBeFocused();
  await dayOff.fill("2026-11-23");
  await expect(compOff.getByRole("alert")).toHaveCount(0);
  await compOff.getByRole("button", { name: "Submit request" }).click();
  await expect(compOff).toBeHidden();
  expect(regularizations.at(-1)).toEqual({ day: "2026-11-15", adjustment_type: "comp_off", reason: "Worked the Sunday launch", end_day: "2026-11-23" });
  await expect(sunday).toBeFocused();
  await expect(page.getByText("Request submitted.")).toBeVisible();

  // An auto-logout day: a missed or wrong punch first, with a date and a reason and no times.
  await calendar.getByRole("button", { name: /^19 Nov 2026: Auto logout/ }).click();
  const autoLogout = page.getByRole("dialog", { name: "Requests for 19 Nov 2026" });
  await expect(autoLogout.getByLabel("Request type")).toHaveValue("missed_punch");
  await expect(autoLogout.getByRole("option", { name: "Missed/wrong punch" })).toHaveCount(1);
  await expect(autoLogout.getByText(/Approval marks the day present/)).toBeVisible();
  await expect(autoLogout.getByLabel("Work date")).toHaveValue("2026-11-19");
  await expect(autoLogout.locator("input[type=datetime-local], input[type=time]")).toHaveCount(0);
  await autoLogout.getByLabel("Reason").fill("Worked the full day; the logout was missed");
  await autoLogout.getByRole("button", { name: "Submit request" }).click();
  await expect(autoLogout).toBeHidden();
  expect(regularizations.at(-1)).toEqual({ day: "2026-11-19", adjustment_type: "missed_punch", reason: "Worked the full day; the logout was missed" });

  // One "Attendance Regularization" button lists every type, missed or wrong punch first.
  await page.getByRole("button", { name: "Attendance Regularization" }).click();
  const regularization = page.getByRole("dialog", { name: "Attendance Regularization" });
  await expect(regularization.getByLabel("Request type").locator("option")).toHaveText(["Missed/wrong punch", "Late waiver", "Early exit", "On duty", "Work on holiday", "Comp-off"]);
  await expect(regularization.getByLabel("Request type")).toHaveValue("missed_punch");
  await expect(regularization.locator("input[type=datetime-local], input[type=time]")).toHaveCount(0);
  await expect(regularization.getByLabel("Work date")).toHaveAttribute("max", "2026-11-21");
  await page.screenshot({ path: info.outputPath("attendance-regularization-dialog-390.png") });
  await regularization.getByLabel("Work date").fill("2026-11-18");
  await regularization.getByLabel("Reason").fill("Login was recorded wrongly");
  await regularization.getByRole("button", { name: "Submit request" }).click();
  await expect(regularization).toBeHidden();
  expect(regularizations.at(-1)).toEqual({ day: "2026-11-18", adjustment_type: "missed_punch", reason: "Login was recorded wrongly" });

  // Another Sunday: work on holiday first, never comp-off.
  await calendar.getByRole("button", { name: /^8 Nov 2026/ }).click();
  const weekOff = page.getByRole("dialog", { name: "Requests for 8 Nov 2026" });
  await expect(weekOff.getByText("Request type: Work on holiday")).toBeVisible();
  await expect(weekOff.getByText(/Comp-off/)).toHaveCount(0);
  await weekOff.getByRole("button", { name: "Cancel" }).click();

  // Keyboard: a late day offers a late waiver.
  await calendar.getByRole("button", { name: /^20 Nov 2026: Late login/ }).focus();
  await page.keyboard.press("Enter");
  const lateDay = page.getByRole("dialog", { name: "Requests for 20 Nov 2026" });
  await expect(lateDay.getByRole("option", { name: "Late waiver" })).toHaveCount(1);
  await expect(lateDay.getByRole("option", { name: "Leave" })).toHaveCount(0);
  // Already present: a late login needs a late waiver, not a missed punch.
  await expect(lateDay.getByRole("option", { name: "Missed/wrong punch" })).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(lateDay).toBeHidden();

  // A future working day: paid leave or loss of pay.
  await calendar.getByRole("button", { name: /^24 Nov 2026/ }).click();
  const future = page.getByRole("dialog", { name: "Requests for 24 Nov 2026" });
  await expect(future.getByLabel("Request type")).toHaveValue("leave");
  await expect(future.getByLabel("First day")).toHaveValue("2026-11-24");
  const leaveType = future.getByLabel("Leave type");
  await expect(leaveType.locator("optgroup[label='Paid leave'] option")).toHaveText(["Casual leave", "Sick leave"]);
  await expect(leaveType.locator("optgroup[label='LOP (unpaid)'] option")).toHaveText(["Loss of pay (LOP)"]);
  await expect(future.getByText("Paid leave. 10 days left of 12.")).toBeVisible();
  await page.screenshot({ path: info.outputPath("attendance-leave-dialog-390.png") });
  await leaveType.selectOption("lop");
  await expect(future.getByText(/Loss of pay is unpaid leave/)).toBeVisible();
  await expect(future.getByText(/days left/)).toHaveCount(0);
  await future.getByLabel("Reason").fill("Family function");
  await future.getByRole("button", { name: "Submit request" }).click();
  await expect(future).toBeHidden();
  expect(leave).toMatchObject({ start_day: "2026-11-24", end_day: "2026-11-24", leave_type: "lop", half_day: false });

  // The "Request leave" button groups the same way; balances list paid leave only.
  await page.getByRole("button", { name: "Request leave" }).click();
  const leaveDialog = page.getByRole("dialog", { name: "Request leave" });
  await expect(leaveDialog.locator("optgroup")).toHaveCount(2);
  await leaveDialog.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("list", { name: "Leave balance for 2026" }).getByRole("listitem")).toHaveCount(2);

  // The calendar's own code filter.
  await page.getByRole("button", { name: "Codes", exact: true }).click();
  await page.getByRole("group", { name: "All codes", exact: true }).getByRole("checkbox", { name: "AL · Auto logout" }).click();
  await page.keyboard.press("Escape");
  await expect(page.getByText("1 day shows AL.")).toBeVisible();
  await expect(calendar.locator("[data-match=false]")).toHaveCount(29);
  await calendar.screenshot({ path: info.outputPath("attendance-calendar-filtered-390.png") });
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
});

test("the Work on holiday button requests work on a holiday or weekly off ahead", async ({ page, baseURL }, info) => {
  test.setTimeout(150_000);
  await page.clock.setFixedTime(new Date(NOW));
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "employee");
  await page.setViewportSize({ width: 390, height: 844 });
  const november = myAttendance();
  // 29 Nov (Sunday) already has work approved ahead: not worked yet, so it keeps SUN.
  november.days.push(staffDay("2026-11-29", {
    status: "week_off", calendar_status: "week_off", source: "correction", check_in: null, check_out: null,
    worked_minutes: 0, morning_covered: null, afternoon_covered: null, adjustments: ["holiday_work"], code: "SUN", codes: ["SUN"],
  }));
  november.holidays = [{ day: "2026-11-26", name: "Founders day" }] as never[];
  const december = { ...myAttendance(), days: [], comp_off_days: [], holidays: [{ day: "2026-12-25", name: "Christmas" }] };
  const sent: Record<string, unknown>[] = [];
  const monthsRead: string[] = [];
  await page.route("**/api/v1/attendance/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/regularizations")) {
      const body = route.request().postDataJSON();
      sent.push(body);
      if (body.day === "2026-12-27") return route.fulfill({ status: 422, json: { detail: [{ loc: ["body", "day"], msg: "Work on holiday can be requested ahead only for a holiday or weekly off.", type: "value_error" }] } });
      return route.fulfill({ status: 201, json: { id: STAFF, status: "pending", start_day: body.day, end_day: body.day } });
    }
    const month = url.searchParams.get("month");
    if (month) monthsRead.push(`${url.searchParams.get("year")}-${month}`);
    return route.fulfill({ json: month === "12" ? december : november });
  });
  await page.goto("/dashboard/attendance", { waitUntil: "domcontentloaded" });
  await page.getByLabel("Month", { exact: true }).fill("2026-11");
  const calendar = page.getByRole("group", { name: "Attendance calendar" });
  // The approved Sunday ahead shows SUN with a note, not WOH.
  const approved = calendar.getByRole("button", { name: /^29 Nov 2026: Weekly off, work on holiday approved/ });
  await expect(approved).toBeVisible({ timeout: 25_000 });
  await expect(approved).toContainText("WOH approved");
  await expect(approved.getByTitle("Work on holiday")).toHaveCount(0);

  // A holiday ahead, chosen in the calendar, offers work on holiday.
  await calendar.getByRole("button", { name: /^26 Nov 2026/ }).click();
  const holiday = page.getByRole("dialog", { name: "Requests for 26 Nov 2026" });
  await expect(holiday.getByText("Request type: Work on holiday")).toBeVisible();
  await holiday.getByRole("button", { name: "Cancel" }).click();

  // Leave and regularizations has a third button.
  const panelButtons = page.getByRole("button", { name: /^(Request leave|Attendance Regularization|Work on holiday)$/ });
  await expect(panelButtons).toHaveText(["Request leave", "Attendance Regularization", "Work on holiday"]);
  const open = page.getByRole("button", { name: "Work on holiday", exact: true });
  await open.click();
  const dialog = page.getByRole("dialog", { name: "Work on holiday" });
  await expect(dialog.getByText(/one ahead/).first()).toBeVisible();
  const field = dialog.getByLabel("Holiday or weekly off");
  await expect(field).not.toHaveAttribute("max", /./);
  await dialog.getByLabel("Reason").fill("Year-end document drive");

  // A working day is refused under the field, and nothing is sent.
  await field.fill("2026-11-24");
  const error = dialog.locator("#holiday-work-day-error");
  await expect(error).toHaveText("This is a working day. Choose a holiday or weekly off.");
  await expect(field).toHaveAttribute("aria-invalid", "true");
  await dialog.getByRole("button", { name: "Submit request" }).click();
  await expect(field).toBeFocused();
  expect(sent).toEqual([]);
  // A day whose work is already approved is refused too.
  await field.fill("2026-11-29");
  await expect(error).toHaveText("Work on this day is already approved.");

  // A holiday in another month is checked against that month's calendar, then sent.
  await field.fill("2026-12-25");
  await expect.poll(() => monthsRead).toContain("2026-12");
  await expect(error).toHaveText("");
  await expect(field).not.toHaveAttribute("aria-invalid", "true");
  await page.screenshot({ path: info.outputPath("attendance-work-on-holiday-390.png") });
  await dialog.getByRole("button", { name: "Submit request" }).click();
  await expect(dialog).toBeHidden();
  expect(sent).toEqual([{ day: "2026-12-25", adjustment_type: "holiday_work", reason: "Year-end document drive" }]);
  await expect(page.getByText("Request submitted.")).toBeVisible();
  await expect(open).toBeFocused();

  // The API still decides: its refusal shows under the date field.
  await page.getByLabel("Month", { exact: true }).fill("2026-11");
  await open.click();
  await dialog.getByLabel("Holiday or weekly off").fill("2026-12-27");
  await dialog.getByLabel("Reason").fill("Year-end document drive");
  await dialog.getByRole("button", { name: "Submit request" }).click();
  await expect(dialog.locator("#holiday-work-day-error")).toHaveText("Work on holiday can be requested ahead only for a holiday or weekly off.");
  await expect(dialog.getByRole("alert")).toHaveCount(0);
  await expect(dialog.getByLabel("Holiday or weekly off")).toBeFocused();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
});

test("staff read the attendance policies and rules, with the configured late-login rule", async ({ page, baseURL }) => {
  test.setTimeout(120_000);
  await page.clock.setFixedTime(new Date(NOW));
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "employee");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/api/v1/attendance/**", (route) => route.fulfill({ json: myAttendance() }));
  await page.goto("/dashboard/attendance", { waitUntil: "domcontentloaded" });
  const panel = page.getByRole("region", { name: "Attendance policies & rules" });
  await expect(panel).toBeVisible({ timeout: 25_000 });
  await expect(panel.getByText("in force since 1 Jan 2026")).toBeVisible();
  const lateRule = "The first 4 late logins each month are free. The 5th costs ¼ day, every later one 1 day.";
  await expect(panel.getByText(`Late logins: ${lateRule}`)).toBeVisible();
  const sections = ["Working day", "Late logins", "Leave", "Requests and approvals"];
  await expect(panel.getByRole("heading", { name: "Working day", level: 3 })).toBeHidden();
  const summary = panel.getByText("All policies and rules", { exact: true });
  await summary.focus();
  await page.keyboard.press("Enter");
  for (const name of sections) await expect(panel.getByRole("heading", { name, level: 3 })).toBeVisible();
  await expect(panel.getByRole("listitem").filter({ hasText: "Login opens at 9:15 am and logout closes at 6:45 pm IST." })).toBeVisible();
  await expect(panel.getByRole("listitem").filter({ hasText: lateRule })).toBeVisible();
  await expect(panel.getByRole("listitem").filter({ hasText: "Casual: 12 days a year." })).toBeVisible();
  await expect(panel.getByRole("listitem").filter({ hasText: /within 30 days after approved work on a holiday/ })).toBeVisible();
  await expect(panel.getByRole("listitem").filter({ hasText: /the day counts as absent \(AL\)/ })).toBeVisible();
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
  }
  await summary.click();
  await expect(panel.getByRole("heading", { name: "Working day", level: 3 })).toBeHidden();
});

test("a login on another device shows here when the window regains focus", async ({ page, baseURL }) => {
  test.setTimeout(120_000);
  await page.clock.setFixedTime(new Date(NOW));
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await mockMobileApi(page, "employee");
  let reads = 0;
  let otherDevice = false;
  const login = staffDay("2026-11-21", { status: "checked_in", check_out: null, worked_minutes: 0, code: null, codes: [] });
  await page.route("**/api/v1/attendance/**", async (route) => {
    if (new URL(route.request().url()).pathname.endsWith("/me")) reads += 1;
    return route.fulfill({ json: myAttendance(otherDevice ? login : null) });
  });
  await page.goto("/dashboard/attendance", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("button", { name: "Login", exact: true })).toBeVisible({ timeout: 25_000 });
  const before = reads;
  otherDevice = true;
  await expect.poll(async () => {
    await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    return reads;
  }, { timeout: 15_000 }).toBeGreaterThan(before);
  await expect(page.getByRole("button", { name: "Logout", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Login", exact: true })).toHaveCount(0);
});

for (const boundary of [
  { label: "Login", start: "2026-11-21T03:44:59Z", opens: true },
  { label: "Logout", start: "2026-11-21T13:14:59Z", opens: false },
]) {
  test(`attendance ${boundary.label} times out outside the IST window on an open page`, async ({ page, baseURL }) => {
    await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
    await mockMobileApi(page, "employee");
    await page.clock.install({ time: new Date("2026-11-20T23:59:00Z") });
    await page.clock.pauseAt(new Date("2026-11-21T00:00:00Z"));
    const row = boundary.opens ? null : staffDay("2026-11-21", { status: "checked_in", check_out: null });
    const punches: string[] = [];
    await page.route("**/api/v1/attendance/me?**", (route) =>
      route.fulfill({ json: { ...myAttendance(row), server_time: boundary.start } })
    );
    await page.route(/\/api\/v1\/attendance\/check-(in|out)$/, (route) => {
      punches.push(new URL(route.request().url()).pathname);
      return route.fulfill({ json: staffDay("2026-11-21", { status: "checked_in", check_out: null }) });
    });
    await page.goto("/dashboard/attendance", { waitUntil: "domcontentloaded" });
    const punch = page.getByRole("button", { name: boundary.label, exact: true });
    const timeout = page.getByRole("status").filter({ hasText: "Timeout — attendance login opens at 9:15 am and logout closes at 6:45 pm IST." });
    const windowNote = page.getByText("Attendance opens at 9:15 am and closes at 6:45 pm IST.");
    // Never silently disabled: the button stays pressable on both sides of the boundary.
    await expect(punch).toBeEnabled();
    if (boundary.opens) {
      // 9:14:59 am IST: the press times out here and sends nothing.
      await expect(windowNote).toBeVisible();
      await punch.click();
      await expect(timeout).toBeVisible();
      await expect(punch).toBeFocused();
      expect(punches).toEqual([]);
      // 9:15 am: the window opens, the notice clears and the press logs in.
      await page.clock.runFor(1_000);
      await expect(timeout).toHaveCount(0);
      await expect(windowNote).toHaveCount(0);
      await punch.click();
      await expect(page.getByText("Attendance login recorded.")).toBeVisible();
      expect(punches).toEqual(["/api/v1/attendance/check-in"]);
    } else {
      // 6:44:59 pm IST: still open, so no window note yet.
      await expect(windowNote).toHaveCount(0);
      // 6:45 pm: the press times out, keeps the missed-logout hint and sends nothing.
      await page.clock.runFor(1_000);
      await expect(punch).toBeEnabled();
      await punch.click();
      await expect(timeout).toBeVisible();
      await expect(windowNote).toContainText("For a missed logout, select the date in Attendance and request an Attendance Regularization.");
      expect(punches).toEqual([]);
    }
  });
}
