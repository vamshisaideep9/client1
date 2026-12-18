"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import {
  DashboardHeader,
  DashboardPage,
  DashboardPanel,
  DashboardTextLink,
} from "@/features/dashboard/dashboard-ui";
import { StatusBadge } from "@/features/dashboard/status-badge";
import { audienceSummary, CREATOR_KIND_LABEL, teamBannerStatus, windowLabel } from "@/lib/team-banners";
import {
  getTeamBannerOptions,
  listMyTeamBanners,
  withdrawTeamBanner,
  type TeamBanner,
  type TeamBannerOptions,
} from "@/lib/team-banners-api";

import { TeamBannerForm } from "./team-banner-form";
import { TeamBannerPreview } from "./team-banner-preview";

const CHANGED = "This banner changed since you opened it. Your banners were reloaded; check it and try again.";

/** One of the caller's banners with its status and the actions it allows. */
export function MyTeamBannerItem({
  banner,
  busy,
  now,
  onEdit,
  onWithdraw,
}: {
  banner: TeamBanner;
  busy: boolean;
  now: number;
  onEdit: (banner: TeamBanner) => void;
  onWithdraw: (banner: TeamBanner) => void;
}) {
  const status = teamBannerStatus(banner, now);
  const pending = banner.status === "pending_approval";
  const withdrawable = pending || (banner.status === "approved" && Date.parse(banner.ends_at) > now);
  return (
    <li className="grid gap-3 py-4 first:pt-0 last:pb-0 sm:grid-cols-[9rem_minmax(0,1fr)]">
      <TeamBannerPreview banner={banner} compact className="sm:w-36" />
      <div className="min-w-0 space-y-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="min-w-0 font-semibold text-text-primary [overflow-wrap:anywhere]">{banner.title}</h3>
          <StatusBadge tone={status.tone}>{status.label}</StatusBadge>
        </div>
        <p className="text-sm text-text-secondary">
          From you as {CREATOR_KIND_LABEL[banner.creator_kind]} · {audienceSummary(banner)}
        </p>
        <p className="text-sm text-text-secondary">{windowLabel(banner)}</p>
        {banner.status === "rejected" && banner.decision_note ? (
          <p className="text-sm text-destructive [overflow-wrap:anywhere]">Reason: {banner.decision_note}</p>
        ) : null}
        {pending || withdrawable ? (
          <div className="flex flex-wrap gap-2 pt-1">
            {pending ? (
              <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => onEdit(banner)}>
                Edit
              </Button>
            ) : null}
            {withdrawable ? (
              <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => onWithdraw(banner)}>
                Withdraw
              </Button>
            ) : null}
          </div>
        ) : null}
      </div>
    </li>
  );
}

function PanelSkeleton({ label }: { label: string }) {
  return (
    <div role="status" aria-label={label} className="space-y-3">
      <span className="sr-only">{label}</span>
      <Skeleton className="h-10 w-full" />
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-10 w-2/3" />
    </div>
  );
}

/**
 * `/dashboard/team-banners`: create a banner for the people below you and
 * follow its approval. What the caller may author comes from GET options,
 * which the API derives from their live hierarchy.
 */
