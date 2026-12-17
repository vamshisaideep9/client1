"use client";

import * as React from "react";
import { Users } from "lucide-react";

import { DashboardHeader, DashboardPage, DashboardPanel } from "@/features/dashboard/dashboard-ui";
import {
  DataTable,
  DataTablePrimaryCell,
  nextSort,
  type DataColumn,
} from "@/features/dashboard/data-table";
import { FetchError } from "@/features/dashboard/fetch-error";
import { FilterBar, filtersAreActive, matchesSearch, type FilterBarValue } from "@/features/dashboard/filter-bar";
import { FilterSelect } from "@/features/dashboard/filter-select";
import { leadProgressFilterOptions, matchesLeadProgress } from "@/features/dashboard/lead-progress";
import { LeadProgressBadge, NeedsReviewMarker } from "@/features/dashboard/lead-progress-badge";
import { compactChips, filterAriaLabel, selectFilterChip } from "@/features/dashboard/filter-options";
import { ListEmptyState, ListLoadingState, ListPagination } from "@/features/dashboard/list-states";
import { leadStatusRank } from "@/features/dashboard/list-order";
import { clampPaginationPage, paginateItems } from "@/features/dashboard/list-pagination";
import { ResubmissionBadge } from "@/features/dashboard/resubmission-badge";
import { StatusBadge, type StatusTone } from "@/features/dashboard/status-badge";
import { LIST_PAGE_SIZE } from "@/features/dashboard/use-filtered-page";
import { useProductCatalogue } from "@/features/dashboard/use-product-catalogue";
import { useLinkedRecord } from "@/features/dashboard/linked-record";
import { useUrlFilters } from "@/features/dashboard/use-url-filters";
import { LeadRefText } from "@/features/dashboard/lead-ref";
import { MultiSelect } from "@/components/ui/multi-select";
import {
  LeadHistoryFilterFields,
  leadPeopleFilterGroup,
} from "@/features/telecaller/lead-signal-filter-fields";
import { DEFAULT_LEAD_PEOPLE_FILTERS } from "@/features/telecaller/lead-signal-filters";
import { isInDateRange } from "@/lib/date-range";
import { formatDate } from "@/lib/format";
import { matchesLeadRef } from "@/lib/lead-ref";
import { formatMobile } from "@/lib/phone";
import type { AdminAssignedLead } from "@/lib/admin-api";

import {
  ASSIGNED_LEADS_URL_SCHEMA,
  DEFAULT_ASSIGNED_LEADS_URL_STATE,
  assignedLeadsServerFilters,
  assignedLeadsServerFiltersActive,
  type AssignedLeadSortKey,
} from "./assigned-leads-filters";
import { LeadDetailsDialog } from "./lead-details-dialog";
import { useAdminAssignedLeads } from "./use-admin-assigned-leads";
import { useAdminStaffOptions } from "./use-admin-staff-options";

const LINE_LABEL: Record<string, string> = { loans: "Loans", real_estate: "Real Estate" };
const ORIGIN_LABEL: Record<string, string> = { direct: "Direct", agent: "Agent referral" };
const STATUS_LABEL: Record<string, string> = { assigned: "Assigned", working: "Working" };
const STATUS_TONE: Record<string, StatusTone> = { assigned: "info", working: "success" };

const STATUS_OPTIONS = [
  { value: "assigned", label: "Assigned" },
  { value: "working", label: "Working" },
];
// Round 6 S10b: progress labels plus "Needs review".
const PROGRESS_OPTIONS = leadProgressFilterOptions(true);

/** No column: the default lead order from `list-order`. */
const DEFAULT_SORT_KEY = "default";

function officerText(lead: AdminAssignedLead): string | null {
  if (!lead.officer) return null;
  return lead.officer.name ? `${lead.officer.name} · ${lead.officer.staff_code}` : lead.officer.staff_code;
}

const LINE_OPTIONS = [
  { value: "loans", label: "Loans" },
  { value: "real_estate", label: "Real Estate" },
];

