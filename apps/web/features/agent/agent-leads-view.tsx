"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { PhoneCall, SearchX } from "lucide-react";

import { LeadRefText } from "@/features/dashboard/lead-ref";
import { Button } from "@/components/ui/button";
import { ResubmissionBadge } from "@/features/dashboard/resubmission-badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DashboardHeader, DashboardPage, DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { ROW_ELIGIBILITY_OPTIONS } from "@/features/dashboard/eligibility";
import {
  EligibilitySummaryCards,
  NotAcceptedList,
  RowEligibilityBadge,
  notAcceptedTabLabel,
} from "@/features/dashboard/eligibility-ui";
import { EMPTY_FILTERS, FilterBar } from "@/features/dashboard/filter-bar";
import { compactChips, optionsFromLabels, textFilterChip, selectFilterChip } from "@/features/dashboard/filter-options";
import { FilterSelect } from "@/features/dashboard/filter-select";
import { leadProgressFilterOptions } from "@/features/dashboard/lead-progress";
import { LeadProgressBadge, NeedsReviewMarker } from "@/features/dashboard/lead-progress-badge";
import { staffOptions } from "@/features/dashboard/lead-list-url";
import { ListEmptyState } from "@/features/dashboard/list-states";
import { ListPagination, clampPaginationPage, paginateItems } from "@/features/dashboard/list-pagination";
import { FetchError } from "@/features/dashboard/fetch-error";
import { sortLeadsByDefaultOrder } from "@/features/dashboard/list-order";
import { detailHref } from "@/features/dashboard/url-filters";
import { useEligibility } from "@/features/dashboard/use-eligibility";
import { useProductCatalogue } from "@/features/dashboard/use-product-catalogue";
import { useUrlFilters } from "@/features/dashboard/use-url-filters";
import {
  LeadHistoryFilterFields,
  leadPeopleFilterGroup,
  leadSignalFilterGroups,
} from "@/features/telecaller/lead-signal-filter-fields";
import {
  DEFAULT_LEAD_PEOPLE_FILTERS,
  EXPIRED_OPTIONS, RESUBMISSION_OPTIONS, REASSIGNED_OPTIONS,
  clearedLeadSignalFilters,
  leadHistoryFiltersActive,
  leadSignalActiveCount,
  leadSignalChips,
  leadSignalOptions,
} from "@/features/telecaller/lead-signal-filters";
import { getAgentLeadEligibility, listAgentLeadAttempts, resubmitAgentLead } from "@/lib/agent-api";
import { formatMobile } from "@/lib/phone";
import { cn } from "@/lib/utils";

import {
  AGENT_LEAD_STATUS_LABEL,
  AGENT_LEAD_URL_SCHEMA,
  DEFAULT_AGENT_LEAD_FILTERS,
  DEFAULT_AGENT_LEAD_URL_STATE,
  agentLeadScope,
  filterAgentLeads,
  type AgentLeadFilters,
  type AgentLeadUrlState,
} from "./agent-lead-filters";
import { AssignedStaff, assignedStaffText } from "./assigned-staff";
import { useAgentLeads } from "./use-agent-leads";
import { AGENT_LEAD_EXPIRY_POLICY, formatAgentLeadExpiry } from "./lead-expiry";
import { ResubmitLeadButton } from "./resubmit-lead-button";

const STATUS_STYLE: Record<string, string> = {
  new: "bg-muted text-text-secondary",
  assigned: "bg-brand-cta-tint text-brand-link",
  working: "bg-warning/10 text-warning",
  converted: "bg-success/10 text-success",
  closed: "bg-muted text-text-secondary",
  released: "bg-muted text-text-secondary",
  expired: "bg-destructive/10 text-destructive",
};

const STATUS_OPTIONS = optionsFromLabels(AGENT_LEAD_STATUS_LABEL);
const NOUN = { one: "lead", many: "leads" };
// Round 6 progress with "Needs review" (user decision of 2026-12-18).
const PROGRESS_OPTIONS = leadProgressFilterOptions(true);

