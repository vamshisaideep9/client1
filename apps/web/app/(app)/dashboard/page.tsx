"use client";

import { Suspense } from "react";

import { useAuth } from "@/components/auth/session-provider";
import { Skeleton } from "@/components/ui/skeleton";
import { UserProvisioningView } from "@/features/admin/user-provisioning-view";
import { AdminHome } from "@/features/admin/admin-home";
import { AgentHome } from "@/features/agent/agent-home";
import { ClientRelationshipManagerCard } from "@/features/dashboard/client-relationship-manager";
import { FetchError } from "@/features/dashboard/fetch-error";
import { useLine } from "@/features/dashboard/line-provider";
import { LoansApplications } from "@/features/dashboard/loans-applications";
import { PersonalizedPlacements } from "@/features/dashboard/personalized-placements";
import { TeamBannerCarousel } from "@/features/dashboard/team-banner-carousel";
import { useMe } from "@/features/dashboard/me-provider";
import { EmployeeHome } from "@/features/employee/employee-home";
import { RealEstateHomeSkeleton } from "@/features/real-estate/home-skeleton";
import { RealEstateHome } from "@/features/real-estate/real-estate-home";
import { ScopedSubAdminHome } from "@/features/sub-admin/scoped-sub-admin-home";
import { SubAdminHome } from "@/features/sub-admin/sub-admin-home";
import { TelecallerHome } from "@/features/telecaller/telecaller-home";

export default function DashboardPage() {
  const { session } = useAuth();
  const { me, status, error, errorStatus, retry } = useMe();
  const { activeLine } = useLine();
  const isClient = session?.role === "client";

  if (session?.role === "admin") {
    if (status === "loading") return <Skeleton className="h-32" />;
    if (me?.adminGrants && !me.adminGrants.some(g => g.action === "admin.home")) {
      return <><TeamBannerCarousel /><Suspense fallback={<Skeleton className="h-32" />}><UserProvisioningView /></Suspense></>;
    }
    return <><TeamBannerCarousel /><AdminHome /></>;
  }

  if (session?.role === "sub_admin") {
    if (status === "loading") return <Skeleton className="mx-auto mt-6 h-60 w-full max-w-5xl" />;
    if (status === "error") return <FetchError status={errorStatus} message={error} onRetry={retry} />;
    return <><TeamBannerCarousel />{me?.subAdminAccess ? <ScopedSubAdminHome access={me.subAdminAccess} /> : <SubAdminHome />}</>;
  }

  if (session?.role === "telecaller") {
    return <><TeamBannerCarousel /><PersonalizedPlacements businessLine={activeLine} /><TelecallerHome /></>;
  }

  if (session?.role === "employee") {
    return <><TeamBannerCarousel /><PersonalizedPlacements businessLine={activeLine} /><EmployeeHome /></>;
  }

  if (session?.role === "agent") {
    const agentLine = session.businessLine === "real_estate" ? "real_estate" : "loans";
    return (
      <>
        <TeamBannerCarousel />
        <PersonalizedPlacements showBanners businessLine={agentLine} />
        <AgentHome />
      </>
    );
  }

  if (!isClient) {
    return (
      <div className="mx-auto w-full max-w-5xl px-4 sm:px-6 lg:px-10">
        <div className="rounded-xl border border-border bg-card p-6">
          <p className="text-sm text-text-secondary">
            This dashboard is for client accounts. Your role&apos;s workspace isn&apos;t available
            here yet.
          </p>
        </div>
      </div>
    );
  }

  if (status === "loading") {
    return (
      <div className="mx-auto w-full max-w-5xl space-y-5 px-4 sm:px-6 lg:px-10">
        <Skeleton className="h-9 w-48 rounded-lg" />
        <Skeleton className="h-64 rounded-2xl" />
      </div>
    );
  }

  if (status === "error") {
    return (
      <div className="mx-auto w-full max-w-5xl px-4 sm:px-6 lg:px-10">
        <FetchError status={errorStatus} message={error} onRetry={retry} />
      </div>
    );
  }

  if (activeLine === "real_estate") {
    return <><PersonalizedPlacements showBanners businessLine="real_estate" /><Suspense fallback={<RealEstateHomeSkeleton />}><RealEstateHome /></Suspense><ClientRelationshipManagerCard line="real_estate" /></>;
  }

  // profiles may be empty briefly right after signup (backfilled by the scheduler);
  // the applications view still renders its own empty state, so nothing to gate on me here.
  void me;
  return <><PersonalizedPlacements showBanners businessLine="loans" /><LoansApplications /><ClientRelationshipManagerCard line="loans" /></>;
}
