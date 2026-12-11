import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AgentLeadDetailView } from "@/features/agent/agent-lead-detail-view";
import { EmployeeTaskDetailView } from "@/features/employee/employee-task-detail-view";
import { TelecallerLeadDetailView } from "@/features/telecaller/telecaller-lead-detail-view";

import { NOTIFICATION_TYPE_ICON, NOTIFICATION_TYPE_LABEL } from "./notification-presenter";
import { isNoLongerAssigned, NoLongerAssigned } from "./no-longer-assigned";

// Client feedback round 5 (item 10): a lead or task notification opens that
// record's page even for someone who lost it. 403 and 404 render one state.

// Components compiled with the classic JSX runtime expect a global React.
vi.stubGlobal("React", React);

const LEAD = "11111111-2222-4333-8444-555555555555";
const LEAD_TEXT = "This lead is no longer assigned to you.";
const TASK_TEXT = "This task is no longer assigned to you.";

const failed = vi.hoisted(() => ({ status: 404 as number | null }));

function readFailure() {
  return {
    status: "error" as const,
    error: failed.status === 404 ? "Lead not found." : "Forbidden.",
    errorStatus: failed.status,
    retry: async () => {},
  };
}

vi.mock("@/features/dashboard/use-back-href", () => ({ useBackHref: (list: string) => list }));
vi.mock("@/features/telecaller/use-telecaller-lead-detail", () => ({
  useTelecallerLeadDetail: () => ({ lead: null, ...readFailure() }),
}));
vi.mock("@/features/agent/use-agent-lead-detail", () => ({
  useAgentLeadDetail: () => ({ lead: null, ...readFailure() }),
}));
vi.mock("@/features/employee/use-employee-task-detail", () => ({
  useEmployeeTaskDetail: () => ({ task: null, ...readFailure() }),
}));

function renderAt(status: number | null, view: React.ReactElement): string {
  failed.status = status;
  return renderToStaticMarkup(view);
}

beforeEach(() => {
  failed.status = 404;
});

describe("isNoLongerAssigned", () => {
  it.each([403, 404])("treats %i as no longer assigned", (status) => {
    expect(isNoLongerAssigned(status)).toBe(true);
  });

  it.each([null, 0, 401, 409, 429, 500, 503])("leaves %s to the error state", (status) => {
    expect(isNoLongerAssigned(status)).toBe(false);
  });
});

describe("NoLongerAssigned", () => {
  it("is a page heading with a way back to the list", () => {
    const html = renderToStaticMarkup(<NoLongerAssigned record="lead" listHref="/dashboard/leads" />);
    expect(html).toMatch(new RegExp(`<h1[^>]*>${LEAD_TEXT}</h1>`));
    expect(html).toContain('href="/dashboard/leads"');
    expect(html).toContain("Back to leads");
  });
});

describe.each([
  ["Telecaller", () => <TelecallerLeadDetailView leadId={LEAD} />],
  ["Agent", () => <AgentLeadDetailView leadId={LEAD} />],
])("%s lead detail page", (_, view) => {
  it("shows the same calm state for 403 and 404", () => {
    const forbidden = renderAt(403, view());
    const missing = renderAt(404, view());
    expect(missing).toContain(LEAD_TEXT);
    expect(forbidden).toBe(missing);
    expect(missing).toContain('href="/dashboard/leads"');
    expect(missing).not.toContain("Lead not found");
    expect(missing).not.toContain("Try again");
  });

  it("keeps the retryable error for a server fault", () => {
    const html = renderAt(500, view());
    expect(html).not.toContain(LEAD_TEXT);
    expect(html).toContain("Try again");
  });
});

describe("Officer task detail page", () => {
  it("shows the same task state for 403 and 404", () => {
    const forbidden = renderAt(403, <EmployeeTaskDetailView taskId={LEAD} />);
    const missing = renderAt(404, <EmployeeTaskDetailView taskId={LEAD} />);
    expect(missing).toContain(TASK_TEXT);
    expect(forbidden).toBe(missing);
    expect(missing).toContain('href="/dashboard/tasks"');
  });
});

describe("lead_updated notifications", () => {
  it("have their own label and icon", () => {
    expect(NOTIFICATION_TYPE_LABEL.lead_updated).toBe("Lead updated");
    expect(NOTIFICATION_TYPE_ICON.lead_updated).toBeDefined();
    expect(NOTIFICATION_TYPE_ICON.lead_updated).not.toBe(NOTIFICATION_TYPE_ICON.lead_assigned);
  });
});
