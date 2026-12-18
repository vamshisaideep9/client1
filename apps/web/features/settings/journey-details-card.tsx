"use client";

import * as React from "react";
import { flushSync } from "react-dom";
import { useWorkspaceRead } from "@/lib/use-workspace-read";
import { useDraftText } from "@/lib/use-draft-text";
import { FilePenLine, Loader2 } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field-error";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { useLine } from "@/features/dashboard/line-provider";
import { fieldErrorProps, focusFirstInvalidField, placeApiErrors, type FieldErrors } from "@/lib/form-validation";
import {
  getClientLeadDetails,
  updateClientLeadDetails,
  type LeadDetails,
  type LeadDetailsPatch,
} from "@/lib/lead-details-api";

const OWNER_LABEL: Record<string, string> = {
  agent: "Agent supplied",
  client: "You supplied",
  telecaller: "Telecaller supplied",
  admin: "Admin supplied",
  system: "System managed",
  unclaimed: "Unclaimed",
  legacy_locked: "Legacy record",
};

function notesFrom(details: LeadDetails): string {
  const notes = details.requirement?.notes;
  return typeof notes === "string" ? notes : "";
}

function OwnerBadge({ owner }: { owner?: string }) {
  return <Badge variant="outline">{owner ? OWNER_LABEL[owner] ?? owner : "Not supplied"}</Badge>;
}

export function JourneyDetailsCard() {
  const { activeLine } = useLine();
  const { data: details, error, status, retry: load } = useWorkspaceRead(
    () => getClientLeadDetails(activeLine), [activeLine],
  );
  const [name, setName, resetName] = useDraftText(details?.id, details?.name ?? "");
  const [notes, setNotes, resetNotes] = useDraftText(details?.id, details ? notesFrom(details) : "");
  const [saving, setSaving] = React.useState(false);
  const [errors, setErrors] = React.useState<FieldErrors<"name" | "notes">>({});
  const formRef = React.useRef<HTMLFormElement>(null);
  const requestId = React.useRef(0);
  React.useEffect(() => {
    setSaving(false);
    setErrors({});
    resetName();
    resetNotes();
    return () => { requestId.current += 1; };
  }, [activeLine, resetName, resetNotes]);

  if (status === "loading") return <Skeleton className="h-72 rounded-xl" />;

  if (error || !details) {
    return (
      <section className="rounded-xl border border-border bg-card p-6">
        <h2 className="text-sm font-semibold text-text-primary">Journey details</h2>
        <p className="mt-2 text-sm text-text-secondary">
          {error ?? "No journey details are available for this department."}
        </p>
        <Button type="button" variant="outline" className="mt-4" onClick={() => void load()}>
          Try again
        </Button>
      </section>
    );
  }

  const canEditName = details.editable_fields.includes("name");
  const canEditNotes = details.editable_fields.includes("requirement.notes");
  const normalizedName = name.trim() || null;
  const normalizedNotes = notes.trim() || null;
  const nameChanged = canEditName && normalizedName !== details.name;
  const notesChanged = canEditNotes && normalizedNotes !== (notesFrom(details) || null);
  const canSave = (nameChanged || notesChanged) && !saving;

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!details || !canSave) return;
    const payload: LeadDetailsPatch = {};
    if (nameChanged) payload.name = normalizedName;
    if (notesChanged) payload.notes = normalizedNotes;

    const currentRequest = ++requestId.current;
    setSaving(true);
    setErrors({});
    const result = await updateClientLeadDetails(activeLine, payload);
    if (currentRequest !== requestId.current) return;
    if (!result.ok) {
      const { fieldErrors, formError } = placeApiErrors<"name" | "notes">(result, {
        ...(canEditName ? { name: "name" } : {}),
        ...(canEditNotes ? { notes: "notes" } : {}),
      });
      flushSync(() => {
        setErrors(fieldErrors);
        setSaving(false);
      });
      if (formRef.current) focusFirstInvalidField(formRef.current);
      if (formError) toast.error("Could not update journey details", { description: formError });
      if (result.status === 403 || result.status === 409) void load();
      return;
    }
    await load();
    if (currentRequest !== requestId.current) return;
    resetName();
    resetNotes();
    setSaving(false);
    toast.success("Journey details updated");
  }

  return (
    <form ref={formRef} onSubmit={save} className="space-y-5 rounded-xl border border-border bg-card p-6">
      <div className="flex items-start gap-3">
        <FilePenLine className="mt-0.5 h-5 w-5 text-brand-link" aria-hidden="true" />
        <div>
          <h2 className="text-sm font-semibold text-text-primary">Journey details</h2>
          <p className="mt-1 text-sm text-text-secondary">
            You can correct details you supplied. Details supplied by an Agent stay with that
            Agent, and operational updates are recorded separately.
          </p>
        </div>
      </div>

      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Label htmlFor="journey-name">Lead name</Label>
          <OwnerBadge owner={details.field_owners.name} />
        </div>
        <Input
          id="journey-name"
          value={canEditName ? name : details.name ?? ""}
          onChange={(event) => {
            setName(event.target.value);
            setErrors((current) => ({ ...current, name: undefined }));
          }}
          disabled={!canEditName || saving}
          maxLength={100}
          autoComplete="name"
          {...fieldErrorProps("journey-name-error", errors.name)}
        />
        <FieldError id="journey-name-error">{errors.name}</FieldError>
      </div>

      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Label htmlFor="journey-notes">Journey notes</Label>
          <OwnerBadge owner={details.field_owners["requirement.notes"]} />
        </div>
        <Textarea
          id="journey-notes"
          value={canEditNotes ? notes : notesFrom(details)}
          onChange={(event) => {
            setNotes(event.target.value);
            setErrors((current) => ({ ...current, notes: undefined }));
          }}
          disabled={!canEditNotes || saving}
          maxLength={1000}
          rows={4}
          placeholder="Add information that will help us understand your requirement."
          {...fieldErrorProps("journey-notes-error", errors.notes)}
        />
        <FieldError id="journey-notes-error">{errors.notes}</FieldError>
      </div>

      {!canEditName && !canEditNotes ? (
        <p className="text-xs text-text-secondary">
          These fields are read-only because another creator supplied them or this journey is
          complete.
        </p>
      ) : null}

      <div className="flex justify-end">
        <Button type="submit" disabled={!canSave}>
          {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
          Save journey details
        </Button>
      </div>
    </form>
  );
}
