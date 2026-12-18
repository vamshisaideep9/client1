// Round 6 S8/S9 field-work chain: Telecaller -> Telecaller's Team Manager ->
// Officers' Team Manager -> officer. Plain helpers (no React) shared by the
// Team Manager queues, the Telecaller's lead page and the officer's task page.
// The API decides who may act and what each person sees; these only describe
// the server's timeline in words.

import type { StatusTone } from "@/features/dashboard/status-badge";
import type { FieldWorkOfficer, FieldWorkRow, FieldWorkTimeline } from "@/lib/field-work-api";

export type { FieldWorkOfficer, FieldWorkRow, FieldWorkTimeline };
export type FieldWorkPerson = NonNullable<FieldWorkTimeline["requested_by"]>;
export type FieldWorkStatus = FieldWorkTimeline["status"];

export const FIELD_WORK_STATUS_LABEL: Record<FieldWorkStatus, string> = {
  awaiting_manager_approval: "Awaiting manager approval",
  awaiting_officer_assignment: "Awaiting an officer",
  rejected: "Rejected",
  unassigned: "Waiting for a free officer",
  assigned: "Assigned",
  in_progress: "In progress",
  blocked: "Blocked",
  completed: "Completed",
  cancelled: "Cancelled",
};

export const FIELD_WORK_STATUS_TONE: Record<FieldWorkStatus, StatusTone> = {
  awaiting_manager_approval: "warning",
  awaiting_officer_assignment: "warning",
  rejected: "danger",
  unassigned: "warning",
  assigned: "info",
  in_progress: "info",
  blocked: "danger",
  completed: "success",
  cancelled: "neutral",
};

export type TimelineStepState = "done" | "current" | "upcoming" | "stopped";

export interface TimelineStep {
  key: "requested" | "approval" | "assignment" | "completion";
  title: string;
  /** Who acted, or what happens next. */
  detail: string | null;
  /** ISO time the step happened, when it has. */
  at: string | null;
  state: TimelineStepState;
}

/** "Name (CODE)", the code alone, or null when the server sent nobody. */
export function personLabel(person: FieldWorkPerson | null | undefined): string | null {
  const name = person?.name?.trim() || null;
  const code = person?.staff_code?.trim() || null;
  if (name && code) return `${name} (${code})`;
  return name ?? code;
}

function by(person: FieldWorkPerson | null | undefined): string | null {
  const label = personLabel(person);
  return label ? `By ${label}` : null;
}

const MINUTE_MS = 60 * 1000;

/** When an unassigned approved request is handed to round-robin. */
export function assignmentDeadlineText(dueIso: string | null | undefined, now: Date): string | null {
  if (!dueIso) return null;
  const due = new Date(dueIso);
  if (Number.isNaN(due.getTime())) return null;
  const left = due.getTime() - now.getTime();
  if (left <= 0) return "Due for automatic assignment now";
  const total = Math.ceil(left / MINUTE_MS);
  const hours = Math.floor(total / 60);
  const minutes = total % 60;
  if (hours === 0) return `Assigned automatically in ${minutes} min`;
  if (minutes === 0) return `Assigned automatically in ${hours} h`;
  return `Assigned automatically in ${hours} h ${minutes} min`;
}

function approvalStep(t: FieldWorkTimeline): TimelineStep | null {
  switch (t.approval) {
    case "pending":
      return {
        key: "approval",
        title: "Waiting for team manager approval",
        detail: null,
        at: null,
        state: "current",
      };
    case "approved":
      return {
        key: "approval",
        title: "Approved",
        detail: by(t.approval_decided_by),
        at: t.approval_decided_at ?? null,
        state: "done",
      };
    case "rejected":
      return {
        key: "approval",
        title: "Rejected",
        detail: by(t.approval_decided_by),
        at: t.approval_decided_at ?? null,
        state: "stopped",
      };
    case "skipped":
      return {
        key: "approval",
        title: "Approval not needed",
        detail: "No team manager to approve it",
        at: t.approval_decided_at ?? null,
        state: "done",
      };
    default:
      // Raised before the approval chain existed.
      return null;
  }
}

