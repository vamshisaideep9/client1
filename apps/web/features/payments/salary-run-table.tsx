"use client";
import * as React from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatPaise } from "@/lib/format";
import { cn } from "@/lib/utils";
import { selectClass, type Candidate } from "./finance-client";
import {
  ANY,
  NO_SALARY_FILTERS,
  salaryFiltersActive,
  salaryIdentity,
  type Amounts,
  type Option,
  type SalaryFilters,
} from "./salary-run-rows";

/**
 * Round 6: the name, department, product and role filters of a salary run.
 * They narrow rows already loaded in full, so they apply as you type.
 */
export function SalaryRunFilters({
  value,
  onChange,
  options,
}: {
  value: SalaryFilters;
  onChange: (next: SalaryFilters) => void;
  options: { departments: Option[]; products: Option[]; roles: Option[] };
}) {
  const set = (patch: Partial<SalaryFilters>) => onChange({ ...value, ...patch });
  const choices: [keyof SalaryFilters, string, string, Option[]][] = [
    ["department", "Department", "Any department", options.departments],
    ["product", "Product", "Any product", options.products],
    ["role", "Role", "Any role", options.roles],
  ];
  return (
    <div role="group" aria-label="Find employees" className="mb-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-[minmax(14rem,1.4fr)_repeat(3,minmax(9rem,1fr))_auto] xl:items-end">
      <label className="grid gap-1 text-sm">
        Search name or employee ID
        <Input
          type="search"
          value={value.search}
          autoComplete="off"
          onChange={(e) => set({ search: e.target.value })}
        />
      </label>
      {choices.map(([key, label, any, list]) => (
        <label key={key} className="grid gap-1 text-sm">
          {label}
          <select
            className={selectClass}
            value={value[key]}
            onChange={(e) => set({ [key]: e.target.value })}
          >
            <option value={ANY}>{any}</option>
            {list.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
      ))}
      {salaryFiltersActive(value) && (
        <Button variant="outline" onClick={() => onChange(NO_SALARY_FILTERS)}>
          Clear filters
        </Button>
      )}
    </div>
  );
}

const COLUMNS = ["Name", "Employee ID", "Department", "Product", "Role", "Gross", "Net Salary", "Status"];
const MONEY = new Set(["Gross", "Net Salary"]);

function Cell({
  label,
  money,
  children,
}: {
  label: string;
  money?: boolean;
  children: React.ReactNode;
}) {
  return (
    <td
      className={cn(
        "grid min-w-0 grid-cols-[minmax(6.5rem,0.45fr)_minmax(0,1fr)] items-baseline gap-3 xl:table-cell xl:px-4 xl:py-3 xl:align-top",
        money && "xl:text-right xl:tabular-nums xl:whitespace-nowrap",
      )}
    >
      {/* On phones the row is a card, so each value carries its column name. */}
      <span className="text-xs font-medium uppercase tracking-wide text-text-secondary xl:hidden">
        {label}
      </span>
      <span className="min-w-0 [overflow-wrap:anywhere]">{children}</span>
    </td>
  );
}

function NotApplicable() {
  return <span className="text-text-secondary">Not applicable</span>;
}

/**
 * Every employee on a salary run with their staff ID, department, product,
 * role, gross and net salary and status: a table on wide screens, one card
 * per employee on phones. Each employee is a row group: the summary row and a
 * full-width row for blocks, the destination and the salary calculation.
 */
export function SalaryRunTable({
  rows,
  caption,
  amounts,
  statusFor,
  nameCell,
  details,
}: {
  rows: readonly Candidate[];
  caption: string;
  amounts: (item: Candidate) => Amounts;
  statusFor: (item: Candidate) => string;
  /** The name, with the include checkbox while a draft is being chosen. */
  nameCell: (item: Candidate) => React.ReactNode;
  details: (item: Candidate) => React.ReactNode;
}) {
  return (
    <table className="block w-full text-left text-sm xl:table">
      <caption className="sr-only">{caption}</caption>
      <thead className="hidden border-b border-border bg-brand-cta-tint/40 xl:table-header-group">
        <tr>
          {COLUMNS.map((column) => (
            <th
              key={column}
              scope="col"
              className={cn(
                "px-4 py-3 text-xs font-medium uppercase tracking-wide text-text-secondary",
                MONEY.has(column) && "text-right",
              )}
            >
              {column}
            </th>
          ))}
        </tr>
      </thead>
      {rows.map((item) => {
        const who = salaryIdentity(item);
        const money = amounts(item);
        const status = statusFor(item);
        return (
          <tbody
            key={item.key}
            className="mb-3 block rounded-xl border border-border bg-card last:mb-0 xl:table-row-group xl:rounded-none xl:border-x-0 xl:border-t-0 xl:bg-transparent xl:last:border-b-0"
          >
            <tr className="grid gap-2 px-4 pt-4 xl:table-row xl:p-0">
              <th
                scope="row"
                className="min-w-0 font-semibold text-text-primary [overflow-wrap:anywhere] xl:px-4 xl:py-3 xl:align-top"
              >
                {nameCell(item)}
              </th>
              <Cell label="Employee ID">{who.staffCode || <NotApplicable />}</Cell>
              <Cell label="Department">{who.department}</Cell>
              <Cell label="Product">{who.product ?? <NotApplicable />}</Cell>
              <Cell label="Role">
                {who.role || <NotApplicable />}
                {who.designation && (
                  <span className="block text-xs text-text-secondary">{who.designation}</span>
                )}
              </Cell>
              <Cell label="Gross" money>
                {formatPaise(money.gross)}
              </Cell>
              <Cell label="Net Salary" money>
                <strong>{formatPaise(money.net)}</strong>
              </Cell>
              <Cell label="Status">
                <Badge variant={status === "Blocked" || status === "Failed" ? "destructive" : "secondary"}>
                  {status}
                </Badge>
              </Cell>
            </tr>
            <tr className="block xl:table-row">
              <td colSpan={COLUMNS.length} className="block px-4 pb-4 pt-2 xl:table-cell xl:pt-0">
                {details(item)}
              </td>
            </tr>
          </tbody>
        );
      })}
    </table>
  );
}
