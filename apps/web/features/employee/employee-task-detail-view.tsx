"use client";

import * as React from "react";
import { useDraftText } from "@/lib/use-draft-text";
import { ContactActions } from "@/components/contact-actions";
import { Copy, Link2, Loader2, ShieldOff, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldError, RequiredIndicator } from "@/components/ui/field-error";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { LongNoteField } from "@/features/dashboard/long-note-field";
import { staffNoteLimitError } from "@/features/dashboard/long-note";
import { DashboardBackLink, DashboardPage, DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { FieldWorkTimelineView } from "@/features/field-work/field-work-timeline-view";
import { useBackHref } from "@/features/dashboard/use-back-href";
import { FetchError } from "@/features/dashboard/fetch-error";
import { isNoLongerAssigned, NoLongerAssigned } from "@/features/dashboard/no-longer-assigned";
import type { ApiResponse } from "@/lib/api/client";
import {
  createTaskContactShareLink,
  revokeTaskContactShareLink,
  type ContactShareLink,
  type EmployeeTaskUpdate,
} from "@/lib/employee-api";
import { formatMobile } from "@/lib/phone";
import { formatReferrer, INTEREST_LABEL, LOAN_STATUS_LABEL } from "@/features/telecaller/lead-signal-filters";
import { DISPOSITION_LABEL } from "@/features/telecaller/telecaller-lead-status";

import { EmployeeTaskDocumentPanel } from "./employee-task-document-panel";
import { StaffCounterpart } from "@/features/dashboard/staff-counterpart";
import { EmployeeTaskFeedbackPanel } from "./employee-task-feedback-panel";
import { ReopenTaskDialog } from "./reopen-task-dialog";
import { ManagerNotesPanel } from "@/features/team/manager-notes-panel";
import { useEmployeeTaskDetail } from "./use-employee-task-detail";

type TaskStatusValue = NonNullable<EmployeeTaskUpdate["status"]>;
type OutcomeValue = NonNullable<EmployeeTaskUpdate["outcome"]>;

const TYPE_LABEL: Record<string, string> = {
  document_collection: "Document collection",
  property_visit: "Property visit",
  background_check: "Background check",
};

const STATUS_LABEL: Record<string, string> = {
  assigned: "Assigned",
  in_progress: "In progress",
  completed: "Completed",
  cancelled: "Cancelled",
  blocked: "Blocked",
};

const OUTCOME_LABEL: Record<string, string> = {
  clear: "Clear",
  flagged: "Flagged",
  inconclusive: "Inconclusive",
};

// Mirrors services/employee.py's _ALLOWED_TRANSITIONS. UX only — the backend
// is the real wall.
const ALLOWED_TRANSITIONS: Record<string, string[]> = {
  assigned: ["in_progress", "blocked", "cancelled"],
  in_progress: ["completed", "blocked", "cancelled"],
  blocked: ["in_progress", "cancelled"],
};

const TERMINAL = new Set(["completed", "cancelled"]);

function statusVariant(status: string): "secondary" | "default" | "outline" {
  if (status === "completed") return "default";
  if (status === "cancelled" || status === "blocked") return "outline";
  return "secondary";
}

export function EmployeeTaskDetailView({ taskId }: { taskId: string }) {
  const backHref = useBackHref("/dashboard/tasks");
  const { task, status, error, errorStatus, retry, updateTask } = useEmployeeTaskDetail(taskId);
  const [notes, setNotes, resetNotes] = useDraftText(taskId, task?.notes ?? "");
  const [outcome, setOutcome, resetOutcome] = useDraftText(taskId, task?.outcome ?? "");
  const [notesError, setNotesError] = React.useState<string>();
  const [outcomeError, setOutcomeError] = React.useState<string>();
  const [actingStatus, setActingStatus] = React.useState<string | null>(null);
  const [shareLink, setShareLink] = React.useState<ContactShareLink | null>(null);
  const [sharing, setSharing] = React.useState(false);

  if (status === "loading") {
    return (
      <div className="mx-auto w-full max-w-3xl space-y-5 px-4 sm:px-6 lg:px-10">
        <Skeleton className="h-9 w-48 rounded-lg" />
        <Skeleton className="h-72 rounded-2xl" />
      </div>
    );
  }

  if (status === "error" && isNoLongerAssigned(errorStatus)) {
    return (
      <div className="mx-auto w-full max-w-3xl px-4 sm:px-6 lg:px-10">
        <NoLongerAssigned record="task" listHref={backHref} />
      </div>
    );
  }

  if (status === "error" || !task) {
    return (
      <div className="mx-auto w-full max-w-3xl px-4 sm:px-6 lg:px-10">
        <FetchError status={errorStatus} message={error} onRetry={retry} />
      </div>
    );
  }

  const allowed = ALLOWED_TRANSITIONS[task.status] ?? [];
  const isTerminal = TERMINAL.has(task.status);
  const isBackgroundCheck = task.task_type === "background_check";
  const isPropertyVisit = task.task_type === "property_visit";
  const isDocumentCollection = task.task_type === "document_collection";
  const wantsCompletion = allowed.includes("completed");

  async function createShareLink() {
    setSharing(true);
    const response = await createTaskContactShareLink(taskId);
    setSharing(false);
    if (!response.ok) {
      toast.error("Couldn't create invitation", { description: response.error });
      return;
    }
    setShareLink(response.data);
    const url = `${window.location.origin}${response.data.share_path}`;
    if (navigator.share) {
      try {
        await navigator.share({ title: "Dhanadhara invitation", url });
      } catch {
        // A cancelled native share leaves the revocable link visible below.
      }
    }
  }

  async function copyShareLink() {
    if (!shareLink) return;
    try {
      await navigator.clipboard.writeText(`${window.location.origin}${shareLink.share_path}`);
      toast.success("Invitation link copied");
    } catch {
      toast.error("Couldn't copy invitation", {
        description: "Copy the link from your browser's share menu instead.",
      });
    }
  }

  async function revokeShareLink() {
    if (!shareLink) return;
    setSharing(true);
    const response = await revokeTaskContactShareLink(shareLink.id);
    setSharing(false);
    if (response.ok) {
      setShareLink(null);
      toast.success("Invitation revoked");
    } else {
      toast.error("Couldn't revoke invitation", { description: response.error });
    }
  }

  async function act(
    nextStatus: TaskStatusValue | null,
    opts?: { requireOutcome?: boolean; requireNotes?: boolean },
  ) {
    if (opts?.requireOutcome && !outcome) {
      setOutcomeError("Outcome is required to complete this check.");
      return;
    }
    if (opts?.requireNotes && !notes.trim()) {
      setNotesError("A note explaining the no-show is required.");
      return;
    }
    const limitError = staffNoteLimitError(notes);
    if (limitError) {
      setNotesError(limitError);
      return;
    }
    setActingStatus(nextStatus ?? "notes");
    // Always send notes (even "") so clearing the field back to blank actually
    // reaches the backend — `|| undefined` would silently drop that intent.
    const res: ApiResponse<unknown> = await updateTask({
      status: nextStatus ?? undefined,
      notes: notes.trim(),
      outcome: opts?.requireOutcome ? (outcome as OutcomeValue) : undefined,
    });
    setActingStatus(null);
    if (res.ok) {
      resetNotes();
      if (opts?.requireOutcome) resetOutcome();
      toast.success("Task updated");
    } else {
      toast.error("Couldn't update task", { description: (res as { error?: string }).error });
    }
  }

  return (
    <DashboardPage className="max-w-3xl">
      <DashboardBackLink href={backHref}>Back to tasks</DashboardBackLink>

      {/* DashboardPanel titles below render as <h2> — give the page an <h1>
          so screen-reader heading navigation has a top-level landmark. */}
      <h1 className="sr-only">{task.lead_name ?? task.lead_mobile ?? "Assigned task"}</h1>

      <DashboardPanel
        title={task.lead_name ?? task.lead_mobile ?? "Assigned task"}
        description={task.lead_mobile ? formatMobile(task.lead_mobile) : undefined}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary">{TYPE_LABEL[task.task_type] ?? task.task_type}</Badge>
            <Badge variant={statusVariant(task.status)}>{STATUS_LABEL[task.status] ?? task.status}</Badge>
            {task.outcome ? (
              <Badge variant="outline">{OUTCOME_LABEL[task.outcome] ?? task.outcome}</Badge>
            ) : null}
          </div>
        }
      >
        <h2 className="sr-only">Lead contact</h2>
        <div className="mb-3"><StaffCounterpart label="Telecaller" name={task.raised_by_telecaller_name} code={task.raised_by_telecaller_code} /></div>
        {task.lead_contact_mode === "allow" && task.lead_mobile ? (
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-sm text-text-secondary">{formatMobile(task.lead_mobile)}</span>
            <ContactActions mobile={task.lead_mobile} name={task.lead_name ?? "client"} />
          </div>
        ) : task.lead_contact_mode === "share_link" ? (
          <div className="space-y-3">
            <p className="text-sm text-text-secondary">
              The raw number is hidden. Create an expiring platform invitation to share through
              your browser or copy manually.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button type="button" size="sm" onClick={() => void createShareLink()} disabled={sharing}>
                {sharing ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <Link2 className="h-4 w-4" aria-hidden="true" />
                )}
                Create invitation
              </Button>
              {shareLink ? (
                <>
                  <Button type="button" size="sm" variant="outline" onClick={() => void copyShareLink()}>
                    <Copy className="h-4 w-4" aria-hidden="true" />
                    Copy link
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={sharing}
                    onClick={() => void revokeShareLink()}
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                    Revoke
                  </Button>
                </>
              ) : null}
            </div>
            {shareLink ? (
              <p className="text-xs text-text-secondary">
                Expires {new Date(shareLink.expires_at).toLocaleString("en-IN")}.
              </p>
            ) : null}
          </div>
        ) : (
          <p className="flex items-center gap-2 text-sm text-text-secondary">
            <ShieldOff className="h-4 w-4" aria-hidden="true" />
            Contact details are hidden by Admin policy.
          </p>
        )}
        <dl className="mt-4 grid gap-x-6 gap-y-2 border-t border-border pt-4 text-sm sm:grid-cols-2">
          {/* Absent when Admin hides "Referred by"; null when nobody referred. */}
          {task.lead_referrer !== undefined ? (
            <div data-testid="lead-referrer">
              <dt className="text-xs text-text-secondary">Referred by</dt>
              <dd className="font-medium text-text-primary">
                {formatReferrer(task.lead_referrer) ?? "No one (direct lead)"}
              </dd>
            </div>
          ) : null}
          <div>
            <dt className="text-xs text-text-secondary">Last call</dt>
            <dd className="font-medium text-text-primary">
              {task.lead_last_disposition
                ? `${DISPOSITION_LABEL[task.lead_last_disposition] ?? task.lead_last_disposition}${
                    task.lead_last_interest_level ? ` · ${INTEREST_LABEL[task.lead_last_interest_level]}` : ""
                  }`
                : "Not called yet"}
            </dd>
          </div>
          {task.lead_loan_statuses && task.lead_loan_statuses.length > 0 ? (
            <div>
              <dt className="text-xs text-text-secondary">Loan status</dt>
              <dd className="font-medium text-text-primary">
                {task.lead_loan_statuses.map((status) => LOAN_STATUS_LABEL[status] ?? status).join(", ")}
              </dd>
            </div>
          ) : null}
        </dl>
      </DashboardPanel>

      {/* Round 6: a field-work request shows who asked, approved and assigned it. */}
      {task.field_work && task.field_work.approval !== "not_required" ? (
        <DashboardPanel
          title="Request progress"
          description="Who asked for this visit, who approved it and who assigned it to you."
        >
          <FieldWorkTimelineView timeline={task.field_work} />
        </DashboardPanel>
      ) : null}
      <ManagerNotesPanel notes={task.manager_notes} />
      <DashboardPanel title="Notes">
        {task.status === "cancelled" && <div className="mb-4"><ReopenTaskDialog taskId={task.id} onReopened={retry} /></div>}
        <LongNoteField
          counterId="employee-task-notes-count"
          rows={4}
          value={isTerminal ? task.notes ?? "" : notes}
          disabled={isTerminal || actingStatus !== null}
          onChange={(e) => { setNotes(e.target.value); setNotesError(undefined); }}
          placeholder="Add details about this task"
          aria-label="Task notes"
          aria-invalid={Boolean(notesError)}
          aria-describedby={notesError ? "employee-task-notes-error" : undefined}
        />
        <FieldError id="employee-task-notes-error">{notesError}</FieldError>

        {!isTerminal && (
          <div className="mt-4 flex flex-wrap items-end gap-3">
            {isBackgroundCheck && wantsCompletion ? (
              <div className="w-48">
                <Label htmlFor="outcome">Outcome <RequiredIndicator /></Label>
                <Select disabled={actingStatus !== null} value={outcome} onValueChange={(value) => { setOutcome(value); setOutcomeError(undefined); }}>
                  <SelectTrigger id="outcome" aria-required="true" aria-invalid={Boolean(outcomeError)} aria-describedby={outcomeError ? "employee-task-outcome-error" : undefined}>
                    <SelectValue placeholder="Choose outcome" />
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(OUTCOME_LABEL).map(([value, label]) => (
                      <SelectItem key={value} value={value}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <FieldError id="employee-task-outcome-error">{outcomeError}</FieldError>
              </div>
            ) : null}

            <div className="flex flex-wrap gap-2">
              {task.status === "assigned" && allowed.includes("in_progress") ? (
                <ActionButton
                  label="Start"
                  loading={actingStatus === "in_progress"}
                  onClick={() => void act("in_progress")}
                />
              ) : null}

              {allowed.includes("in_progress") && task.status === "blocked" ? (
                <ActionButton
                  label="Resume"
                  loading={actingStatus === "in_progress"}
                  onClick={() => void act("in_progress")}
                />
              ) : null}

              {wantsCompletion ? (
                <ActionButton
                  label={isPropertyVisit ? "Mark visited" : "Complete"}
                  loading={actingStatus === "completed"}
                  onClick={() => void act("completed", { requireOutcome: isBackgroundCheck })}
                />
              ) : null}

              {isPropertyVisit && task.status === "in_progress" ? (
                <ActionButton
                  label="Mark no-show"
                  variant="outline"
                  loading={actingStatus === "cancelled"}
                  onClick={() => void act("cancelled", { requireNotes: true })}
                />
              ) : allowed.includes("cancelled") ? (
                <ActionButton
                  label="Cancel"
                  variant="outline"
                  loading={actingStatus === "cancelled"}
                  onClick={() => void act("cancelled")}
                />
              ) : null}

              {allowed.includes("blocked") ? (
                <ActionButton
                  label="Block"
                  variant="outline"
                  loading={actingStatus === "blocked"}
                  onClick={() => void act("blocked")}
                />
              ) : null}

              <ActionButton
                label="Save notes"
                variant="outline"
                loading={actingStatus === "notes"}
                onClick={() => void act(null)}
              />
            </div>
          </div>
        )}
      </DashboardPanel>

      {isDocumentCollection ? (
        <EmployeeTaskDocumentPanel taskId={task.id} disabled={isTerminal} />
      ) : null}
      {isPropertyVisit ? (
        <EmployeeTaskFeedbackPanel taskId={task.id} disabled={isTerminal} />
      ) : null}
    </DashboardPage>
  );
}

function ActionButton({
  label,
  onClick,
  loading,
  variant,
}: {
  label: string;
  onClick: () => void;
  loading: boolean;
  variant?: "default" | "outline";
}) {
  return (
    <Button type="button" size="sm" variant={variant} disabled={loading} onClick={onClick}>
      {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
      {label}
    </Button>
  );
}
