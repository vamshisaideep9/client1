"use client";

import * as React from "react";
import { CheckCircle2, Inbox, Layers3, Megaphone, Percent } from "lucide-react";

import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DashboardHeader, DashboardPage } from "@/features/dashboard/dashboard-ui";
import { TeamBannerReviewQueue } from "@/features/team-banners/team-banner-review";
import { cn } from "@/lib/utils";

import { BannersView } from "./banners-view";
import { OffersView } from "./offers-view";

export type ApprovalTab = "banners" | "offers" | "team-banners";

const TRIGGER_CLASS =
  "!h-auto min-h-12 min-w-0 flex-wrap gap-1.5 whitespace-normal rounded-lg px-3 py-3 data-[state=active]:bg-brand-blue data-[state=active]:text-white dark:data-[state=active]:bg-brand-blue dark:data-[state=active]:text-white";

/** The tab a link asks for (`?tab=team-banners`, or the older `?type=offers`). */
export function approvalTabFromSearch(search: { get: (key: string) => string | null }): ApprovalTab {
  if (search.get("tab") === "team-banners") return "team-banners";
  if (search.get("tab") === "offers" || search.get("type") === "offers") return "offers";
  return "banners";
}

/**
 * Admin's single review desk for campaigns and team banners.
 *
 * Authoring moved to `/dashboard/banners` and `/dashboard/offers`, one page per
 * kind, because an author works on one at a time. A reviewer works the other
 * way round -- they clear a queue -- so the tabs stay together here.
 *
 * The desk opens filtered to `pending_approval` and each tab carries its
 * outstanding count, so a reviewer sees the workload before opening anything.
 * Previously both tabs opened on every campaign ever created, with nothing
 * distinguishing the three items that needed a decision from the hundred that
 * did not.
 *
 * Team banners (round 5) are reviewed by every Admin for the Sub Admins they
 * supervise, so that tab is always present; the campaign tabs need a campaign
 * grant (`campaignTabs`).
 */
export function CampaignApprovalsView({
  initialTab = "banners",
  campaignTabs = true,
}: {
  initialTab?: ApprovalTab;
  /** False for an Additional Admin without a banner, offer or content grant. */
  campaignTabs?: boolean;
}) {
  const [tab, setTab] = React.useState<ApprovalTab>(campaignTabs ? initialTab : "team-banners");
  const [pendingBanners, setPendingBanners] = React.useState(0);
  const [pendingOffers, setPendingOffers] = React.useState(0);
  const [pendingTeamBanners, setPendingTeamBanners] = React.useState(0);
  const waiting = (campaignTabs ? pendingBanners + pendingOffers : 0) + pendingTeamBanners;

  return (
    <DashboardPage>
      <DashboardHeader
        title="Campaign approvals"
        description={
          campaignTabs
            ? "Review campaign details and artwork, and team banners from the managers you supervise. Edit pending banners, approve, or request changes."
            : "Review team banners from the managers you supervise."
        }
        actions={
          <span
            className={
              waiting
                ? "inline-flex items-center gap-2 rounded-full border border-warning/40 bg-warning/10 px-3 py-1.5 text-sm font-medium text-warning"
                : "inline-flex items-center gap-2 rounded-full border border-border bg-muted/40 px-3 py-1.5 text-sm font-medium text-text-secondary"
            }
          >
            {waiting ? (
              <Inbox className="h-4 w-4" aria-hidden />
            ) : (
              <CheckCircle2 className="h-4 w-4" aria-hidden />
            )}
            {waiting
              ? `${waiting} ${waiting === 1 ? "item" : "items"} waiting`
              : "Nothing waiting for review"}
          </span>
        }
      />
      <Tabs
        value={tab}
        onValueChange={(value) => setTab(value as ApprovalTab)}
        className="space-y-4"
      >
        <TabsList
          aria-label="Approval type"
          className={cn(
            "grid !h-auto w-full gap-1 rounded-xl border border-border bg-muted/50 p-1",
            campaignTabs ? "max-w-3xl grid-cols-3" : "max-w-xs grid-cols-1",
          )}
        >
          {campaignTabs ? (
            <>
              <TabsTrigger value="banners" className={TRIGGER_CLASS}>
                <Layers3 className="h-4 w-4" aria-hidden />
                Banners
                <PendingBadge count={pendingBanners} />
              </TabsTrigger>
              <TabsTrigger value="offers" className={TRIGGER_CLASS}>
                <Percent className="h-4 w-4" aria-hidden />
                Dashboard offers
                <PendingBadge count={pendingOffers} />
              </TabsTrigger>
            </>
          ) : null}
          <TabsTrigger value="team-banners" className={TRIGGER_CLASS}>
            <Megaphone className="h-4 w-4" aria-hidden />
            Team banners
            <PendingBadge count={pendingTeamBanners} />
          </TabsTrigger>
        </TabsList>
        {/* Every tab stays mounted so its pending count is known before the
            reviewer has opened it -- an empty badge would otherwise look like
            "nothing to do" on a queue that has never been rendered. */}
        {campaignTabs ? (
          <>
            <TabsContent value="banners" forceMount hidden={tab !== "banners"}>
              <BannersView
                embedded
                initialStatus="pending_approval"
                onPendingCount={setPendingBanners}
              />
            </TabsContent>
            <TabsContent value="offers" forceMount hidden={tab !== "offers"}>
              <OffersView embedded initialStatus="pending_approval" onPendingCount={setPendingOffers} />
            </TabsContent>
          </>
        ) : null}
        <TabsContent value="team-banners" forceMount hidden={tab !== "team-banners"}>
          <TeamBannerReviewQueue onPendingCount={setPendingTeamBanners} />
        </TabsContent>
      </Tabs>
    </DashboardPage>
  );
}

function PendingBadge({ count }: { count: number }) {
  if (!count) return null;
  return (
    <span
      className="ml-1 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-warning px-1.5 text-[11px] font-semibold tabular-nums text-white dark:text-background"
      aria-label={`${count} awaiting review`}
    >
      {count}
    </span>
  );
}
