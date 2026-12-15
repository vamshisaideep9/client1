import { LEAD_SIGNAL_URL_SCHEMA } from "@/features/dashboard/lead-list-url";
import { choiceCodec, pageCodec, type UrlSchema } from "@/features/dashboard/url-filters";
import {
  DEFAULT_LEAD_SIGNAL_FILTERS,
  matchesLeadSignals,
  type LeadSignalFilters,
  type LeadSignalValues,
} from "@/features/telecaller/lead-signal-filters";
import type { EmployeeTask } from "@/lib/employee-api";

export const EMPLOYEE_TASK_STATUSES = ["assigned", "in_progress", "completed", "cancelled", "blocked"] as const;
export const EMPLOYEE_TASK_TYPES = ["document_collection", "property_visit", "background_check"] as const;

/**
 * The Officer's task list as kept in the URL (round 4): status and type (sent
 * to the API), the lead filters behind "More filters" and the page, so
 * opening a task and coming Back restores the same view.
 */
export type EmployeeTaskUrlState = LeadSignalFilters & { status: string; taskType: string; page: number };

export const DEFAULT_EMPLOYEE_TASK_URL_STATE: EmployeeTaskUrlState = {
  ...DEFAULT_LEAD_SIGNAL_FILTERS,
  status: "all",
  taskType: "all",
  page: 0,
};

export const EMPLOYEE_TASK_URL_SCHEMA: UrlSchema<EmployeeTaskUrlState> = {
  ...LEAD_SIGNAL_URL_SCHEMA,
  status: { key: "status", codec: choiceCodec<string>(["all", ...EMPLOYEE_TASK_STATUSES]) },
  taskType: { key: "type", codec: choiceCodec<string>(["all", ...EMPLOYEE_TASK_TYPES]) },
  page: { key: "page", codec: pageCodec },
};

/** The task's lead facts the shared lead-signal filters read (no transactions for Employees). */
export function employeeSignalValues(task: EmployeeTask): LeadSignalValues {
  return {
    loanStatuses: task.lead_loan_statuses,
    lastDisposition: task.lead_last_disposition,
    lastInterestLevel: task.lead_last_interest_level,
    referrer: task.lead_referrer,
    facets: task.lead_facets,
    productId: task.product_id,
    productLabel: task.product_label,
  };
}

/**
 * Applies the lead filters to the Employee task list. Pass filters already
 * narrowed to the list's scope (`scopedLeadSignalFilters`).
 */
export function filterTasksByLeadSignals(tasks: EmployeeTask[], filters: LeadSignalFilters): EmployeeTask[] {
  return tasks.filter((task) => matchesLeadSignals(employeeSignalValues(task), filters));
}
