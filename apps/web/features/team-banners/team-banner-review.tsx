"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { FieldError } from "@/components/ui/field-error";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { NOTE_MAX, audienceSummary, formatIST, windowLabel } from "@/lib/team-banners";
import {
  decideTeamBanner,
  listTeamBannerReviews,
  type TeamBannerReviewItem,
} from "@/lib/team-banners-api";

import { TeamBannerPreview } from "./team-banner-preview";

export const TEAM_BANNER_RELOADED = "This banner changed; reloaded.";
export const REJECT_NOTE_REQUIRED = "Add a note explaining why the banner is rejected.";

/** The message after a decision fails; a version conflict reloads the queue. */
export function decisionFailureMessage(status: number, error: string): string {
  if (status === 409 && !/end time has passed/i.test(error)) return TEAM_BANNER_RELOADED;
  return error;
}

/** A rejection needs a note; an approval may carry one. */
export function rejectNoteError(note: string, approve: boolean): string | undefined {
  return approve || note.trim() ? undefined : REJECT_NOTE_REQUIRED;
}

export function TeamBannerReviewCard({
  item,
  note,
  noteError,
  busy,
  onNote,
  onDecide,
}: {
  item: TeamBannerReviewItem;
  note: string;
  noteError?: string;
  busy: boolean;
  onNote: (value: string) => void;
  onDecide: (approve: boolean) => void;
}) {
  const noteId = `team-banner-note-${item.id}`;
  const creator = item.creator_name || "A team member";
  return (
    <li className="grid gap-4 py-5 first:pt-0 last:pb-0 lg:grid-cols-[minmax(0,24rem)_minmax(0,1fr)]">
      <TeamBannerPreview banner={item} />
      <div className="min-w-0 space-y-3">
        <div className="space-y-1">
          <h3 className="font-heading text-lg font-semibold leading-snug text-brand-heading [overflow-wrap:anywhere]">
            {item.title}
          </h3>
          {item.body ? <p className="text-sm text-text-secondary [overflow-wrap:anywhere]">{item.body}</p> : null}
          {item.cta_label && item.cta_path ? (
            <p className="text-sm text-text-secondary [overflow-wrap:anywhere]">
              Button: {item.cta_label} (opens {item.cta_path})
            </p>
          ) : null}
        </div>
        <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[7rem_minmax(0,1fr)]">
          <dt className="text-text-secondary">From</dt>
          <dd className="[overflow-wrap:anywhere]">
            {creator} · {item.creator_code} · {item.creator_role_label}
          </dd>
          <dt className="text-text-secondary">Audience</dt>
          <dd>{audienceSummary(item, "reviewer")}</dd>
          <dt className="text-text-secondary">Shows</dt>
          <dd>{windowLabel(item)}</dd>
          <dt className="text-text-secondary">Sent</dt>
          <dd>{formatIST(item.created_at)}</dd>
        </dl>
        <div className="grid gap-1.5">
          <Label htmlFor={noteId}>Note (required to reject)</Label>
          <Textarea
            id={noteId}
            rows={2}
            maxLength={NOTE_MAX}
            value={note}
            disabled={busy}
            onChange={(event) => onNote(event.target.value)}
            aria-invalid={noteError ? true : undefined}
            aria-describedby={noteError ? `${noteId}-error` : undefined}
          />
          <FieldError id={`${noteId}-error`}>{noteError}</FieldError>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="button" size="sm" disabled={busy} onClick={() => onDecide(true)}>
            Approve
          </Button>
          <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => onDecide(false)}>
            Reject
          </Button>
        </div>
      </div>
    </li>
  );
}

/**
 * Team banners waiting for the caller's decision: every pending banner for the
 * Main Admin, the banners of the Sub Admins they supervise for an Additional
 * Admin (the API decides which). Nobody sees or decides their own banner.
 */
