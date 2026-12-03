"use client";

import * as React from "react";

import {
  listAdminAssignedLeads,
  type AdminAssignedLead,
  type AdminLeadListFilters,
} from "@/lib/admin-api";

const NO_FILTERS: AdminLeadListFilters = {};

// Fetches the read-only assigned/working-lead relationship list. The round 4
// filters (Resubmitted, Expired, Reassigned, product, Telecaller, Officer)
// apply on the server, which pages the list, so a change refetches; a stale
// response from an earlier filter never replaces a newer one. Pass memoised
// `filters`.
export function useAdminAssignedLeads(filters: AdminLeadListFilters = NO_FILTERS) {
  const [leads, setLeads] = React.useState<AdminAssignedLead[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const latest = React.useRef(0);

  const load = React.useCallback(async () => {
    const request = ++latest.current;
    setLoading(true);
    setError(null);
    const leadsRes = await listAdminAssignedLeads(filters);
    if (request !== latest.current) return;
    if (leadsRes.ok) setLeads(leadsRes.data);
    else setError(leadsRes.error);
    setLoading(false);
  }, [filters]);

  React.useEffect(() => {
    void load();
  }, [load]);

  return { leads, loading, error, reload: load };
}
