"use client";

import { useLine } from "@/features/dashboard/line-provider";
import { listAdminAssignedLeads, type AdminLeadListFilters } from "@/lib/admin-api";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

const NO_FILTERS: AdminLeadListFilters = {};

export function useAdminAssignedLeads(filters: AdminLeadListFilters = NO_FILTERS) {
  const { activeLine } = useLine();
  const { data, status, error, retry } = useWorkspaceRead(
    () => listAdminAssignedLeads(filters), [activeLine, filters],
  );
  return { leads: data ?? [], loading: status === "loading", error, reload: retry };
}
