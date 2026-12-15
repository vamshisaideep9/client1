"use client";

import * as React from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { DashboardPageSkeleton } from "@/features/dashboard/dashboard-page-skeleton";

import { useAuth } from "@/components/auth/session-provider";
import { useMe } from "@/features/dashboard/me-provider";
import { canReviewCampaigns } from "@/features/dashboard/nav-items";
import { approvalTabFromSearch, CampaignApprovalsView } from "@/features/sub-admin/campaign-approvals-view";

export default function CampaignApprovalsPage() {
  const router = useRouter();
  const search = useSearchParams();
  const { session, isLoading } = useAuth();
  const { me, status } = useMe();
  const allowed = session?.role === "admin";
  React.useEffect(() => { if (!isLoading && !allowed) router.replace("/dashboard"); }, [allowed, isLoading, router]);
  // Wait for /auth/me so an Additional Admin's tabs do not flash and vanish.
  if (isLoading || !allowed || status === "loading") return <DashboardPageSkeleton />;
  return (
    <CampaignApprovalsView
      initialTab={approvalTabFromSearch(search)}
      campaignTabs={canReviewCampaigns(me?.adminGrants)}
    />
  );
}
