"use client";

import * as React from "react";
import { ChevronRight, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldError, RequiredIndicator } from "@/components/ui/field-error";
import { Label } from "@/components/ui/label";
import { LongNoteField } from "@/features/dashboard/long-note-field";
import { DashboardPanel, type PanelHeadingLevel } from "@/features/dashboard/dashboard-ui";
import type { ApiResponse } from "@/lib/api/client";
import { apiIssuesToFieldErrors, focusFirstInvalidField } from "@/lib/form-validation";
import type { Task, TaskCreate } from "@/lib/telecaller-api";

import { validateFieldTask } from "./telecaller-lead-detail-validation";
import { StaffCounterpart } from "@/features/dashboard/staff-counterpart";
import { FIELD_WORK_STATUS_LABEL } from "@/features/field-work/field-work-timeline";
import { FieldWorkTimelineView } from "@/features/field-work/field-work-timeline-view";

// Round 6: one vocabulary for the field-work chain's statuses everywhere.
const STATUS_LABEL: Record<string, string> = FIELD_WORK_STATUS_LABEL;

/** Who the request is waiting on, before an officer has it. */
function officerFallback(task: Task): string {
  if (task.assigned_employee_profile_uuid) return "Not available";
  if (task.status === "awaiting_manager_approval") return "After your team manager approves";
  if (task.status === "rejected") return "None (rejected)";
  if (task.status === "cancelled") return "None";
  return "Awaiting assignment";
}

function statusVariant(status: string): "secondary" | "default" | "outline" {
  if (status === "completed") return "default";
  if (status === "cancelled" || status === "blocked" || status === "rejected") return "outline";
  return "secondary";
}

function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? "-"
    : d.toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

export function TelecallerTasksSection({
  tasks,
  readOnly = false,
  onRaiseTask,
  headingLevel = 2,
}: {
  tasks: Task[];
  /** The lead is closed (or a manager is viewing): list its tasks, raise no new one. */
  readOnly?: boolean;
  /** Needed unless read-only. */
  onRaiseTask?: (payload: TaskCreate) => Promise<ApiResponse<unknown>>;
  headingLevel?: PanelHeadingLevel;
}) {
  const [notes, setNotes] = React.useState("");
  const [notesError, setNotesError] = React.useState<string>();
  const [dueAt, setDueAt] = React.useState("");
  const [dueAtError, setDueAtError] = React.useState<string>();
  const [saving, setSaving] = React.useState(false);
  const formRef = React.useRef<HTMLFormElement>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!onRaiseTask) return;
    const validation = validateFieldTask({ notes, dueAt });
    setNotesError(validation.notes);
    setDueAtError(validation.dueAt);
    if (validation.notes || validation.dueAt) {
      requestAnimationFrame(() => {
        if (formRef.current) focusFirstInvalidField(formRef.current);
      });
      return;
    }
    const parsedDueAt = dueAt ? new Date(dueAt) : null;
    setSaving(true);
    const res = await onRaiseTask({
      notes: notes.trim(),
      due_at: parsedDueAt?.toISOString() ?? null,
    });
    setSaving(false);
    if (res.ok) {
      toast.success("Field task raised", {
        description: "Its progress shows below, starting with your team manager's approval when you have one.",
      });
      setNotes("");
      setNotesError(undefined);
      setDueAt("");
      setDueAtError(undefined);
    } else {
      const serverErrors = apiIssuesToFieldErrors(res.issues, {
        notes: "notes",
        due_at: "dueAt",
      });
      setNotesError(serverErrors.notes);
      setDueAtError(serverErrors.dueAt);
      if (Object.keys(serverErrors).length > 0) {
        requestAnimationFrame(() => {
          if (formRef.current) focusFirstInvalidField(formRef.current);
        });
      }
      toast.error("Couldn't raise task", { description: (res as { error?: string }).error });
    }
  }

  return (
    <DashboardPanel
      headingLevel={headingLevel}
      title="Field tasks"
      description={
        readOnly
          ? "Document-collection visits raised on this lead."
          : "Raise a document-collection visit. Your team manager approves it, then an officer is assigned."
      }
    >
      {readOnly || !onRaiseTask ? null : (
        <form ref={formRef} className="space-y-4" noValidate onSubmit={(e) => void onSubmit(e)}>
          <div>
            <Label htmlFor="task-notes">What&apos;s needed<RequiredIndicator /></Label>
            <LongNoteField
              id="task-notes"
              counterId="task-notes-count"
              name="task_notes"
              rows={2}
              value={notes}
              onChange={(e) => {
                setNotes(e.target.value);
                setNotesError(undefined);
              }}
              placeholder="e.g. Collect salary slips and bank statements"
              aria-required="true"
              aria-invalid={Boolean(notesError)}
              aria-describedby={notesError ? "task-notes-error" : undefined}
            />
            <FieldError id="task-notes-error">{notesError}</FieldError>
          </div>
          <div className="sm:w-1/2">
            <Label htmlFor="task-due">Due by (optional)</Label>
            <input
              id="task-due"
              name="task_due_at"
              type="datetime-local"
              value={dueAt}
              onChange={(e) => {
                setDueAt(e.target.value);
                setDueAtError(undefined);
              }}
              aria-invalid={Boolean(dueAtError)}
              aria-describedby={dueAtError ? "task-due-error" : undefined}
              className="flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
            />
            <FieldError id="task-due-error">{dueAtError}</FieldError>
          </div>
          <Button type="submit" size="sm" disabled={saving}>
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Raise field task
          </Button>
        </form>
      )}

      <div className={readOnly || !onRaiseTask ? undefined : "mt-5"}>
        {tasks.length === 0 ? (
          <p className="text-sm text-text-secondary">No field tasks raised yet.</p>
        ) : (
          <ul className="space-y-2" aria-label="Field tasks on this lead">
            {tasks.map((task) => (
              <li
                key={task.id}
                className="flex flex-wrap items-start justify-between gap-2 rounded-xl border border-border p-3"
              >
                <div className="min-w-0 flex-1">
                  <p className="text-sm text-text-primary">{task.notes || "Document collection"}</p>
                  <StaffCounterpart label="Officer" name={task.assigned_employee_name} code={task.assigned_employee_code} fallback={officerFallback(task)} />
                  {task.due_at ? (
                    <p className="mt-1 text-xs text-text-secondary">
                      Due: {formatDateTime(task.due_at)}
                    </p>
                  ) : null}
                  {task.field_work?.approval === "rejected" && task.field_work.rejection_reason ? (
                    <p className="mt-2 rounded-lg border border-destructive/30 bg-destructive/5 p-2 text-sm text-text-primary">
                      <span className="font-medium">Reason: </span>
                      {task.field_work.rejection_reason}
                    </p>
                  ) : null}
                  {task.field_work ? (
                    <details className="group mt-2">
                      <summary className="inline-flex min-h-11 cursor-pointer list-none items-center gap-1 text-sm text-brand-link outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">
                        <ChevronRight aria-hidden="true" className="size-4 transition-transform group-open:rotate-90 motion-reduce:transition-none" />
                        Progress<span className="sr-only"> of this field task</span>
                      </summary>
                      <FieldWorkTimelineView timeline={task.field_work} showReason={false} className="mt-1" />
                    </details>
                  ) : null}
                </div>
                <Badge variant={statusVariant(task.status)}>
                  {STATUS_LABEL[task.status] ?? task.status}
                </Badge>
              </li>
            ))}
          </ul>
        )}
      </div>
    </DashboardPanel>
  );
}
