"use client";

import * as React from "react";
import { ChevronDownIcon } from "lucide-react";

import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

export type MultiSelectOption = { value: string; label: string };

/** Lists longer than this get a search box. */
const SEARCH_THRESHOLD = 8;

/**
 * The trigger text: the field name while nothing is chosen, the one choice's
 * label, or "n selected".
 */
export function multiSelectSummary(
  label: string,
  options: readonly MultiSelectOption[],
  selected: readonly string[],
): string {
  if (selected.length === 0) return label;
  if (selected.length === 1) return options.find((option) => option.value === selected[0])?.label ?? "1 selected";
  return `${selected.length} selected`;
}

/**
 * A filter that takes several values: a Select-styled trigger opening a
 * checkbox list, with a search box for long lists and a clear action. Every
 * option is a labelled checkbox, so Tab moves between them and Space toggles
 * one; Escape closes the list and returns focus to the trigger. The trigger's
 * accessible name is `ariaLabel` (default: the field name), followed by the
 * current choice once something is chosen.
 */
export function MultiSelect({
  label,
  options,
  value,
  onChange,
  ariaLabel,
  summary,
  searchable,
  searchLabel,
  clearLabel = "Clear",
  loading = false,
  loadingText = "Loading…",
  emptyText = "No options.",
  noMatchText = "No matches.",
  className,
  disabled,
}: {
  /** The field name, shown on the trigger while nothing is chosen. */
  label: string;
  options: readonly MultiSelectOption[];
  value: readonly string[];
  onChange: (next: string[]) => void;
  ariaLabel?: string;
  /** Overrides the trigger text for a non-empty choice, e.g. "3 agents selected". */
  summary?: (selected: readonly string[]) => string;
  /** Shows the search box; by default only for lists longer than eight. */
  searchable?: boolean;
  searchLabel?: string;
  clearLabel?: string;
  loading?: boolean;
  loadingText?: string;
  emptyText?: string;
  noMatchText?: string;
  className?: string;
  disabled?: boolean;
}) {
  const [query, setQuery] = React.useState("");
  const name = ariaLabel ?? label;
  const text =
    value.length > 0 && summary ? summary(value) : multiSelectSummary(label, options, value);
  const withSearch = searchable ?? options.length > SEARCH_THRESHOLD;
  const needle = query.trim().toLocaleLowerCase();
  const shown = needle ? options.filter((option) => option.label.toLocaleLowerCase().includes(needle)) : options;

  function toggle(option: string, checked: boolean) {
    onChange(checked ? [...value.filter((item) => item !== option), option] : value.filter((item) => item !== option));
  }

  return (
    <Popover onOpenChange={(open) => (open ? undefined : setQuery(""))}>
      <PopoverTrigger asChild>
        <button
          type="button"
          disabled={disabled}
          aria-label={value.length > 0 ? `${name}: ${text}` : name}
          data-active={value.length > 0 ? "true" : undefined}
          className={cn(
            // Matches the FilterSelect trigger; active reads as a brand border
            // and medium weight, never a fill.
            "flex h-10 w-full min-w-0 items-center justify-between gap-2 rounded-lg border border-input bg-surface px-3 py-2 text-left text-sm shadow-xs outline-none transition-[color,box-shadow] focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50 data-[active=true]:border-brand-cta data-[active=true]:font-medium max-sm:min-h-11 dark:bg-input/30",
            className,
          )}
        >
          <span className="truncate">{text}</span>
          <ChevronDownIcon className="h-4 w-4 shrink-0 opacity-50" aria-hidden="true" />
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-[min(18rem,calc(100vw-2rem))] p-2">
        {withSearch ? (
          <Input
            aria-label={searchLabel ?? `Search ${label.toLocaleLowerCase()}`}
            placeholder={searchLabel ?? `Search ${label.toLocaleLowerCase()}`}
            value={query}
            maxLength={100}
            onChange={(event) => setQuery(event.target.value)}
            className="mb-2"
          />
        ) : null}
        {value.length > 0 ? (
          <button
            type="button"
            onClick={() => onChange([])}
            className="mb-1 min-h-11 w-full rounded-md px-2 py-1.5 text-left text-xs font-medium text-brand-link hover:bg-muted sm:min-h-8"
          >
            {clearLabel}
          </button>
        ) : null}
        <div role="group" aria-label={label} className="max-h-56 overflow-y-auto">
          {loading ? (
            <p className="p-2 text-xs text-text-secondary">{loadingText}</p>
          ) : options.length === 0 ? (
            <p className="p-2 text-xs text-text-secondary">{emptyText}</p>
          ) : shown.length === 0 ? (
            <p className="p-2 text-xs text-text-secondary">{noMatchText}</p>
          ) : (
            shown.map((option) => (
              <label
                key={option.value}
                className="flex min-h-11 cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-muted sm:min-h-9"
              >
                <Checkbox
                  checked={value.includes(option.value)}
                  onCheckedChange={(checked) => toggle(option.value, checked === true)}
                />
                <span className="truncate">{option.label}</span>
              </label>
            ))
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}
