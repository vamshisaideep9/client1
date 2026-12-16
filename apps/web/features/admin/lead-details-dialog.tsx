"use client";

import { LeadRefBadge } from "@/features/dashboard/lead-ref";
import { ChatInquiries } from "@/features/dashboard/chat-inquiries";

import * as React from "react";
import { useWorkspaceRead } from "@/lib/use-workspace-read";
import { useDraftText } from "@/lib/use-draft-text";
import { Loader2, PencilLine } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldError, RequiredIndicator } from "@/components/ui/field-error";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { requiredTextError } from "@/lib/form-validation";
import {
  getAdminLeadDetails,
  updateAdminLeadDetails,
  type AdminLeadDetailsPatch,
  type LeadDetails,
} from "@/lib/lead-details-api";
import {
  REQUEST_KIND_LABEL,
  formatAppliedAt,
  statusLabel,
} from "@/features/telecaller/telecaller-requests";
import { LeadClosedNotice } from "@/features/dashboard/lead-closed-notice";

const OWNER_LABEL: Record<string, string> = {
  agent: "Agent",
  client: "Client",
  telecaller: "Telecaller",
  admin: "Admin",
  system: "System",
  unclaimed: "Unclaimed",
  legacy_locked: "Legacy locked",
};

function notesFrom(details: LeadDetails): string {
  const notes = details.requirement?.notes;
  return typeof notes === "string" ? notes : "";
}

function OwnershipBadge({ owner }: { owner?: string }) {
  return <Badge variant="outline">Owner: {owner ? OWNER_LABEL[owner] ?? owner : "None"}</Badge>;
}

/**
 * Uncontrolled by default (it renders its own "Correct details" trigger). Pass
 * `open`/`onOpenChange` to drive it from a clickable table row instead, in
 * which case the trigger button is dropped.
 */
