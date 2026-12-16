import { describe, expect, it } from "vitest";

import {
  assignmentDeadlineText,
  fieldWorkSteps,
  officerChoices,
  personLabel,
  validateRejectReason,
  type FieldWorkOfficer,
  type FieldWorkTimeline,
} from "./field-work-timeline";

const NOW = new Date("2026-12-16T10:00:00Z");

function timeline(overrides: Partial<FieldWorkTimeline> = {}): FieldWorkTimeline {
  return {
    status: "awaiting_manager_approval",
    approval: "pending",
    requested_at: "2026-12-16T09:00:00Z",
    requested_by: { name: "Tara Telecaller", staff_code: "TC-0001" },
    assigned_automatically: false,
    ...overrides,
  };
}

function officer(overrides: Partial<FieldWorkOfficer>): FieldWorkOfficer {
  return {
    staff_profile_uuid: "00000000-0000-4000-8000-000000000001",
    first_name: "Omar",
    last_name: "Officer",
    staff_code: "EM-0001",
    business_line: "loans",
    loan_specialty_id: null,
    loan_specialty_label: null,
    open_tasks: 0,
    ...overrides,
  };
}

describe("personLabel", () => {
  it("joins the name and staff code, or falls back to either", () => {
    expect(personLabel({ name: "Tara", staff_code: "TC-1" })).toBe("Tara (TC-1)");
    expect(personLabel({ name: null, staff_code: "TC-1" })).toBe("TC-1");
    expect(personLabel({ name: "Tara", staff_code: null })).toBe("Tara");
    expect(personLabel(null)).toBeNull();
  });
});

describe("fieldWorkSteps", () => {
  it("shows a pending approval as the current step", () => {
    const steps = fieldWorkSteps(timeline(), NOW);
    expect(steps.map((step) => [step.key, step.state])).toEqual([
      ["requested", "done"],
      ["approval", "current"],
      ["assignment", "upcoming"],
      ["completion", "upcoming"],
    ]);
    expect(steps[0].detail).toBe("By Tara Telecaller (TC-0001)");
  });

  it("ends a rejected request at the decision", () => {
    const steps = fieldWorkSteps(
      timeline({
        status: "rejected",
        approval: "rejected",
        approval_decided_at: "2026-12-16T09:30:00Z",
        approval_decided_by: { name: "Maya Manager", staff_code: "SA-0002" },
        rejection_reason: "Documents already received.",
      }),
      NOW,
    );
    expect(steps.map((step) => step.title)).toEqual(["Requested", "Rejected"]);
    expect(steps[1]).toMatchObject({ state: "stopped", detail: "By Maya Manager (SA-0002)", at: "2026-12-16T09:30:00Z" });
  });

  it("shows the auto-assign deadline while waiting for an officer", () => {
    const steps = fieldWorkSteps(
      timeline({
        status: "awaiting_officer_assignment",
        approval: "approved",
        approval_decided_at: "2026-12-16T09:30:00Z",
        approval_decided_by: { name: "Maya Manager", staff_code: "SA-0002" },
        assignment_due_at: "2026-12-17T09:30:00Z",
      }),
      NOW,
    );
    expect(steps[2]).toMatchObject({
      key: "assignment",
      title: "Waiting for an officer",
      state: "current",
      detail: "Assigned automatically in 23 h 30 min",
    });
  });

  it("names who assigned the officer, or says it was automatic", () => {
    const manual = fieldWorkSteps(
      timeline({
        status: "in_progress",
        approval: "approved",
        assigned_to: { name: "Omar Officer", staff_code: "EM-0001" },
        assigned_by: { name: "Olive Manager", staff_code: "SA-0003" },
        assigned_at: "2026-12-16T09:45:00Z",
      }),
      NOW,
    );
    expect(manual[2]).toMatchObject({ title: "Assigned to Omar Officer (EM-0001)", detail: "By Olive Manager (SA-0003)", state: "done" });
    expect(manual[3]).toMatchObject({ title: "In progress", state: "current" });

    const automatic = fieldWorkSteps(
      timeline({
        status: "assigned",
        approval: "skipped",
        approval_decided_at: "2026-12-16T09:00:00Z",
        assigned_to: { name: "Omar Officer", staff_code: "EM-0001" },
        assigned_automatically: true,
        assigned_at: "2026-12-16T09:01:00Z",
      }),
      NOW,
    );
    expect(automatic[1]).toMatchObject({ title: "Approval not needed", state: "done" });
    expect(automatic[2]).toMatchObject({ detail: "Assigned automatically" });
  });

  it("marks completion with its time", () => {
    const steps = fieldWorkSteps(
      timeline({
        status: "completed",
        approval: "approved",
        assigned_to: { name: "Omar Officer", staff_code: "EM-0001" },
        completed_at: "2026-12-16T12:00:00Z",
      }),
      NOW,
    );
    expect(steps[3]).toMatchObject({ title: "Completed", state: "done", at: "2026-12-16T12:00:00Z" });
  });

  it("leaves out the approval step for tasks raised before the chain", () => {
    const steps = fieldWorkSteps(timeline({ status: "unassigned", approval: "not_required" }), NOW);
    expect(steps.map((step) => step.key)).toEqual(["requested", "assignment", "completion"]);
    expect(steps[1]).toMatchObject({ title: "Waiting for a free officer", state: "current" });
  });
});