export function TeamBannerReviewQueue({ onPendingCount }: { onPendingCount?: (count: number) => void }) {
  const [rows, setRows] = React.useState<TeamBannerReviewItem[] | null>(null);
  const [loadError, setLoadError] = React.useState("");
  const [notes, setNotes] = React.useState<Record<string, string>>({});
  const [noteErrors, setNoteErrors] = React.useState<Record<string, string | undefined>>({});
  const [busyId, setBusyId] = React.useState<string | null>(null);
  const [feedback, setFeedback] = React.useState("");
  const [revision, reload] = React.useReducer((value: number) => value + 1, 0);
  const { confirm, confirmDialog } = useConfirm();
  const countRef = React.useRef(onPendingCount);
  React.useEffect(() => {
    countRef.current = onPendingCount;
  });

  React.useEffect(() => {
    let live = true;
    void listTeamBannerReviews().then((result) => {
      if (!live) return;
      if (result.ok) {
        setRows(result.data);
        setLoadError("");
        countRef.current?.(result.data.length);
      } else {
        setLoadError(result.error);
      }
    });
    return () => {
      live = false;
    };
  }, [revision]);

  async function decide(item: TeamBannerReviewItem, approve: boolean) {
    const note = notes[item.id] ?? "";
    const missing = rejectNoteError(note, approve);
    setNoteErrors((current) => ({ ...current, [item.id]: missing }));
    if (missing) {
      document.getElementById(`team-banner-note-${item.id}`)?.focus();
      return;
    }
    const creator = item.creator_name || "The creator";
    const ok = await confirm(
      approve
        ? {
            title: `Approve “${item.title}”?`,
            description: `Audience: ${audienceSummary(item, "reviewer")}. It shows from ${windowLabel(item)}.`,
            confirmLabel: "Approve banner",
          }
        : {
            title: `Reject “${item.title}”?`,
            description: `${creator} is notified with your note.`,
            confirmLabel: "Reject banner",
            destructive: true,
          },
    );
    if (!ok) return;
    setBusyId(item.id);
    const result = await decideTeamBanner(item.id, { approve, expectedVersion: item.version, note });
    setBusyId(null);
    if (result.ok) {
      setFeedback(approve ? `Approved “${item.title}”. It goes live at its start time.` : `Rejected “${item.title}”.`);
      setNotes((current) => ({ ...current, [item.id]: "" }));
    } else if (result.status === 422 && !approve) {
      setNoteErrors((current) => ({ ...current, [item.id]: result.error }));
    } else {
      setFeedback(decisionFailureMessage(result.status, result.error));
    }
    reload();
  }

  return (
    <DashboardPanel
      id="team-banner-approvals"
      title="Team banners waiting for approval"
      description="Banners from Team Managers and Relationship Managers. Approved banners go live at their start time; a rejection needs a note."
    >
      {feedback ? (
        <p role="status" className="mb-4 rounded-lg border border-border bg-muted/40 px-3 py-2 text-sm">
          {feedback}
        </p>
      ) : null}
      {loadError ? (
        <p role="alert" className="text-sm">
          {loadError}{" "}
          <Button type="button" variant="outline" size="sm" onClick={reload}>
            Try again
          </Button>
        </p>
      ) : !rows ? (
        <div role="status" aria-label="Loading team banners" className="grid gap-4 lg:grid-cols-[minmax(0,24rem)_minmax(0,1fr)]">
          <span className="sr-only">Loading team banners</span>
          <Skeleton className="aspect-video w-full" />
          <div className="space-y-3">
            <Skeleton className="h-6 w-2/3" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-16 w-full" />
          </div>
        </div>
      ) : rows.length === 0 ? (
        <p className="text-sm text-text-secondary">No team banners are waiting for your decision.</p>
      ) : (
        <ul className="divide-y divide-border" aria-label="Team banners waiting for approval">
          {rows.map((item) => (
            <TeamBannerReviewCard
              key={item.id}
              item={item}
              note={notes[item.id] ?? ""}
              noteError={noteErrors[item.id]}
              busy={busyId === item.id}
              onNote={(value) => {
                setNotes((current) => ({ ...current, [item.id]: value }));
                setNoteErrors((current) => ({ ...current, [item.id]: undefined }));
              }}
              onDecide={(approve) => void decide(item, approve)}
            />
          ))}
        </ul>
      )}
      {confirmDialog}
    </DashboardPanel>
  );
}
