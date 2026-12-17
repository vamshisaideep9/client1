"use client";

import * as React from "react";

import { Input } from "@/components/ui/input";
import { MultiSelect } from "@/components/ui/multi-select";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { DateRangePicker } from "@/features/analytics/date-range-picker";
import {
  DEFAULT_LINE_OPTIONS,
  EMPTY_FILTERS,
  FilterBar,
  type FilterBarValue,
} from "@/features/dashboard/filter-bar";
import {
  compactChips,
  filterAriaLabel,
  optionsFromLabels,
  selectFilterChip,
  textFilterChip,
} from "@/features/dashboard/filter-options";
import { AmountRangeFields } from "@/features/dashboard/amount-range-fields";
import type { MoreFilterGroup } from "@/features/dashboard/more-filters";
import {
  DEAL_STATUS_LABEL,
  PROPERTY_CATEGORY_LABEL,
  PROPERTY_SUBTYPE_LABEL,
  amountRangeLabel,
} from "@/features/dashboard/product-filter-options";
import {
  INTEREST_LABEL,
  LOAN_STATUS_LABEL,
  REFERRER_SOURCE_LABEL,
} from "@/features/telecaller/lead-signal-filters";
import { DISPOSITION_LABEL, STATUS_LABEL } from "@/features/telecaller/telecaller-lead-status";
import { businessLineFilter } from "@/lib/business-line-filter";
import { listAdminBanks, listAdminLoanTypes } from "@/lib/loan-config-api";
import {
  activeDetailCount,
  detailForLine,
  type MultiDetailKey,
  type ReportDetailFilters,
} from "@/lib/reports";
import { useDebouncedValue } from "@/lib/use-debounced-value";
import {
  getReportTelecallers,
  type ReportBucket,
  type ReportBusinessLine,
  type ReportKind,
} from "@/lib/reports-api";
import { useCachedOptions } from "./report-cache";
import { defaultReportFilters } from "./report-url-state";
import { useAgentOptions } from "./use-agent-options";

const BUCKET_OPTIONS: { value: ReportBucket; label: string }[] = [
  { value: "week", label: "Weekly" },
  { value: "month", label: "Monthly" },
];

export type ReportFilterValue = {
  dateFrom: string;
  dateTo: string;
  bucket: ReportBucket;
  businessLine: ReportBusinessLine | undefined;
  agentProfileUuids: string[];
  detail: ReportDetailFilters;
};

type Option = { value: string; label: string };

type DetailSpec = {
  key: MultiDetailKey;
  label: string;
  options: Option[] | Record<string, string>;
  /** "More filters" section, or null for the report's status filter in the first row. */
  group: string | null;
};

const NO_OPTIONS: Option[] = [];

/** An option list read once per key while the Analytics page is open; a null key reads nothing. */
function useOptions(key: string | null, load: () => Promise<Option[] | null>): Option[] {
  return useCachedOptions(key, load).value ?? NO_OPTIONS;
}

function toOptions(options: Option[] | Record<string, string>): Option[] {
  return Array.isArray(options) ? options : optionsFromLabels(options);
}

/** One report filter: pick any number of values ("Personal loan" and "Home loan"). */
function DetailMultiSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: readonly string[] | undefined;
  options: Option[] | Record<string, string>;
  onChange: (value: string[] | undefined) => void;
}) {
  return (
    <MultiSelect
      label={label}
      ariaLabel={filterAriaLabel(label)}
      value={value ?? []}
      options={toOptions(options)}
      onChange={(next) => onChange(next.length > 0 ? next : undefined)}
    />
  );
}

