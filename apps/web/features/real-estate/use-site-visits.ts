"use client";

import { getSiteVisits, type SiteVisit } from "@/lib/site-visits";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

export function useSiteVisits() {
  const { data, status, error, errorStatus, retry } = useWorkspaceRead(getSiteVisits, []);
  return { siteVisits: data ?? [], status, error, errorStatus, retry };
}

// Pure helper (no React, so it's testable without rendering the hook):
// the soonest visit that's still on the calendar, or undefined if there is
// none. Used by the Home summary card's "Next: <date>" hint.
export function nextUpcomingVisit(siteVisits: SiteVisit[]): SiteVisit | undefined {
  return siteVisits
    .filter((visit) => visit.status === "requested" || visit.status === "confirmed")
    .sort((a, b) => a.preferredDate.localeCompare(b.preferredDate))[0];
}
