// Who is on a salary run (round 6): each employee's identity labels, the
// review filters, a row's status and the totals of the rows shown. Framework-
// free so the rules are unit-tested. A run's items (and a draft's eligible
// list) arrive whole from the API, so these filters run in the browser.

import { formatPaise } from "@/lib/format";
import { roleLabel } from "@/lib/role-label";
import { departmentLabel, productLabel } from "@/lib/team-labels";

import type { Candidate } from "./finance-client";

/** The not-filtering value of each select. */
export const ANY = "all";
/** Platform staff (Sub Admins) work across both departments: no line. */
export const PLATFORM_DEPARTMENT = "platform";
/** Loans or dual-line staff without a product specialty. */
export const NO_PRODUCT = "none";

export type SalaryFilters = {
  search: string;
  department: string;
  product: string;
  role: string;
};

export const NO_SALARY_FILTERS: SalaryFilters = {
  search: "",
  department: ANY,
  product: ANY,
  role: ANY,
};

export type Option = { value: string; label: string };

export type SalaryIdentity = {
  staffCode: string;
  department: string;
  /** Null when a product does not apply (Real Estate and platform staff). */
  product: string | null;
  role: string;
  designation: string;
};

/** The identity labels of a salary item, as the Teams page words them. */
export function salaryIdentity(item: Candidate): SalaryIdentity {
  const line = item.department ?? null;
  return {
    staffCode: item.staff_code ?? "",
    department: departmentLabel(line),
    product: productLabel({
      business_line: line,
      loan_specialty_id: item.product ? item.product : null,
      loan_specialty_label: item.product ?? null,
    }),
    role: item.role ? roleLabel(item.role) : "",
    designation: item.designation ?? "",
  };
}

/**
 * The department filter values a row matches. As in the Teams page's All staff
 * filter, a dual-line person is in both Loans and Real Estate.
 */
function departmentValues(item: Candidate): string[] {
  if (!item.department) return [PLATFORM_DEPARTMENT];
  return item.department === "both" ? ["loans", "real_estate"] : [item.department];
}

/** The product filter value: the label, "none" when it is missing, null when it cannot apply. */
function productValue(item: Candidate): string | null {
  if (item.product) return item.product;
  return item.department === "loans" || item.department === "both" ? NO_PRODUCT : null;
}

const DEPARTMENT_ORDER = ["loans", "real_estate", PLATFORM_DEPARTMENT];
const DEPARTMENT_OPTION: Record<string, string> = {
  loans: "Loans",
  real_estate: "Real Estate",
  [PLATFORM_DEPARTMENT]: "All departments (platform staff)",
};

function byLabel(a: Option, b: Option): number {
  return a.label.localeCompare(b.label, "en-IN", { sensitivity: "base" });
}

/** Filter choices from the rows on the run, so no choice ever matches nobody. */
export function salaryFilterOptions(items: readonly Candidate[]): {
  departments: Option[];
  products: Option[];
  roles: Option[];
} {
  const departments = new Set(items.flatMap(departmentValues));
  const products = new Set<string>();
  const roles = new Set<string>();
  for (const item of items) {
    const product = productValue(item);
    if (product) products.add(product);
    if (item.role) roles.add(item.role);
  }
  const named = [...products].filter((value) => value !== NO_PRODUCT);
  return {
    departments: DEPARTMENT_ORDER.filter((value) => departments.has(value)).map((value) => ({
      value,
      label: DEPARTMENT_OPTION[value],
    })),
    products: [
      ...named.map((value) => ({ value, label: value })).sort(byLabel),
      ...(products.has(NO_PRODUCT) ? [{ value: NO_PRODUCT, label: "No product" }] : []),
    ],
    roles: [...roles].map((value) => ({ value, label: roleLabel(value) })).sort(byLabel),
  };
}

export function salaryFiltersActive(filters: SalaryFilters): boolean {
  return (
    filters.search.trim() !== "" ||
    filters.department !== ANY ||
    filters.product !== ANY ||
    filters.role !== ANY
  );
}

/** Rows matching every filter; the search matches a name or an employee ID. */
export function filterSalaryRows<T extends Candidate>(
  items: readonly T[],
  filters: SalaryFilters,
): T[] {
  const needle = filters.search.trim().toLocaleLowerCase("en-IN");
  return items.filter(
    (item) =>
      (filters.department === ANY || departmentValues(item).includes(filters.department)) &&
      (filters.product === ANY || productValue(item) === filters.product) &&
      (filters.role === ANY || item.role === filters.role) &&
      (!needle ||
        item.name.toLocaleLowerCase("en-IN").includes(needle) ||
        (item.staff_code ?? "").toLocaleLowerCase("en-IN").includes(needle)),
  );
}

/** Alphabetical by name, then employee ID, whatever order the API returned. */
export function sortSalaryRows<T extends Candidate>(items: readonly T[]): T[] {
  return [...items].sort(
    (a, b) =>
      a.name.localeCompare(b.name, "en-IN", { sensitivity: "base" }) ||
      (a.staff_code ?? "").localeCompare(b.staff_code ?? "") ||
      a.key.localeCompare(b.key),
  );
}

export type RunView = {
  state: string;
  /** The preparer is choosing rows: status reads selected or not. */
  editable: boolean;
};

function sentenceCase(text: string): string {
  const words = text.replaceAll("_", " ");
  return words.charAt(0).toLocaleUpperCase("en-IN") + words.slice(1);
}

/** A row's status: its transfer once released, else where it stands in the run. */
export function salaryRowStatus(item: Candidate, view: RunView, selected = false): string {
  if (item.transfer_status) return sentenceCase(item.transfer_status);
  if (item.issue) return "Blocked";
  if (view.editable) return selected ? "Selected" : "Not selected";
  if (view.state === "approved") return item.amount_paise === 0 ? "Zero net" : "Awaiting release";
  if (view.state === "submitted") return "Awaiting approval";
  return "Saved in draft";
}

export type Amounts = { gross: number; net: number };

/**
 * The summary line above the table. It totals only the rows shown (in a draft
 * being chosen, only the selected rows shown), and says so; the run's own
 * total stays in the run panel above, labelled as the whole run.
 */
export function salaryViewSummary(input: {
  shown: number;
  total: number;
  editable: boolean;
  /** The rows the totals cover: the selected rows shown while choosing. */
  counted: readonly Amounts[];
}): string {
  const gross = input.counted.reduce((sum, row) => sum + row.gross, 0);
  const net = input.counted.reduce((sum, row) => sum + row.net, 0);
  const noun = (n: number) => `${n} ${n === 1 ? "employee" : "employees"}`;
  const filtered = input.shown !== input.total;
  const head = filtered ? `Showing ${input.shown} of ${noun(input.total)}` : noun(input.total);
  const money = `Gross ${formatPaise(gross)} · Net Salary ${formatPaise(net)}`;
  if (input.editable)
    return `${head} · ${input.counted.length} selected · ${money} for the selected employees${filtered ? " shown" : ""}`;
  return `${head} · ${money}${filtered ? " for the employees shown" : ""}`;
}