/** The report's amount range: typed locally, applied after a pause. */
function ReportAmountRange({
  legend,
  min,
  max,
  onChange,
}: {
  legend: string;
  min: string | undefined;
  max: string | undefined;
  onChange: (next: { amountMin: string | undefined; amountMax: string | undefined }) => void;
}) {
  const [draft, setDraft] = React.useState({ min: min ?? "", max: max ?? "" });
  React.useEffect(() => setDraft({ min: min ?? "", max: max ?? "" }), [min, max]);
  const settled = useDebouncedValue(draft);
  React.useEffect(() => {
    const amountMin = settled.min || undefined;
    const amountMax = settled.max || undefined;
    if (amountMin !== (min || undefined) || amountMax !== (max || undefined)) onChange({ amountMin, amountMax });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settled]);
  return (
    <AmountRangeFields
      legend={`${legend} (₹)`}
      name={legend.toLocaleLowerCase()}
      min={draft.min}
      max={draft.max}
      invertedNote="The minimum is above the maximum, so the amount is not applied."
      onChange={setDraft}
    />
  );
}

/** Types into a local box and applies after a pause, so each keystroke isn't a fetch. */
function CityInput({ value, onChange }: { value: string | undefined; onChange: (value: string | undefined) => void }) {
  const [draft, setDraft] = React.useState(value ?? "");
  React.useEffect(() => setDraft(value ?? ""), [value]);
  React.useEffect(() => {
    const handle = window.setTimeout(() => {
      const next = draft.trim() || undefined;
      if (next !== (value ?? undefined)) onChange(next);
    }, 400);
    return () => window.clearTimeout(handle);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft]);
  return (
    <Input
      aria-label="Property city"
      placeholder="Property city"
      value={draft}
      maxLength={120}
      onChange={(event) => setDraft(event.target.value)}
    />
  );
}