function assignmentStep(t: FieldWorkTimeline, now: Date): TimelineStep {
  const officer = personLabel(t.assigned_to);
  if (officer) {
    return {
      key: "assignment",
      title: `Assigned to ${officer}`,
      detail: t.assigned_automatically ? "Assigned automatically" : by(t.assigned_by),
      at: t.assigned_at ?? null,
      state: "done",
    };
  }
  if (t.status === "awaiting_officer_assignment") {
    return {
      key: "assignment",
      title: "Waiting for an officer",
      detail: assignmentDeadlineText(t.assignment_due_at, now),
      at: null,
      state: "current",
    };
  }
  if (t.status === "unassigned") {
    return {
      key: "assignment",
      title: "Waiting for a free officer",
      detail: "Assigned automatically when an officer is free",
      at: null,
      state: "current",
    };
  }
  if (t.status === "cancelled") {
    return { key: "assignment", title: "Cancelled before an officer took it", detail: null, at: null, state: "stopped" };
  }
  return { key: "assignment", title: "Officer assignment", detail: null, at: null, state: "upcoming" };
}

function completionStep(t: FieldWorkTimeline): TimelineStep {
  if (t.status === "completed" || t.completed_at) {
    return { key: "completion", title: "Completed", detail: null, at: t.completed_at ?? null, state: "done" };
  }
  if (t.status === "cancelled") {
    return { key: "completion", title: "Cancelled", detail: null, at: null, state: "stopped" };
  }
  if (t.status === "in_progress") {
    return { key: "completion", title: "In progress", detail: null, at: null, state: "current" };
  }
  if (t.status === "blocked") {
    return { key: "completion", title: "Blocked", detail: "The officer flagged a problem", at: null, state: "current" };
  }
  if (t.status === "assigned") {
    return { key: "completion", title: "Waiting for the officer to start", detail: null, at: null, state: "current" };
  }
  return { key: "completion", title: "Completion", detail: null, at: null, state: "upcoming" };
}

/** The request's steps in order, from the server's timeline. */
export function fieldWorkSteps(t: FieldWorkTimeline, now: Date): TimelineStep[] {
  const steps: TimelineStep[] = [
    { key: "requested", title: "Requested", detail: by(t.requested_by), at: t.requested_at, state: "done" },
  ];
  const approval = approvalStep(t);
  if (approval) steps.push(approval);
  // A rejected request ends at the decision.
  if (t.approval === "rejected") return steps;
  const assignment = assignmentStep(t, now);
  steps.push(assignment);
  // A request cancelled before assignment ends there.
  if (assignment.state === "stopped") return steps;
  steps.push(completionStep(t));
  return steps;
}

export const REJECTION_REASON_MAX = 500;
const PHONE_LIKE = /\+?\d[\d\s-]{6,}/;

/** Mirrors the server's rejection rules so the error shows before sending. */
export function validateRejectReason(reason: string): string | undefined {
  const value = reason.split(/\s+/).filter(Boolean).join(" ");
  if (value.length < 3) return "Give a reason for rejecting (at least 3 characters).";
  if (value.length > REJECTION_REASON_MAX) {
    return `Keep the reason to ${REJECTION_REASON_MAX} characters or fewer.`;
  }
  if (PHONE_LIKE.test(value) || value.includes("@")) {
    return "Write the reason without phone numbers or email addresses.";
  }
  return undefined;
}

/**
 * Officers the caller can pick for a request: their own officers in the
 * request's department, specialists in its product first, then whoever holds
 * the fewest open tasks. The server re-checks membership.
 */
export function officerChoices(officers: FieldWorkOfficer[], row: Pick<FieldWorkRow, "business_line" | "product_id">): FieldWorkOfficer[] {
  const productId = row.product_id ?? null;
  const rank = (officer: FieldWorkOfficer) =>
    productId && officer.loan_specialty_id === productId ? 0 : officer.loan_specialty_id ? 2 : 1;
  return officers
    .filter((officer) => officer.business_line === row.business_line)
    .sort(
      (a, b) =>
        (productId ? rank(a) - rank(b) : 0) ||
        a.open_tasks - b.open_tasks ||
        `${a.first_name} ${a.last_name}`.localeCompare(`${b.first_name} ${b.last_name}`),
    );
}