describe("assignmentDeadlineText", () => {
  it("counts down and says when the deadline has passed", () => {
    expect(assignmentDeadlineText("2026-12-16T10:20:00Z", NOW)).toBe("Assigned automatically in 20 min");
    expect(assignmentDeadlineText("2026-12-16T13:00:00Z", NOW)).toBe("Assigned automatically in 3 h");
    expect(assignmentDeadlineText("2026-12-16T09:59:00Z", NOW)).toBe("Due for automatic assignment now");
    expect(assignmentDeadlineText(null, NOW)).toBeNull();
    expect(assignmentDeadlineText("not a date", NOW)).toBeNull();
  });
});

describe("validateRejectReason", () => {
  it("mirrors the server's rules", () => {
    expect(validateRejectReason("  ")).toBe("Give a reason for rejecting (at least 3 characters).");
    expect(validateRejectReason("no")).toBe("Give a reason for rejecting (at least 3 characters).");
    expect(validateRejectReason("Call 98765 43210")).toBe("Write the reason without phone numbers or email addresses.");
    expect(validateRejectReason("mail a@b.co")).toBe("Write the reason without phone numbers or email addresses.");
    expect(validateRejectReason("x".repeat(501))).toBe("Keep the reason to 500 characters or fewer.");
    expect(validateRejectReason("  Documents   already received. ")).toBeUndefined();
  });
});

describe("officerChoices", () => {
  it("keeps the request's department, specialists first, then the least busy", () => {
    const product = "00000000-0000-4000-8000-0000000000aa";
    const officers = [
      officer({ staff_profile_uuid: "a", first_name: "Busy", open_tasks: 5 }),
      officer({ staff_profile_uuid: "b", first_name: "Free", open_tasks: 0 }),
      officer({ staff_profile_uuid: "c", first_name: "Spec", open_tasks: 9, loan_specialty_id: product }),
      officer({ staff_profile_uuid: "d", first_name: "Other", loan_specialty_id: "other" }),
      officer({ staff_profile_uuid: "e", first_name: "Estate", business_line: "real_estate" }),
    ];
    expect(officerChoices(officers, { business_line: "loans", product_id: product }).map((o) => o.staff_profile_uuid)).toEqual([
      "c",
      "b",
      "a",
      "d",
    ]);
    expect(officerChoices(officers, { business_line: "loans", product_id: null }).map((o) => o.staff_profile_uuid)).toEqual([
      "b",
      "d",
      "a",
      "c",
    ]);
    expect(officerChoices(officers, { business_line: "real_estate", product_id: null }).map((o) => o.staff_profile_uuid)).toEqual(["e"]);
  });
});