// The agent's introduced-lead list. Row click opens the lead detail page,
// where the requirement can still be edited until a telecaller picks it up.
// CS-024 adds lead eligibility: a summary, an Eligibility filter and badge,
// and a "Not accepted" tab of introductions the platform turned away.
export function AgentLeadsView() {
  const router = useRouter();
  const { items: loaded, loading, error, reload } = useAgentLeads();
  const eligibility = useEligibility(getAgentLeadEligibility, listAgentLeadAttempts);
  // Tab, filters and page live in the URL (round 4): opening a lead and
  // coming Back restores this exact view.
  const [view, updateView, listSearch] = useUrlFilters(AGENT_LEAD_URL_SCHEMA, DEFAULT_AGENT_LEAD_URL_STATE, "page");
  const filters: AgentLeadFilters = view;
  const tab = view.tab;
  const setTab = (next: string) => updateView({ tab: next as AgentLeadUrlState["tab"], page: view.page });

  const scope = React.useMemo(() => agentLeadScope(loaded), [loaded]);
  const catalogue = useProductCatalogue(scope.loans);
  const options = React.useMemo(() => leadSignalOptions(catalogue, loaded), [catalogue, loaded]);
  // Open leads first (New > Assigned > Working > Converted > Closed > Released > Expired).
  const sorted = React.useMemo(() => sortLeadsByDefaultOrder(loaded, (lead) => lead.status), [loaded]);
  const items = React.useMemo(() => filterAgentLeads(sorted, filters, scope), [sorted, filters, scope]);
  const telecallerOptions = React.useMemo(() => staffOptions(loaded.map((lead) => lead.telecaller)), [loaded]);
  const officerOptions = React.useMemo(() => staffOptions(loaded.map((lead) => lead.officer)), [loaded]);

  // Clamped for display only, so a list still loading never rewrites the URL.
  const page = clampPaginationPage(view.page, items.length);
  const pageItems = paginateItems(items, page);
  const setPage = (next: number) => updateView({ page: next });

  const patch = (next: Partial<AgentLeadFilters>) => updateView(next);
  const peopleActive = (filters.telecallerCodes.length > 0 ? 1 : 0) + (filters.officerCodes.length > 0 ? 1 : 0);
  const moreActive = leadSignalActiveCount(filters, scope) + peopleActive
    + Number(filters.eligibility !== "all") + Number(filters.progress !== "all")
    + Number(filters.resubmission !== "all") + Number(filters.reassigned !== "all");
  const more = [
    {
      title: "Lead history",
      content: <>
        <FilterSelect label="Progress" value={filters.progress} options={PROGRESS_OPTIONS}
          onValueChange={(progress) => patch({ progress })} />
        <FilterSelect label="Eligibility" value={filters.eligibility} options={ROW_ELIGIBILITY_OPTIONS}
          onValueChange={(eligibility) => patch({ eligibility })} />
        <LeadHistoryFilterFields filters={filters} onChange={patch} only={["resubmission", "reassigned"]} />
      </>,
    },
    ...leadSignalFilterGroups({ filters, onChange: patch, scope, options, lead: false }),
    leadPeopleFilterGroup({
      filters,
      onChange: patch,
      telecallers: telecallerOptions,
      officers: officerOptions,
    }),
  ];
  const chips = compactChips([
    textFilterChip("search", "Search", filters.search, () => patch({ search: "" })),
    selectFilterChip("status", "Status", filters.status, STATUS_OPTIONS, () => patch({ status: "all" })),
    selectFilterChip("expired", "Expiry", filters.expired, EXPIRED_OPTIONS, () => patch({ expired: "all" })),
    selectFilterChip("resubmission", "Resubmission", filters.resubmission, RESUBMISSION_OPTIONS, () => patch({ resubmission: "all" })),
    selectFilterChip("reassigned", "Reassignment", filters.reassigned, REASSIGNED_OPTIONS, () => patch({ reassigned: "all" })),
    selectFilterChip("progress", "Progress", filters.progress, PROGRESS_OPTIONS, () => patch({ progress: "all" })),
    selectFilterChip("eligibility", "Eligibility", filters.eligibility, ROW_ELIGIBILITY_OPTIONS, () =>
      patch({ eligibility: "all" }),
    ),
    ...leadSignalChips(filters, patch, scope, options),
    selectFilterChip("telecallerCodes", "Telecaller", filters.telecallerCodes, telecallerOptions, () =>
      patch({ telecallerCodes: [] }),
    ),
    selectFilterChip("officerCodes", "Officer", filters.officerCodes, officerOptions, () =>
      patch({ officerCodes: [] }),
    ),
  ]);
  // The detail page's Back link returns to this exact view (validated there).
  const leadHref = (id: string) => detailHref(`/dashboard/leads/${id}`, "/dashboard/leads", listSearch);

  const reloadAll = () => {
    void reload();
    void eligibility.reload();
  };

  return (
    <DashboardPage>
      <DashboardHeader
        title="Leads"
        description="Leads you have introduced, and whether each one counts for you."
        actions={
          <div className="flex flex-wrap gap-2">
          <Button asChild variant="outline"><Link href="/dashboard/leads/bulk">Bulk upload</Link></Button>
          <Button asChild className="bg-brand-cta text-white hover:bg-brand-cta/90">
            <Link href="/dashboard/leads/new">
              <PhoneCall className="h-4 w-4" aria-hidden="true" />
              Introduce a lead
            </Link>
          </Button>
          </div>
        }
      />

      <EligibilitySummaryCards
        summary={eligibility.summary}
        loading={eligibility.loading}
        noun={NOUN}
        eligibleHint="Accepted and counted for you"
        duplicateHint="Already registered or linked"
      />

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="h-auto w-full justify-start overflow-x-auto sm:w-fit">
          <TabsTrigger value="leads">{loading ? "Leads" : `Leads (${loaded.length})`}</TabsTrigger>
          <TabsTrigger value="not-accepted">{notAcceptedTabLabel(eligibility.total)}</TabsTrigger>
        </TabsList>

        <TabsContent value="leads" className="mt-4 space-y-4">
          {loading ? (
            <Skeleton className="h-40 rounded-xl" />
          ) : error ? (
            <FetchError status={null} message={error} onRetry={reloadAll} />
          ) : loaded.length === 0 ? (
            <ListEmptyState
              icon={PhoneCall}
              title="No leads introduced yet"
              description="Introduce a lead to start tracking it here."
            />
          ) : (
            <>
              <FilterBar
                value={{ ...EMPTY_FILTERS, search: filters.search, status: filters.status }}
                onChange={(next) => patch({ search: next.search, status: next.status })}
                searchLabel="Search leads by name, mobile or lead ref"
                searchPlaceholder="Name, mobile or lead ref"
                statusOptions={STATUS_OPTIONS}
                showLine={false}
                showDates={false}
                extra={<LeadHistoryFilterFields filters={filters} onChange={patch} only={["expired"]} />}
                hasExternalFilters={filters.eligibility !== "all" || filters.progress !== "all" || leadHistoryFiltersActive(filters)}
                more={more}
                moreActiveCount={moreActive}
                onClearMore={() => patch({ ...clearedLeadSignalFilters(filters), ...DEFAULT_LEAD_PEOPLE_FILTERS, eligibility: "all", progress: "all", resubmission: "all", reassigned: "all" })}
                chips={chips}
                onClear={() => patch(DEFAULT_AGENT_LEAD_FILTERS)}
              />
              <DashboardPanel
                title="Introduced leads"
                description={`Tap a lead to view its details. ${AGENT_LEAD_EXPIRY_POLICY}`}
              >
                {items.length === 0 ? (
                  <ListEmptyState
                    icon={SearchX}
                    title="No leads match these filters"
                    description="Change or clear the filters to see more leads."
                    className="bg-muted/20"
                  />
                ) : (
                  <>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-sm" aria-label="Introduced leads">
                        <thead className="border-b border-border text-xs uppercase tracking-wide text-text-secondary">
                          <tr>
                            <th className="px-5 py-3 font-medium">Lead</th>
                            <th className="px-5 py-3 font-medium">Status</th>
                            <th className="px-5 py-3 font-medium">Eligibility</th>
                            <th className="hidden px-5 py-3 font-medium lg:table-cell">Telecaller</th>
                            <th className="hidden px-5 py-3 font-medium lg:table-cell">Officer</th>
                            <th className="hidden px-5 py-3 font-medium md:table-cell">Registered</th>
                            <th className="px-5 py-3 font-medium">Agent window</th>
                          </tr>
                        </thead>
                        <tbody>
                          {pageItems.map((lead) => (
                            <tr
                              key={lead.id}
                              onClick={() => router.push(leadHref(lead.id))}
                              className="cursor-pointer border-b border-border transition-colors last:border-0 hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            >
                              <td className="px-5 py-4">
                                <Link href={leadHref(lead.id)} onClick={(event) => event.stopPropagation()} className="inline-flex min-h-11 items-center rounded font-semibold text-brand-link underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">{lead.name ?? "Unnamed lead"}</Link>
                                <p className="text-xs text-text-secondary">
                                  {formatMobile(lead.mobile)}
                                  {lead.lead_ref ? " · " : null}
                                  <LeadRefText value={lead.lead_ref} />
                                </p>
                                {lead.product_label ? (
                                  <p className="text-xs text-text-secondary">{lead.product_label}</p>
                                ) : null}
                                {lead.telecaller || lead.officer ? (
                                  <p className="mt-1 text-xs text-text-secondary lg:hidden">
                                    {[assignedStaffText(lead.telecaller), assignedStaffText(lead.officer)].filter(Boolean).join(" | ")}
                                  </p>
                                ) : null}
                                <ResubmissionBadge count={lead.resubmit_count} at={lead.last_resubmitted_at} />
                              </td>
                              <td className="px-5 py-4">
                                <div className="flex flex-col items-start gap-1.5">
                                  <span
                                    className={cn(
                                      "inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium",
                                      STATUS_STYLE[lead.status] ?? "bg-muted text-text-secondary",
                                    )}
                                  >
                                    {AGENT_LEAD_STATUS_LABEL[lead.status] ?? lead.status}
                                  </span>
                                  {/* Round 6 S10b progress, and its review flag since 2026-12-18. */}
                                  <LeadProgressBadge value={lead.lead_progress} hint={false} />
                                  <NeedsReviewMarker show={lead.needs_review} />
                                </div>
                              </td>
                              <td className="px-5 py-4">
                                <RowEligibilityBadge row={lead} />
                              </td>
                              <td className="hidden px-5 py-4 lg:table-cell">
                                <AssignedStaff staff={lead.telecaller} />
                              </td>
                              <td className="hidden px-5 py-4 lg:table-cell">
                                <AssignedStaff staff={lead.officer} />
                              </td>
                              <td className="hidden px-5 py-4 text-text-secondary md:table-cell">
                                {lead.registered ? "Account created" : "Not registered yet"}
                              </td>
                              <td className="px-5 py-4 text-xs text-text-secondary">
                                <p>
                                  {formatAgentLeadExpiry(lead.status, lead.expires_at, lead.expired_at, {
                                    resubmittable: lead.resubmittable,
                                  })}
                                </p>
                                {lead.resubmittable ? (
                                  <ResubmitLeadButton
                                    className="mt-2"
                                    leadName={lead.name}
                                    onResubmit={() => resubmitAgentLead(lead.id)}
                                    onDone={reloadAll}
                                  />
                                ) : null}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <ListPagination page={page} total={items.length} onPageChange={setPage} label="Introduced leads pages" />
                  </>
                )}
              </DashboardPanel>
            </>
          )}
        </TabsContent>

        <TabsContent value="not-accepted" className="mt-4">
          <DashboardPanel
            title="Not accepted"
            description="Numbers you tried to introduce that were turned away, and why."
            bodyClassName="p-4 sm:p-5"
          >
            <NotAcceptedList
              attempts={eligibility.attempts}
              total={eligibility.total}
              loading={eligibility.loading}
              error={eligibility.attemptsError}
              onRetry={() => void eligibility.reload()}
              emptyDescription="When a number you introduce is already registered, linked to another enquiry or past your window, it is listed here."
              label="Leads not accepted"
            />
          </DashboardPanel>
        </TabsContent>
      </Tabs>
    </DashboardPage>
  );
}