// Date range (calendar picker), business line, grouping and agents for every
// report, plus the report's own filters: lead source, telecaller, latest call
// outcome and interest for leads/loans/deals; lead status for leads; loan
// status, type and bank for loans; real estate (deal) status and property
// city/category for deals. Every categorical filter takes several values
// (alternatives within a filter, all filters together). Every value is
// applied server-side and carried into CSV/Excel exports.
export function ReportFilterBar({
  kind,
  value,
  onChange,
  permittedLines,
  canViewReports = true,
}: {
  canViewReports?: boolean;
  permittedLines?: readonly ReportBusinessLine[];
  kind: ReportKind;
  value: ReportFilterValue;
  onChange: (next: ReportFilterValue) => void;
}) {
  const { options: agentOptions, loading: agentsLoading } = useAgentOptions(value.businessLine, canViewReports);
  const journey = kind !== "agents";
  const telecallers = useOptions(journey && canViewReports ? `telecallers:${value.businessLine ?? "all"}` : null, async () => {
    const res = await getReportTelecallers(value.businessLine);
    return res.ok
      ? res.data.map((t) => ({ value: t.staff_profile_uuid, label: `${t.name} (${t.staff_code})` }))
      : null;
  });
  // Loan filters: the loans report, and the leads report unless it shows Real
  // Estate only. Property filters: the deals report, and the leads report
  // unless it shows Loans only (CS-023).
  const loanFilters = kind === "loans" || (kind === "leads" && value.businessLine !== "real_estate");
  const propertyFilters = kind === "deals" || (kind === "leads" && value.businessLine !== "loans");
  const loanTypes = useOptions(loanFilters ? "loan-types" : null, async () => {
    const res = await listAdminLoanTypes();
    // Loan applications exist only for lending products.
    return res.ok
      ? res.data.filter((t) => t.category === "loan").map((t) => ({ value: t.id, label: t.label }))
      : null;
  });
  const banks = useOptions(loanFilters ? "banks" : null, async () => {
    const res = await listAdminBanks();
    return res.ok ? res.data.map((b) => ({ value: b.id, label: b.name })) : null;
  });

  const baseline = defaultReportFilters();
  const filters: FilterBarValue = { ...EMPTY_FILTERS, line: value.businessLine ?? "all" };
  const detailCount = activeDetailCount(value.detail);
  const filtersCustomized =
    value.dateFrom !== baseline.dateFrom ||
    value.dateTo !== baseline.dateTo ||
    value.bucket !== baseline.bucket ||
    value.businessLine !== baseline.businessLine ||
    value.agentProfileUuids.length > 0 ||
    detailCount > 0;

  function updateSharedFilters(next: FilterBarValue) {
    // "All" (and any legacy "both") is every department: no business_line sent.
    const businessLine = businessLineFilter(next.line);
    // A telecaller picked on one line is meaningless after switching lines,
    // and so is a loan filter on Real Estate or a property filter on Loans.
    const detail =
      businessLine !== value.businessLine
        ? detailForLine({ ...value.detail, telecallerProfileUuid: undefined }, kind === "leads" ? businessLine : undefined)
        : value.detail;
    onChange({ ...value, businessLine, detail });
  }

  function setDetail<K extends keyof ReportDetailFilters>(key: K, next: ReportDetailFilters[K]) {
    onChange({ ...value, detail: { ...value.detail, [key]: next } });
  }

  function setDetailValue(key: MultiDetailKey, next: string[] | undefined) {
    onChange({ ...value, detail: { ...value.detail, [key]: next } as ReportDetailFilters });
  }

  // The report's status filter stays in the first row; the rest sit behind
  // "More filters", grouped by what they describe.
  const specs: DetailSpec[] = [
    ...(kind === "leads" ? [{ key: "leadStatus" as const, label: "Lead status", options: STATUS_LABEL, group: null }] : []),
    ...(kind === "loans"
      ? [{ key: "loanStatus" as const, label: "Loan status", options: LOAN_STATUS_LABEL, group: null }]
      : []),
    ...(kind === "deals"
      ? [{ key: "dealStatus" as const, label: "Real estate status", options: DEAL_STATUS_LABEL, group: null }]
      : []),
    ...(journey
      ? [
          { key: "leadSource" as const, label: "Lead source", options: REFERRER_SOURCE_LABEL, group: "Lead" },
          { key: "telecallerProfileUuid" as const, label: "Telecaller", options: telecallers, group: "Lead" },
          { key: "callStatus" as const, label: "Call status", options: DISPOSITION_LABEL, group: "Lead" },
          { key: "interest" as const, label: "Lead interest", options: INTEREST_LABEL, group: "Lead" },
        ]
      : []),
    ...(loanFilters
      ? [
          { key: "loanTypeId" as const, label: "Product", options: loanTypes, group: "Product" },
          { key: "bankId" as const, label: "Bank", options: banks, group: "Product" },
        ]
      : []),
    ...(kind === "leads" && loanFilters
      ? [{ key: "loanStatus" as const, label: "Loan status", options: LOAN_STATUS_LABEL, group: "Product" }]
      : []),
    ...(propertyFilters
      ? [
          { key: "propertyCategory" as const, label: "Property category", options: PROPERTY_CATEGORY_LABEL, group: "Property" },
          { key: "propertySubtype" as const, label: "Property type", options: PROPERTY_SUBTYPE_LABEL, group: "Property" },
        ]
      : []),
    ...(kind === "leads" && propertyFilters
      ? [{ key: "dealStatus" as const, label: "Real estate status", options: DEAL_STATUS_LABEL, group: "Property" }]
      : []),
  ];
  // Amount: requested loan amount (loans), quoted price (deals), either (leads).
  const amountLegend =
    kind === "loans"
      ? "Loan amount"
      : kind === "deals"
        ? "Quoted price"
        : loanFilters && propertyFilters
          ? "Loan amount or quoted price"
          : loanFilters
            ? "Loan amount"
            : "Quoted price";
  const control = (spec: DetailSpec) => (
    <DetailMultiSelect
      key={spec.key}
      label={spec.label}
      value={value.detail[spec.key]}
      options={spec.options}
      onChange={(next) => setDetailValue(spec.key, next)}
    />
  );
  const hidden = specs.filter((spec) => spec.group);
  const more: MoreFilterGroup[] = [];
  for (const spec of hidden) {
    const group = more.find((entry) => entry.title === spec.group);
    if (group) group.content = [group.content, control(spec)];
    else more.push({ title: spec.group as string, content: control(spec) });
  }
  if (kind === "deals") {
    const city = <CityInput key="city" value={value.detail.propertyCity} onChange={(next) => setDetail("propertyCity", next)} />;
    const property = more.find((entry) => entry.title === "Property");
    if (property) property.content = [property.content, city];
    else more.push({ title: "Property", content: city });
  }
  if (journey) {
    more.push({
      title: "Money",
      content: (
        <ReportAmountRange
          key="amount"
          legend={amountLegend}
          min={value.detail.amountMin}
          max={value.detail.amountMax}
          onChange={(next) => onChange({ ...value, detail: { ...value.detail, ...next } })}
        />
      ),
    });
  }
  const amountText = journey ? amountRangeLabel(value.detail.amountMin ?? "", value.detail.amountMax ?? "") : null;
  const chips = compactChips([
    ...hidden.map((spec) =>
      selectFilterChip(spec.key, spec.label, value.detail[spec.key], toOptions(spec.options), () =>
        setDetailValue(spec.key, undefined),
      ),
    ),
    kind === "deals"
      ? textFilterChip("propertyCity", "Property city", value.detail.propertyCity, () =>
          setDetail("propertyCity", undefined),
        )
      : null,
    amountText
      ? {
          id: "amount",
          label: `${amountLegend}: ${amountText}`,
          onRemove: () => onChange({ ...value, detail: { ...value.detail, amountMin: undefined, amountMax: undefined } }),
        }
      : null,
  ]);

  return (
    <FilterBar
      lineOptions={permittedLines && DEFAULT_LINE_OPTIONS.filter(option => permittedLines.some(line => line === option.value))}
      value={filters}
      onChange={updateSharedFilters}
      onClear={() => onChange(baseline)}
      searchLabel="Search report"
      showSearch={false}
      showStatus={false}
      showDates={false}
      showClear={filtersCustomized}
      more={more}
      moreActiveCount={chips.length}
      onClearMore={() =>
        onChange({
          ...value,
          detail: Object.fromEntries(
            Object.entries(value.detail).filter(
              ([key]) =>
                !hidden.some((spec) => spec.key === key) &&
                key !== "propertyCity" &&
                key !== "amountMin" &&
                key !== "amountMax",
            ),
          ) as ReportDetailFilters,
        })
      }
      chips={chips}
      extra={
        <>
          <DateRangePicker
            value={{ dateFrom: value.dateFrom, dateTo: value.dateTo }}
            onChange={(range) => onChange({ ...value, ...range })}
            className="sm:w-full"
          />
          {journey ? (
            <Select
              value={value.bucket}
              onValueChange={(bucket) => onChange({ ...value, bucket: bucket as ReportBucket })}
            >
              <SelectTrigger className="w-full" aria-label="Report grouping">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {BUCKET_OPTIONS.map((option) => (
                  <SelectItem key={option.value} value={option.value}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : null}

          {canViewReports && <MultiSelect
            label="Agents"
            ariaLabel="Filter by agents"
            value={value.agentProfileUuids}
            options={agentOptions.map((option) => ({ value: option.id, label: option.label }))}
            onChange={(agentProfileUuids) => onChange({ ...value, agentProfileUuids })}
            summary={(selected) => `${selected.length} ${selected.length === 1 ? "agent" : "agents"} selected`}
            searchable
            searchLabel="Search agents"
            clearLabel="Clear selected agents"
            loading={agentsLoading}
            loadingText="Loading agents…"
            emptyText="No agents found."
            noMatchText="No agents found."
          />}

          {specs.filter((spec) => !spec.group).map(control)}
        </>
      }
    />
  );
}