export function TeamBannersView() {
  const [options, setOptions] = React.useState<TeamBannerOptions | null>(null);
  const [optionsError, setOptionsError] = React.useState("");
  const [banners, setBanners] = React.useState<TeamBanner[] | null>(null);
  const [listError, setListError] = React.useState("");
  const [feedback, setFeedback] = React.useState("");
  const [editing, setEditing] = React.useState<TeamBanner | null>(null);
  const [busyId, setBusyId] = React.useState<string | null>(null);
  const [optionsRevision, reloadOptions] = React.useReducer((value: number) => value + 1, 0);
  const [revision, reload] = React.useReducer((value: number) => value + 1, 0);
  const { confirm, confirmDialog } = useConfirm();
  const [now, setNow] = React.useState(() => Date.now());

  React.useEffect(() => {
    let live = true;
    setOptionsError("");
    void getTeamBannerOptions().then((result) => {
      if (!live) return;
      if (result.ok) setOptions(result.data);
      else setOptionsError(result.error);
    });
    return () => {
      live = false;
    };
  }, [optionsRevision]);

  React.useEffect(() => {
    let live = true;
    void listMyTeamBanners().then((result) => {
      if (!live) return;
      setNow(Date.now());
      if (result.ok) {
        setBanners(result.data);
        setListError("");
      } else {
        setListError(result.error);
      }
    });
    return () => {
      live = false;
    };
  }, [revision]);

  async function withdraw(banner: TeamBanner) {
    const pending = banner.status === "pending_approval";
    const ok = await confirm({
      title: `Withdraw “${banner.title}”?`,
      description: pending
        ? "It will not be reviewed and nobody will see it. You can create a new banner afterwards."
        : "It stops showing on dashboards straight away. You can create a new banner afterwards.",
      confirmLabel: "Withdraw banner",
      cancelLabel: "Keep banner",
      destructive: true,
    });
    if (!ok) return;
    setBusyId(banner.id);
    const result = await withdrawTeamBanner(banner.id, banner.version);
    setBusyId(null);
    setFeedback(result.ok ? "Banner withdrawn." : result.status === 409 ? CHANGED : result.error);
    reload();
  }

  const kinds = options?.kinds ?? [];
  return (
    <DashboardPage>
      <DashboardHeader
        title="Team banners"
        description="Show a banner on the dashboards of the people you lead: an image, an MP4 of up to 60 seconds or a YouTube video, for the dates you choose."
        actions={
          options?.can_review ? (
            <DashboardTextLink href="/dashboard/campaign-approvals?tab=team-banners">Review team banners</DashboardTextLink>
          ) : null
        }
      />
      {feedback ? (
        <p role="status" className="rounded-lg border border-border bg-muted/40 px-3 py-2 text-sm">
          {feedback}
        </p>
      ) : null}
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,28rem)]">
        <DashboardPanel id="new-team-banner" title="New banner" description="Choose who sees it, add the message and media, and set its dates.">
          {optionsError ? (
            <p role="alert" className="text-sm">
              {optionsError}{" "}
              <Button type="button" variant="outline" size="sm" onClick={reloadOptions}>
                Try again
              </Button>
            </p>
          ) : !options ? (
            <PanelSkeleton label="Loading banner options" />
          ) : kinds.length === 0 ? (
            <p role="note" className="text-sm text-text-secondary">
              You cannot create team banners. The Main Admin, Additional Admins, Team Managers and Relationship Managers
              can.
            </p>
          ) : (
            <TeamBannerForm
              // Not the panel's id: its heading already uses "new-team-banner-title".
              idPrefix="team-banner-form"
              kinds={kinds}
              onSaved={(saved) => {
                setFeedback(
                  saved.status === "pending_approval"
                    ? `“${saved.title}” was sent for approval. You will be notified when it is reviewed.`
                    : `“${saved.title}” is published. It goes live at its start time.`,
                );
                reload();
              }}
            />
          )}
        </DashboardPanel>
        <DashboardPanel id="my-team-banners" title="My banners" description="Banners you created, newest first.">
          {listError ? (
            <p role="alert" className="text-sm">
              {listError}{" "}
              <Button type="button" variant="outline" size="sm" onClick={reload}>
                Try again
              </Button>
            </p>
          ) : !banners ? (
            <PanelSkeleton label="Loading your banners" />
          ) : banners.length === 0 ? (
            <p className="text-sm text-text-secondary">You have not created a team banner yet.</p>
          ) : (
            <ul className="divide-y divide-border" aria-label="Your team banners">
              {banners.map((banner) => (
                <MyTeamBannerItem
                  key={banner.id}
                  banner={banner}
                  now={now}
                  busy={busyId === banner.id}
                  onEdit={setEditing}
                  onWithdraw={(row) => void withdraw(row)}
                />
              ))}
            </ul>
          )}
        </DashboardPanel>
      </div>
      <Dialog open={editing !== null} onOpenChange={(open) => (open ? undefined : setEditing(null))}>
        <DialogContent preventOutsideClose className="sm:max-w-3xl">
          <DialogHeader>
            <DialogTitle>Edit team banner</DialogTitle>
            <DialogDescription>Only banners waiting for approval can be changed.</DialogDescription>
          </DialogHeader>
          {editing ? (
            <TeamBannerForm
              idPrefix="edit-team-banner"
              kinds={kinds}
              banner={editing}
              onCancel={() => setEditing(null)}
              onSaved={() => {
                setEditing(null);
                setFeedback("Changes saved. The banner is still waiting for approval.");
                reload();
              }}
              onConflict={() => {
                setEditing(null);
                setFeedback(CHANGED);
                reload();
              }}
            />
          ) : null}
        </DialogContent>
      </Dialog>
      {confirmDialog}
    </DashboardPage>
  );
}
