"use client";

import * as React from "react";
import { useRouter } from "next/navigation";

import { useAuth } from "@/components/auth/session-provider";
import { DashboardPageSkeleton } from "@/features/dashboard/dashboard-page-skeleton";
import { TeamBannersView } from "@/features/team-banners/team-banners-view";

// Admins and Sub Admins author team banners here; reviewers decide them on
// Campaign approvals. AppGuard (the (app) layout) enforces authentication and
// the dashboard layout marks every page noindex. This role check is a routing
// hint only: the team banner service re-reads the caller's live hierarchy.
export default function TeamBannersPage() {
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const allowed = session?.role === "admin" || session?.role === "sub_admin";
  React.useEffect(() => {
    if (!isLoading && !allowed) router.replace("/dashboard");
  }, [allowed, isLoading, router]);
  if (isLoading || !allowed) return <DashboardPageSkeleton label="Loading team banners" />;
  return <TeamBannersView />;
}