export function LeadDetailsDialog({
  leadId,
  leadName,
  onSaved,
  open: controlledOpen,
  onOpenChange,
}: {
  leadId: string;
  leadName: string | null;
  onSaved?: () => void;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
}) {
  const nameId = React.useId();
  const notesId = React.useId();
  const reasonId = React.useId();
  const [uncontrolledOpen, setUncontrolledOpen] = React.useState(false);
  const controlled = controlledOpen !== undefined;
  const open = controlled ? controlledOpen : uncontrolledOpen;
  const setOpen = React.useCallback(
    (next: boolean) => {
      if (controlled) onOpenChange?.(next);
      else setUncontrolledOpen(next);
    },
    [controlled, onOpenChange],
  );
  const { data: details, status, error, retry: load } = useWorkspaceRead(
    () => getAdminLeadDetails(leadId), [leadId], { enabled: open },
  );
  const [name, setName, resetName] = useDraftText(leadId, details?.name ?? "");
  const [notes, setNotes, resetNotes] = useDraftText(leadId, details ? notesFrom(details) : "");
  const [reason, setReason] = React.useState("");
  const [reasonError, setReasonError] = React.useState<string>();
  const [saving, setSaving] = React.useState(false);
  React.useEffect(() => {
    resetName();
    resetNotes();
    setReason("");
    setReasonError(undefined);
  }, [open, leadId, resetName, resetNotes]);

  const normalizedName = name.trim() || null;
  const normalizedNotes = notes.trim() || null;
  const nameChanged = details !== null && normalizedName !== details.name;
  const notesChanged = details !== null && normalizedNotes !== (notesFrom(details) || null);
  // Round 5 (item 11): a closed lead is final, Admin included (the server
  // refuses the edit with 409 and returns no editable fields for it).
  const readOnly = details?.status === "closed";
  const canSave = (nameChanged || notesChanged) && !saving && !readOnly;

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!details || !canSave) return;
    const validationError = requiredTextError(reason, "Correction reason", 500);
    setReasonError(validationError);
    if (validationError) return;
    const payload: AdminLeadDetailsPatch = { reason: reason.trim() };
    if (nameChanged) payload.name = normalizedName;
    if (notesChanged) payload.notes = normalizedNotes;

    setSaving(true);
    const result = await updateAdminLeadDetails(leadId, payload);
    setSaving(false);
    if (!result.ok) {
      toast.error("Could not correct lead details", { description: result.error });
      return;
    }
    toast.success("Lead details corrected", {
      description: "The original field ownership was preserved and the reason was audited.",
    });
    setOpen(false);
    onSaved?.();
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      {controlled ? null : (
        <DialogTrigger asChild>
          <Button type="button" variant="outline">
            <PencilLine className="h-4 w-4" />
            Correct details
          </Button>
        </DialogTrigger>
      )}
      <DialogContent preventOutsideClose className="max-w-lg">
        <DialogHeader>
          <DialogTitle>{readOnly ? "Lead details" : "Correct lead details"}</DialogTitle>
          <DialogDescription>
            {leadName ?? details?.name ?? "Unnamed lead"}.{" "}
            {readOnly
              ? "Read-only: this lead can no longer be corrected."
              : "Admin corrections keep the original creator ownership and require an audit reason."}
          </DialogDescription>
        </DialogHeader>

        {status === "loading" ? (
          <div className="flex justify-center py-12">
            <Loader2 className="h-6 w-6 animate-spin text-brand-heading" aria-label="Loading" />
          </div>
        ) : error || !details ? (
          <div className="rounded-lg border border-border p-4 text-sm text-text-secondary">
            <p>{error ?? "Lead details are unavailable."}</p>
            <Button type="button" variant="outline" className="mt-3" onClick={() => void load()}>
              Try again
            </Button>
          </div>
        ) : (
          <form onSubmit={save} className="space-y-4">
            <LeadRefBadge value={details.lead_ref} />
            {readOnly ? <LeadClosedNotice /> : null}
            <section aria-labelledby={`${nameId}-requests`} className="space-y-2">
              <h3 id={`${nameId}-requests`} className="text-sm font-medium text-text-primary">
                Applications & requests
              </h3>
              {details.requests.length === 0 ? (
                <p className="text-sm text-text-secondary">Nothing applied for on this lead yet.</p>
              ) : (
                <ul className="max-h-48 space-y-2 overflow-y-auto">
                  {details.requests.map((request) => (
                    <li
                      key={`${request.kind}:${request.id}`}
                      className="rounded-lg border border-border px-3 py-2 text-sm"
                    >
                      <span className="font-medium text-text-primary">{request.title}</span>
                      <span className="block text-xs text-text-secondary">
                        {REQUEST_KIND_LABEL[request.kind]} · {statusLabel(request.status)} · applied{" "}
                        <time dateTime={request.applied_at}>{formatAppliedAt(request.applied_at)}</time>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <ChatInquiries inquiries={details.chat_inquiries} />

            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Label htmlFor={nameId}>Lead name</Label>
                <OwnershipBadge owner={details.field_owners.name} />
              </div>
              <Input
                id={nameId}
                value={name}
                onChange={(event) => setName(event.target.value)}
                maxLength={100}
                disabled={saving}
                readOnly={readOnly}
              />
            </div>

            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Label htmlFor={notesId}>Journey notes</Label>
                <OwnershipBadge owner={details.field_owners["requirement.notes"]} />
              </div>
              <Textarea
                id={notesId}
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
                maxLength={1000}
                rows={4}
                disabled={saving}
                readOnly={readOnly}
              />
            </div>

            {readOnly ? null : (
              <div className="space-y-2">
                <Label htmlFor={reasonId}>Correction reason <RequiredIndicator /></Label>
                <Textarea
                  id={reasonId}
                  value={reason}
                  onChange={(event) => { setReason(event.target.value); setReasonError(undefined); }}
                  maxLength={500}
                  rows={3}
                  required
                  disabled={saving}
                  placeholder="Record how this correction was verified. Do not include unnecessary personal data."
                  aria-invalid={Boolean(reasonError)}
                  aria-describedby={reasonError ? `${reasonId}-error` : `${reasonId}-help`}
                />
                <FieldError id={`${reasonId}-error`}>{reasonError}</FieldError>
                <p id={`${reasonId}-help`} className="text-xs text-text-secondary">
                  The reason and changed field names are written to the audit log; field values are
                  not copied there.
                </p>
              </div>
            )}

            {readOnly ? null : (
              <DialogFooter>
                <Button type="submit" disabled={!canSave}>
                  {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  Save correction
                </Button>
              </DialogFooter>
            )}
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}
