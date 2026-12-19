"use client";

import * as React from "react";
import { ChevronRight, ClipboardList, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { FieldError, RequiredIndicator } from "@/components/ui/field-error";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { FetchError } from "@/features/dashboard/fetch-error";
import { useLinkedRecord } from "@/features/dashboard/linked-record";
import { ListLoadingState } from "@/features/dashboard/list-states";
import { StatusBadge } from "@/features/dashboard/status-badge";
import { apiIssuesToFieldErrors } from "@/lib/form-validation";
import {
  approveFieldWork,
  assignFieldWork,
  getFieldWorkQueue,
  getFieldWorkRequest,
  rejectFieldWork,
  type FieldWorkOfficer,
  type FieldWorkRow,
} from "@/lib/field-work-api";
import { useWorkspaceRead } from "@/lib/use-workspace-read";
import { cn } from "@/lib/utils";

import {
  FIELD_WORK_STATUS_LABEL,
  FIELD_WORK_STATUS_TONE,
  REJECTION_REASON_MAX,
  assignmentDeadlineText,
  officerChoices,
  personLabel,
  validateRejectReason,
} from "./field-work-timeline";
import { FieldWorkTimelineView } from "./field-work-timeline-view";

const LINE_LABEL: Record<FieldWorkRow["business_line"], string> = {
  loans: "Loans",
  real_estate: "Real Estate",
};

function formatWhen(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

function EmptyQueue({ children }: { children: React.ReactNode }) {
  return (
    <p className="flex items-center justify-center gap-2 py-6 text-center text-sm text-text-secondary">
      <ClipboardList aria-hidden="true" className="size-4 shrink-0" />
      {children}
    </p>
  );
}

function requestTitle(row: FieldWorkRow): string {
  return row.lead_ref ? `Lead ${row.lead_ref}` : "Field-work request";
}

/** The facts every card shows: lead, department/product, what's needed, who asked. */
function RequestSummary({ row }: { row: FieldWorkRow }) {
  const requestedBy = personLabel(row.timeline.requested_by);
  return (
    <div className="min-w-0 space-y-1">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-medium text-text-primary">{requestTitle(row)}</h3>
        <StatusBadge tone={FIELD_WORK_STATUS_TONE[row.status]}>{FIELD_WORK_STATUS_LABEL[row.status]}</StatusBadge>
      </div>
      <p className="text-xs text-text-secondary">
        {LINE_LABEL[row.business_line]}
        {row.product_label ? ` · ${row.product_label}` : ""}
        {requestedBy ? ` · Requested by ${requestedBy}` : ""}
        {" · "}
        <time dateTime={row.created_at}>{formatWhen(row.created_at)}</time>
      </p>
      {row.notes ? <p className="text-sm text-text-primary">{row.notes}</p> : null}
      {row.due_at ? (
        <p className="text-xs text-text-secondary">
          Needed by <time dateTime={row.due_at}>{formatWhen(row.due_at)}</time>
        </p>
      ) : null}
    </div>
  );
}

function RequestCard({
  row,
  highlighted,
  children,
}: {
  row: FieldWorkRow;
  highlighted: boolean;
  children?: React.ReactNode;
}) {
  const ref = React.useRef<HTMLLIElement>(null);
  React.useEffect(() => {
    if (highlighted) ref.current?.scrollIntoView({ block: "center" });
  }, [highlighted]);
  return (
    <li
      ref={ref}
      id={`field-work-${row.id}`}
      data-testid={`field-work-${row.id}`}
      className={cn(
        "space-y-3 rounded-xl border border-border bg-card p-4",
        highlighted && "ring-2 ring-ring",
      )}
    >
      <RequestSummary row={row} />
      {children}
    </li>
  );
}

function ApprovalCard({
  row,
  highlighted,
  onApprove,
  onReject,
  busy,
}: {
  row: FieldWorkRow;
  highlighted: boolean;
  onApprove: (row: FieldWorkRow) => void;
  onReject: (row: FieldWorkRow) => void;
  busy: boolean;
}) {
  return (
    <RequestCard row={row} highlighted={highlighted}>
      {row.can_review ? (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" onClick={() => onApprove(row)} disabled={busy}>
            {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
            Approve<span className="sr-only"> {requestTitle(row)}</span>
          </Button>
          <Button size="sm" variant="outline" onClick={() => onReject(row)} disabled={busy}>
            Reject<span className="sr-only"> {requestTitle(row)}</span>
          </Button>
        </div>
      ) : (
        <p className="text-xs text-text-secondary">You can view this request but not decide it.</p>
      )}
    </RequestCard>
  );
}

function AssignmentCard({
  row,
  officers,
  highlighted,
  onAssigned,
}: {
  row: FieldWorkRow;
  officers: FieldWorkOfficer[];
  highlighted: boolean;
  onAssigned: () => void;
}) {
  const choices = officerChoices(officers, row);
  const [officer, setOfficer] = React.useState("");
  const [error, setError] = React.useState<string>();
  const [busy, setBusy] = React.useState(false);
  const selectId = `field-work-officer-${row.id}`;
  const errorId = `${selectId}-error`;
  const deadline = assignmentDeadlineText(row.timeline.assignment_due_at, new Date());

  async function assign() {
    if (!officer) {
      setError("Choose an officer from your team.");
      return;
    }
    setBusy(true);
    const res = await assignFieldWork(row.id, officer);
    setBusy(false);
    if (res.ok) {
      toast.success("Officer assigned");
      onAssigned();
      return;
    }
    const fieldErrors = apiIssuesToFieldErrors(res.issues, { officer_staff_profile_uuid: "officer" });
    if (fieldErrors.officer) {
      setError(fieldErrors.officer);
      return;
    }
    toast.error("Couldn't assign the officer", { description: res.error });
    onAssigned();
  }

  return (
    <RequestCard row={row} highlighted={highlighted}>
      {deadline ? (
        <p className="text-sm font-medium text-warning" data-testid="field-work-deadline">
          {deadline}
        </p>
      ) : null}
      {row.can_assign ? (
        choices.length === 0 ? (
          <p className="text-sm text-text-secondary">
            No active officer in your {LINE_LABEL[row.business_line]} team. It will be assigned automatically.
          </p>
        ) : (
          <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
            <div className="w-full sm:w-72">
              <Label htmlFor={selectId}>
                Officer<RequiredIndicator />
              </Label>
              <Select
                value={officer}
                onValueChange={(value) => {
                  setOfficer(value);
                  setError(undefined);
                }}
              >
                <SelectTrigger
                  id={selectId}
                  className="mt-1 w-full"
                  aria-invalid={Boolean(error)}
                  aria-describedby={error ? errorId : undefined}
                >
                  <SelectValue placeholder="Choose an officer" />
                </SelectTrigger>
                <SelectContent>
                  {choices.map((choice) => (
                    <SelectItem key={choice.staff_profile_uuid} value={choice.staff_profile_uuid}>
                      {choice.first_name} {choice.last_name} ({choice.staff_code}) · {choice.open_tasks} open
                      {choice.loan_specialty_label ? ` · ${choice.loan_specialty_label}` : ""}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <FieldError id={errorId}>{error}</FieldError>
            </div>
            <Button size="sm" className="sm:mt-6" onClick={() => void assign()} disabled={busy}>
              {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
              Assign<span className="sr-only"> {requestTitle(row)}</span>
            </Button>
          </div>
        )
      ) : (
        <p className="text-xs text-text-secondary">You can view this request but not assign it.</p>
      )}
    </RequestCard>
  );
}

function RecentCard({ row, highlighted }: { row: FieldWorkRow; highlighted: boolean }) {
  return (
    <RequestCard row={row} highlighted={highlighted}>
      <details open={highlighted} className="group">
        <summary className="inline-flex min-h-11 cursor-pointer list-none items-center gap-1 text-sm text-brand-link outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">
          <ChevronRight aria-hidden="true" className="size-4 transition-transform group-open:rotate-90 motion-reduce:transition-none" />
          Progress<span className="sr-only"> of {requestTitle(row)}</span>
        </summary>
        <FieldWorkTimelineView timeline={row.timeline} className="mt-2" />
      </details>
    </RequestCard>
  );
}

function RejectDialog({
  row,
  onClose,
  onDone,
}: {
  row: FieldWorkRow | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const [reason, setReason] = React.useState("");
  const [error, setError] = React.useState<string>();
  const [busy, setBusy] = React.useState(false);

  React.useEffect(() => {
    setReason("");
    setError(undefined);
  }, [row?.id]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!row) return;
    const problem = validateRejectReason(reason);
    if (problem) {
      setError(problem);
      return;
    }
    setBusy(true);
    const res = await rejectFieldWork(row.id, reason.trim());
    setBusy(false);
    if (res.ok) {
      toast.success("Request rejected");
      onDone();
      return;
    }
    const fieldErrors = apiIssuesToFieldErrors(res.issues, { reason: "reason" });
    if (fieldErrors.reason) {
      setError(fieldErrors.reason);
      return;
    }
    toast.error("Couldn't reject the request", { description: res.error });
    onDone();
  }

  return (
    <Dialog open={row !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent preventOutsideClose className="max-w-lg">
        {row ? (
          <form noValidate onSubmit={(event) => void submit(event)}>
            <DialogHeader>
              <DialogTitle>Reject field-work request</DialogTitle>
              <DialogDescription>
                {requestTitle(row)}. The Telecaller sees your reason on the request.
              </DialogDescription>
            </DialogHeader>
            <div className="mt-4 space-y-2">
              <Label htmlFor="field-work-reject-reason">
                Reason<RequiredIndicator />
              </Label>
              <Textarea
                id="field-work-reject-reason"
                value={reason}
                onChange={(event) => {
                  setReason(event.target.value);
                  setError(undefined);
                }}
                maxLength={REJECTION_REASON_MAX}
                placeholder="e.g. The client already sent these documents; no phone numbers or emails"
                aria-required="true"
                aria-invalid={Boolean(error)}
                aria-describedby={error ? "field-work-reject-reason-error" : undefined}
              />
              <FieldError id="field-work-reject-reason-error">{error}</FieldError>
            </div>
            <DialogFooter className="mt-4 gap-2 sm:gap-2">
              <Button type="button" variant="outline" onClick={onClose} disabled={busy}>
                Cancel
              </Button>
              <Button type="submit" variant="destructive" disabled={busy}>
                {busy ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : null}
                Reject request
              </Button>
            </DialogFooter>
          </form>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

/** A request opened from a notification that is no longer in either queue. */
function LinkedRequest({ taskId, onClear }: { taskId: string; onClear: () => void }) {
  const { state, retry } = useWorkspaceRead(() => getFieldWorkRequest(taskId), [taskId]);
  if (state.status === "loading") return <ListLoadingState rows={1} />;
  if (state.status === "error" && state.code !== 404) {
    return <FetchError status={state.code} message={state.error} onRetry={retry} />;
  }
  if (state.status === "error") {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border p-4 text-sm text-text-secondary" role="status">
        This request is no longer in your field-work requests.
        <Button size="sm" variant="outline" onClick={onClear}>
          Dismiss
        </Button>
      </div>
    );
  }
  return (
    <ul aria-label="Opened request">
      <RecentCard row={state.data} highlighted />
    </ul>
  );
}

export function FieldWorkPanel() {
  const { state, retry } = useWorkspaceRead(getFieldWorkQueue, []);
  const [linkedTaskId, clearLinked] = useLinkedRecord("task");
  const [rejecting, setRejecting] = React.useState<FieldWorkRow | null>(null);
  const [approving, setApproving] = React.useState<string | null>(null);

  if (state.status === "error") {
    return <FetchError status={state.code} message={state.error} onRetry={retry} />;
  }
  if (state.status === "loading") return <ListLoadingState rows={3} />;

  const approvals = state.data.approvals ?? [];
  const assignments = state.data.assignments ?? [];
  const recent = state.data.recent ?? [];
  const officers = state.data.officers ?? [];
  const listed = new Set([...approvals, ...assignments, ...recent].map((row) => row.id));

  async function approve(row: FieldWorkRow) {
    setApproving(row.id);
    const res = await approveFieldWork(row.id);
    setApproving(null);
    if (res.ok) {
      toast.success(
        res.data.status === "awaiting_officer_assignment"
          ? "Approved. An Officers' team manager will assign an officer."
          : "Approved",
      );
    } else {
      toast.error("Couldn't approve the request", { description: res.error });
    }
    void retry();
  }

  return (
    <div className="space-y-5">
      {linkedTaskId && !listed.has(linkedTaskId) ? (
        <LinkedRequest taskId={linkedTaskId} onClear={clearLinked} />
      ) : null}

      <DashboardPanel
        title="Waiting for your approval"
        description="Field-work requests from your Telecallers. Approve to send one to an Officers' team manager, or reject it with a reason."
      >
        {approvals.length === 0 ? (
          <EmptyQueue>Nothing to approve. New requests from your team appear here.</EmptyQueue>
        ) : (
          <ul className="space-y-3" aria-label="Requests waiting for your approval">
            {approvals.map((row) => (
              <ApprovalCard
                key={row.id}
                row={row}
                highlighted={row.id === linkedTaskId}
                busy={approving === row.id}
                onApprove={(target) => void approve(target)}
                onReject={setRejecting}
              />
            ))}
          </ul>
        )}
      </DashboardPanel>

      <DashboardPanel
        title="Waiting for an officer"
        description="Approved requests your Officer team can take. Pick an officer before the deadline, or it is assigned automatically."
      >
        {assignments.length === 0 ? (
          <EmptyQueue>Nothing to assign. Approved requests for your Officer team appear here.</EmptyQueue>
        ) : (
          <ul className="space-y-3" aria-label="Requests waiting for an officer">
            {assignments.map((row) => (
              <AssignmentCard
                key={row.id}
                row={row}
                officers={officers}
                highlighted={row.id === linkedTaskId}
                onAssigned={() => void retry()}
              />
            ))}
          </ul>
        )}
      </DashboardPanel>

      <DashboardPanel title="Recent requests" description="Requests in your team's chain, with who did what and when.">
        {recent.length === 0 ? (
          <EmptyQueue>No other requests in your team&apos;s chain yet.</EmptyQueue>
        ) : (
          <ul className="space-y-3" aria-label="Recent field-work requests">
            {recent.map((row) => (
              <RecentCard key={row.id} row={row} highlighted={row.id === linkedTaskId} />
            ))}
          </ul>
        )}
      </DashboardPanel>

      <RejectDialog
        row={rejecting}
        onClose={() => setRejecting(null)}
        onDone={() => {
          setRejecting(null);
          void retry();
        }}
      />
    </div>
  );
}
