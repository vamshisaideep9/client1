import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { TelecallerTasksSection } from "@/features/telecaller/telecaller-tasks-section";
import type { Task } from "@/lib/telecaller-api";

import type { FieldWorkTimeline } from "./field-work-timeline";
import { FieldWorkTimelineView } from "./field-work-timeline-view";

// Components compiled with the classic JSX runtime expect a global React.
vi.stubGlobal("React", React);

const REQUESTED = "2026-12-16T09:00:00Z";
const MEERA = { name: "Meera Rao", staff_code: "SA-0081" };

function timeline(overrides: Partial<FieldWorkTimeline> = {}): FieldWorkTimeline {
  return {
    status: "awaiting_manager_approval",
    approval: "pending",
    requested_at: REQUESTED,
    requested_by: { name: "Tara Telecaller", staff_code: "TC-0081" },
    assigned_automatically: false,
    ...overrides,
  };
}

function task(id: string, notes: string, fieldWork: FieldWorkTimeline): Task {
  return {
    id,
    lead_uuid: "60000000-0000-4000-8000-000000000081",
    business_line: "loans",
    task_type: "document_collection",
    status: fieldWork.status,
    notes,
    due_at: null,
    created_at: REQUESTED,
    updated_at: REQUESTED,
    raised_by_staff_profile_uuid: "30000000-0000-4000-8000-000000000091",
    assigned_employee_profile_uuid: null,
    field_work: fieldWork,
  } as Task;
}

const REJECTED = timeline({
  status: "rejected",
  approval: "rejected",
  approval_decided_by: MEERA,
  approval_decided_at: "2026-12-16T09:30:00Z",
  rejection_reason: "The client already sent these documents.",
});

describe("FieldWorkTimelineView", () => {
  it("lists the steps in order with who acted, when, and the current step", () => {
    const html = renderToStaticMarkup(
      <FieldWorkTimelineView
        timeline={timeline({
          status: "in_progress",
          approval: "approved",
          approval_decided_by: MEERA,
          approval_decided_at: "2026-12-16T09:30:00Z",
          assigned_to: { name: "Omar Sheikh", staff_code: "EM-0081" },
          assigned_automatically: true,
          assigned_at: "2026-12-16T10:00:00Z",
        })}
      />,
    );
    expect(html).toMatch(/<ol aria-label="Field-work progress"/);
    const order = ["Requested", "Approved", "Assigned to Omar Sheikh (EM-0081)", "In progress"].map((text) =>
      html.indexOf(text),
    );
    expect(order.every((index) => index >= 0)).toBe(true);
    expect([...order].sort((a, b) => a - b)).toEqual(order);
    expect(html).toContain("By Meera Rao (SA-0081)");
    expect(html).toContain("Assigned automatically");
    expect(html).toContain('aria-current="step"');
    expect(html).toContain('<span class="sr-only">Now: </span>In progress');
    expect(html.match(/<time /g)).toHaveLength(3);
  });

  it("shows the rejection reason unless the card already does", () => {
    expect(renderToStaticMarkup(<FieldWorkTimelineView timeline={REJECTED} />)).toContain(
      "The client already sent these documents.",
    );
    expect(renderToStaticMarkup(<FieldWorkTimelineView timeline={REJECTED} showReason={false} />)).not.toContain(
      "The client already sent these documents.",
    );
  });
});

describe("TelecallerTasksSection with the field-work chain", () => {
  it("shows each request's status, who it waits on, the reason and its progress", () => {
    const html = renderToStaticMarkup(
      <TelecallerTasksSection
        readOnly
        tasks={[
          task("71000000-0000-4000-8000-000000000001", "Collect salary slips", timeline()),
          task("71000000-0000-4000-8000-000000000002", "Collect bank statements", REJECTED),
        ]}
      />,
    );
    expect(html).toContain('aria-label="Field tasks on this lead"');
    expect(html).toContain("Awaiting manager approval");
    expect(html).toContain("After your team manager approves");
    expect(html).toContain("Rejected");
    expect(html.match(/The client already sent these documents\./g)).toHaveLength(1);
    expect(html.match(/<summary/g)).toHaveLength(2);
    expect(html).not.toContain("<button");
  });

  it("tells the Telecaller about the approval step when raising a task", () => {
    const noop = async () => ({ ok: true as const, data: null, status: 200 });
    const html = renderToStaticMarkup(<TelecallerTasksSection tasks={[]} onRaiseTask={noop} />);
    expect(html).toContain("Your team manager approves it, then an officer is assigned.");
  });
});
