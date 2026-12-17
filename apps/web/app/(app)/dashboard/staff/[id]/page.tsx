"use client";

import * as React from "react";
import { useParams, useRouter } from "next/navigation";

import { useAuth } from "@/components/auth/session-provider";
import { StaffOverviewView } from "@/features/admin/staff-overview/staff-overview-view";
import { DashboardPageSkeleton } from "@/features/dashboard/dashboard-page-skeleton";

// Admin-only route. UX gate only: GET /api/v1/admin/staff/{id}/overview
// requires a platform Admin (and, for an Additional Admin, the overview grant
// and the person's departments), and answers 404 for anyone out of scope.
export default function StaffOverviewPage() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const { session, isLoading } = useAuth();
  const allowed = session?.role === "admin";

  React.useEffect(() => {
    if (!isLoading && !allowed) router.replace("/dashboard");
  }, [isLoading, allowed, router]);

  if (isLoading || !allowed) return <DashboardPageSkeleton />;
  return <StaffOverviewView staffId={params.id} />;
}
