// The Admin "Lead assignments" list as kept in the URL (client feedback round
// 4): search, status, progress (round 6 S10b), department and created dates
// filter the loaded page in the browser, while Resubmitted, Expired, Reassigned, product, Telecaller
// and Officer go to the API, which pages the list (limit/offset), so they
// must narrow before the page is cut. Pure, for unit tests.

import type { FilterBarValue } from "@/features/dashboard/filter-bar";
import { LEAD_PROGRESS_FILTER_VALUES } from "@/features/dashboard/lead-progress";
import {
  LEAD_HISTORY_URL_SCHEMA,
  LEAD_PEOPLE_URL_SCHEMA,
  sortUrlSchema,
  type UrlSort,
} from "@/features/dashboard/lead-list-url";
import {
  choiceCodec,
  dateCodec,
  pageCodec,
  textCodec,
  uuidListCodec,
  type UrlSchema,
} from "@/features/dashboard/url-filters";
import {
  DEFAULT_LEAD_HISTORY_FILTERS,
  DEFAULT_LEAD_PEOPLE_FILTERS,
  leadHistoryFiltersActive,
  type LeadHistoryFilters,
  type LeadPeopleFilters,
  type YesNoFilter,
} from "@/features/telecaller/lead-signal-filters";
import type { AdminLeadListFilters } from "@/lib/admin-api";

export const ASSIGNED_LEAD_SORT_KEYS = ["default", "lead", "telecaller", "status", "created_at"] as const;
export type AssignedLeadSortKey = (typeof ASSIGNED_LEAD_SORT_KEYS)[number];

export type AssignedLeadsUrlState = FilterBarValue &
  LeadHistoryFilters &
  LeadPeopleFilters &
  UrlSort<AssignedLeadSortKey> & {
    /** Financial products (loan type ids); any of these. */
    productIds: string[];
    /** Derived progress, "needs_review" or "all"; narrows the loaded page. */
    progress: string;
    page: number;
  };

export const DEFAULT_ASSIGNED_LEADS_URL_STATE: AssignedLeadsUrlState = {
  search: "",
  status: "all",
  line: "all",
  kind: "all",
  from: "",
  to: "",
  ...DEFAULT_LEAD_HISTORY_FILTERS,
  ...DEFAULT_LEAD_PEOPLE_FILTERS,
  productIds: [],
  progress: "all",
  sortKey: "default",
  sortDir: "asc",
  page: 0,
};

/** `/dashboard/admin-leads?line=loans&reassigned=yes&product=<id>,<id>&officer=EM-…&page=2`. */
export const ASSIGNED_LEADS_URL_SCHEMA: UrlSchema<AssignedLeadsUrlState> = {
  search: { key: "q", codec: textCodec(100) },
  status: { key: "status", codec: choiceCodec<string>(["all", "assigned", "working"]) },
  line: { key: "line", codec: choiceCodec<string>(["all", "loans", "real_estate"]) },
  kind: { key: "kind", codec: choiceCodec<string>(["all"]) },
  from: { key: "from", codec: dateCodec },
  to: { key: "to", codec: dateCodec },
  ...LEAD_HISTORY_URL_SCHEMA,
  ...LEAD_PEOPLE_URL_SCHEMA,
  productIds: { key: "product", codec: uuidListCodec },
  progress: { key: "progress", codec: choiceCodec<string>(LEAD_PROGRESS_FILTER_VALUES) },
  ...sortUrlSchema(ASSIGNED_LEAD_SORT_KEYS),
  page: { key: "page", codec: pageCodec },
};

function yesNo(filter: YesNoFilter): boolean | undefined {
  return filter === "all" ? undefined : filter === "yes";
}

/** The filters the API applies (see `adminLeadListQuery`). */
export function assignedLeadsServerFilters(
  state: Pick<
    AssignedLeadsUrlState,
    "resubmission" | "expired" | "reassigned" | "productIds" | "telecallerCodes" | "officerCodes"
  >,
): AdminLeadListFilters {
  return {
    resubmitted: yesNo(state.resubmission),
    expired: yesNo(state.expired),
    reassigned: yesNo(state.reassigned),
    productIds: state.productIds,
    telecallerCodes: state.telecallerCodes,
    officerCodes: state.officerCodes,
  };
}

/** True while any filter the API applies narrows the list. */
export function assignedLeadsServerFiltersActive(state: AssignedLeadsUrlState): boolean {
  return (
    leadHistoryFiltersActive(state) ||
    state.productIds.length > 0 ||
    state.telecallerCodes.length > 0 ||
    state.officerCodes.length > 0
  );
}