// Filters, sort and page live in the URL (round 4). Resubmitted, Expired,
// Reassigned, product, Telecaller and Officer are applied by the API, which
// pages this list; search, status, department and dates narrow the loaded
// rows here.
export function AssignedLeadsView() {
  const [view, updateView] = useUrlFilters(ASSIGNED_LEADS_URL_SCHEMA, DEFAULT_ASSIGNED_LEADS_URL_STATE, "page");
  const { resubmission, expired, reassigned, productIds, telecallerCodes, officerCodes, progress } = view;
  const serverFilters = React.useMemo(
    () =>
      assignedLeadsServerFilters({ resubmission, expired, reassigned, productIds, telecallerCodes, officerCodes }),
    [resubmission, expired, reassigned, productIds, telecallerCodes, officerCodes],
  );
  const { leads, loading, error, reload } = useAdminAssignedLeads(serverFilters);
  const catalogue = useProductCatalogue();
  const telecallerOptions = useAdminStaffOptions("telecaller");
  const officerOptions = useAdminStaffOptions("employee");
  const filters: FilterBarValue = view;
  const sort = React.useMemo(() => ({ key: view.sortKey, dir: view.sortDir }), [view.sortKey, view.sortDir]);
  const [activeId, setActiveId] = React.useState<string | null>(null);
  // A notification opens one lead with `?lead=<id>` (round 4). The dialog
  // reads it through the Admin details endpoint, so a lead outside the loaded
  // page or filters still opens, and an unknown id shows the dialog's error.
  const [linkedLeadId, clearLinkedLead] = useLinkedRecord("lead");
  const openId = activeId ?? linkedLeadId;

  const active = React.useMemo(
    () => leads.find((lead) => lead.id === openId) ?? null,
    [openId, leads],
  );
  const closeDetails = () => {
    setActiveId(null);
    if (linkedLeadId) clearLinkedLead();
  };

  const filtered = React.useMemo(() => {
    const rows = leads.filter((lead) => {
      if (filters.line !== "all" && lead.business_line !== filters.line) return false;
      if (filters.status !== "all" && lead.status !== filters.status) return false;
      if (!matchesLeadProgress(lead, progress)) return false;
      if (!isInDateRange(lead.created_at, filters.from, filters.to)) return false;
      return (
        matchesSearch(
          `${lead.name ?? ""} ${lead.mobile} ${lead.assigned_telecaller_name ?? ""} ${lead.assigned_telecaller_staff_code ?? ""}`,
          filters.search,
        ) || matchesLeadRef(filters.search, lead.lead_ref)
      );
    });
    const direction = sort.dir === "asc" ? 1 : -1;
    return [...rows].sort((left, right) => {
      // Landing order: status rank (New > Assigned > Working > … > Released),
      // newest first within a status. A column sort replaces it.
      if (sort.key === DEFAULT_SORT_KEY) {
        return (
          leadStatusRank(left.status) - leadStatusRank(right.status) ||
          right.created_at.localeCompare(left.created_at)
        );
      }
      const result =
        sort.key === "lead"
          ? (left.name ?? "").localeCompare(right.name ?? "")
          : sort.key === "telecaller"
            ? (left.assigned_telecaller_name ?? "").localeCompare(
                right.assigned_telecaller_name ?? "",
              )
            : sort.key === "status"
              ? leadStatusRank(left.status) - leadStatusRank(right.status)
              : left.created_at.localeCompare(right.created_at);
      return result * direction || left.created_at.localeCompare(right.created_at);
    });
  }, [filters, leads, sort, progress]);

  // Clamped for display only, so a list still loading never rewrites the URL.
  const total = filtered.length;
  const page = clampPaginationPage(view.page, total, LIST_PAGE_SIZE);
  const pageRows = React.useMemo(() => paginateItems(filtered, page, LIST_PAGE_SIZE), [filtered, page]);
  const setPage = (next: number) => updateView({ page: next });
  const localFilters = filtersAreActive(filters) || progress !== "all";
  const anyFilter = localFilters || assignedLeadsServerFiltersActive(view);
  const peopleActive = (telecallerCodes.length > 0 ? 1 : 0) + (officerCodes.length > 0 ? 1 : 0);
  const chips = compactChips([
    selectFilterChip("telecallerCodes", "Telecaller", telecallerCodes, telecallerOptions, () =>
      updateView({ telecallerCodes: [] }),
    ),
    selectFilterChip("officerCodes", "Officer", officerCodes, officerOptions, () => updateView({ officerCodes: [] })),
  ]);

  const columns: readonly DataColumn<AdminAssignedLead>[] = [
    {
      key: "lead",
      header: "Lead",
      sortable: true,
      cellClassName: "max-w-[18rem]",
      render: (lead) => (
        <DataTablePrimaryCell
          title={lead.name ?? "Unnamed lead"}
          subtitle={
            <>
              {formatMobile(lead.mobile)} · {ORIGIN_LABEL[lead.origin] ?? lead.origin}
              {lead.lead_ref ? " · " : null}
              <LeadRefText value={lead.lead_ref} />
              {lead.product_label ? <span className="block">{lead.product_label}</span> : null}
              <ResubmissionBadge count={lead.resubmit_count ?? 0} at={lead.last_resubmitted_at} />
              {lead.agent_expired_at ? <span className="block">Agent window ended</span> : null}
              {(lead.reassign_count ?? 0) > 0 ? (
                <span className="block">
                  Reassigned {lead.reassign_count === 1 ? "once" : `${lead.reassign_count} times`}
                </span>
              ) : null}
            </>
          }
        />
      ),
    },
    {
      key: "line",
      header: "Department",
      render: (lead) => (
        <span className="text-text-secondary">
          {LINE_LABEL[lead.business_line] ?? lead.business_line}
        </span>
      ),
    },
    {
      key: "telecaller",
      header: "Telecaller",
      sortable: true,
      render: (lead) =>
        lead.assigned_telecaller_name ? (
          <DataTablePrimaryCell
            title={lead.assigned_telecaller_name}
            subtitle={lead.assigned_telecaller_staff_code ?? undefined}
          />
        ) : (
          <span className="text-text-secondary">No active Telecaller attached</span>
        ),
    },
    {
      key: "officer",
      header: "Officer",
      render: (lead) => (
        <span className="text-text-secondary">{officerText(lead) ?? "No officer yet"}</span>
      ),
    },
    {
      key: "status",
      header: "Status",
      sortable: true,
      render: (lead) => (
        <div className="flex flex-wrap gap-1.5">
          <StatusBadge tone={STATUS_TONE[lead.status] ?? "neutral"}>
            {STATUS_LABEL[lead.status] ?? lead.status}
          </StatusBadge>
          {lead.assigned_telecaller_staff_profile_uuid ? null : (
            <StatusBadge tone="danger">Awaiting automatic repair</StatusBadge>
          )}
        </div>
      ),
    },
    {
      key: "progress",
      header: "Progress",
      render: (lead) => (
        <div className="flex flex-wrap gap-1.5">
          <LeadProgressBadge value={lead.lead_progress} />
          <NeedsReviewMarker show={lead.needs_review} />
        </div>
      ),
    },
    {
      key: "created_at",
      header: "Created",
      sortable: true,
      align: "right",
      render: (lead) => (
        <span className="tabular-nums text-text-secondary">{formatDate(lead.created_at)}</span>
      ),
    },
  ];

  return (
    <DashboardPage>
      <DashboardHeader
        title="Lead assignments"
        description="Every customer lead and the Telecaller who owns it. Open a row to correct its details."
      />

      <FilterBar
        value={filters}
        onChange={(next) => updateView(next)}
        searchLabel="Search lead assignments"
        searchPlaceholder="Lead, mobile, lead ref, Telecaller"
        statusOptions={STATUS_OPTIONS}
        lineOptions={LINE_OPTIONS}
        dateFromLabel="Created from"
        dateToLabel="Created to"
        extra={
          <>
            <FilterSelect
              label="Progress"
              value={progress}
              options={PROGRESS_OPTIONS}
              onValueChange={(value) => updateView({ progress: value })}
            />
            <LeadHistoryFilterFields filters={view} onChange={updateView} />
            <MultiSelect
              label="Product"
              ariaLabel={filterAriaLabel("Product")}
              options={catalogue.products}
              value={productIds}
              onChange={(next) => updateView({ productIds: next })}
              emptyText="No products yet."
            />
          </>
        }
        hasExternalFilters={assignedLeadsServerFiltersActive(view) || progress !== "all"}
        more={[
          leadPeopleFilterGroup({
            filters: view,
            onChange: updateView,
            telecallers: telecallerOptions,
            officers: officerOptions,
          }),
        ]}
        moreActiveCount={peopleActive}
        onClearMore={() => updateView(DEFAULT_LEAD_PEOPLE_FILTERS)}
        chips={chips}
        onClear={() =>
          updateView({ ...DEFAULT_ASSIGNED_LEADS_URL_STATE, sortKey: view.sortKey, sortDir: view.sortDir })
        }
      />

      {loading ? (
        <ListLoadingState />
      ) : error ? (
        <FetchError status={null} message={error} onRetry={() => void reload()} />
      ) : total === 0 ? (
        <ListEmptyState
          icon={Users}
          title={anyFilter ? "No leads match these filters" : "No assigned leads yet"}
          description={
            anyFilter
              ? "Try a different search, line, status, date range or filter."
              : "Leads assigned to a Telecaller will show up here."
          }
        />
      ) : (
        <DashboardPanel
          title="Assignments"
          description={localFilters ? `${total} of ${leads.length} leads` : `${leads.length} leads`}
          bodyClassName="p-0"
        >
          <DataTable
            columns={columns}
            rows={pageRows}
            rowKey={(lead) => lead.id}
            sort={sort}
            onSortChange={(key) => {
              const next = nextSort(sort, key);
              updateView({ sortKey: next.key as AssignedLeadSortKey, sortDir: next.dir });
            }}
            onRowClick={(lead) => setActiveId(lead.id)}
            rowActionLabel="Correct lead details"
            minWidth="min-w-[1000px]"
          />
          <div className="px-5 pb-4">
            <ListPagination page={page} total={total} onPageChange={setPage} />
          </div>
        </DashboardPanel>
      )}

      {openId ? (
        <LeadDetailsDialog
          key={openId}
          leadId={openId}
          leadName={active?.name ?? null}
          open
          onOpenChange={(next) => !next && closeDetails()}
          onSaved={() => void reload()}
        />
      ) : null}
    </DashboardPage>
  );
}
