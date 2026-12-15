"use client";

import * as React from "react";
import { Loader2 } from "lucide-react";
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
import {
  getClientRelationshipManagerOptions,
  setClientRelationshipManager,
  type ClientRelationshipManager,
  type ClientRelationshipManagerOption,
} from "@/lib/client-relationships";
import { ACCESS_LINES } from "@/lib/sub-admin-access";

import { relationshipManagerText } from "./agent-relationship-manager";

const NONE = "none";

type Line = keyof typeof ACCESS_LINES;

/**
 * One client profile's Relationship Manager with a "Change" dialog. Only the
 * Main Admin can change it; the API refuses everyone else and the dialog
 * shows that refusal. Events stop here so the account row behind it does not
 * open (the dialog's portal still bubbles through React).
 */
export function ClientRelationshipManagerField({
  clientProfileId,
  clientName,
  line,
  manager,
  onChanged,
}: {
  clientProfileId: string;
  clientName: string;
  line: Line;
  manager: ClientRelationshipManager | null | undefined;
  onChanged: (manager: ClientRelationshipManager | null) => void;
}) {
  const [open, setOpen] = React.useState(false);
  const [options, setOptions] = React.useState<ClientRelationshipManagerOption[]>();
  const [error, setError] = React.useState("");
  const [choice, setChoice] = React.useState<string>(NONE);
  const [saving, setSaving] = React.useState(false);
  const groupId = React.useId();
  const lineLabel = ACCESS_LINES[line];

  async function openDialog() {
    setOpen(true);
    setOptions(undefined);
    setError("");
    setChoice(manager?.staff_profile_id ?? NONE);
    const result = await getClientRelationshipManagerOptions(clientProfileId);
    if (result.ok) {
      setOptions(result.data.options);
      setChoice(result.data.relationship_manager?.staff_profile_id ?? NONE);
    } else setError(result.error);
  }

  async function save() {
    setSaving(true);
    const result = await setClientRelationshipManager(clientProfileId, choice === NONE ? null : choice);
    setSaving(false);
    if (!result.ok) {
      setError(result.error);
      return;
    }
    onChanged(result.data.relationship_manager ?? null);
    toast.success(
      result.data.relationship_manager
        ? `${relationshipManagerText(result.data.relationship_manager)} is now ${clientName}'s ${lineLabel} Relationship Manager`
        : `${clientName} has no ${lineLabel} Relationship Manager now`,
    );
    setOpen(false);
  }

  return (
    <div
      className="flex flex-wrap items-center gap-2"
      onClick={(event) => event.stopPropagation()}
      onKeyDown={(event) => event.stopPropagation()}
    >
      <span className="min-w-0 break-words text-xs">
        <span className="text-text-secondary">{lineLabel}: </span>
        <span className="font-medium text-text-primary">{relationshipManagerText(manager)}</span>
      </span>
      <Button type="button" size="sm" variant="outline" className="h-7 px-2 text-xs"
        aria-label={`Change ${clientName}'s ${lineLabel} Relationship Manager`}
        onClick={() => void openDialog()}>
        Change
      </Button>
      <Dialog open={open} onOpenChange={(next) => !saving && setOpen(next)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{lineLabel} Relationship Manager for {clientName}</DialogTitle>
            <DialogDescription>
              A Client has one Relationship Manager per department. Choosing no one also stops automatic assignment for this
              Client.
            </DialogDescription>
          </DialogHeader>
          {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}
          {options === undefined && !error ? (
            <p role="status" className="flex items-center gap-2 text-sm text-text-secondary">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Loading Relationship Managers…
            </p>
          ) : null}
          {options ? (
            <fieldset className="space-y-1" aria-describedby={`${groupId}-hint`}>
              <legend className="sr-only">Relationship Manager</legend>
              <p id={`${groupId}-hint`} className="text-xs text-text-secondary">
                Sub Admins with Relationship Manager access on {lineLabel}.
              </p>
              <label className="flex min-h-11 items-center gap-3 rounded-md px-2 text-sm hover:bg-muted/50">
                <input type="radio" name={groupId} value={NONE} checked={choice === NONE} onChange={() => setChoice(NONE)} />
                No Relationship Manager
              </label>
              {options.map((option) => (
                <label key={option.staff_profile_id}
                  className="flex min-h-11 items-center gap-3 rounded-md px-2 text-sm hover:bg-muted/50">
                  <input type="radio" name={groupId} value={option.staff_profile_id}
                    checked={choice === option.staff_profile_id} onChange={() => setChoice(option.staff_profile_id)} />
                  <span className="min-w-0">
                    <span className="block font-medium">{option.name ?? option.staff_code}</span>
                    <span className="block text-xs text-text-secondary">
                      {option.staff_code} · {option.client_count} {option.client_count === 1 ? "Client" : "Clients"}
                      {option.current ? " · current" : ""}
                    </span>
                  </span>
                </label>
              ))}
              {options.length === 0 ? (
                <p className="text-sm text-text-secondary">
                  No Sub Admin has Relationship Manager access on {lineLabel} yet. Give one access in Users first.
                </p>
              ) : null}
            </fieldset>
          ) : null}
          <DialogFooter>
            <Button type="button" variant="outline" disabled={saving} onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="button" disabled={saving || options === undefined || choice === (manager?.staff_profile_id ?? NONE)}
              onClick={() => void save()}>
              {saving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
              Save
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
