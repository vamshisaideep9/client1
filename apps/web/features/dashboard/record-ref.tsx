"use client";

import * as React from "react";
import { Check, Copy } from "lucide-react";

import { recordRefLabel } from "@/lib/record-ref";
import { cn } from "@/lib/utils";

/**
 * A read-only reference as the API formats it: a lead (`LD-00000123`), loan
 * application (`LN-`), property deal (`RE-`) or credit-card / insurance
 * enquiry (`CC-` / `IN-`). The API decides who receives each reference; these
 * components only display what a response carries.
 */
export function RecordRefText({
  value,
  className,
}: {
  value: string | null | undefined;
  className?: string;
}) {
  if (!value) return null;
  return (
    <span className={cn("whitespace-nowrap font-mono text-xs tabular-nums text-text-secondary", className)}>
      {value}
    </span>
  );
}

/** Several references (a grouped payout), comma separated. */
export function RecordRefList({
  values,
  className,
}: {
  values: readonly string[] | null | undefined;
  className?: string;
}) {
  if (!values?.length) return null;
  return (
    <span className={cn("font-mono text-xs tabular-nums text-text-secondary [overflow-wrap:anywhere]", className)}>
      {values.join(", ")}
    </span>
  );
}

/**
 * The reference with a copy button, for a record's detail header. `label` is
 * the visible caption (default from the prefix, e.g. "Loan ref") and `name`
 * the spoken noun for the copy button (default "reference").
 */
export function RecordRefBadge({
  value,
  label,
  name = "reference",
}: {
  value: string | null | undefined;
  label?: string;
  name?: string;
}) {
  const [copied, setCopied] = React.useState(false);
  const resetTimer = React.useRef<ReturnType<typeof setTimeout> | null>(null);

  React.useEffect(
    () => () => {
      if (resetTimer.current) clearTimeout(resetTimer.current);
    },
    [],
  );

  if (!value) return null;

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      if (resetTimer.current) clearTimeout(resetTimer.current);
      resetTimer.current = setTimeout(() => setCopied(false), 2000);
    } catch {
      /* Clipboard unavailable: the reference stays visible and selectable. */
    }
  }

  return (
    <span className="inline-flex w-fit max-w-full items-center gap-1 self-start rounded-lg border border-border bg-card py-0.5 pl-2.5 pr-0.5">
      <span className="text-xs text-text-secondary">{label ?? recordRefLabel(value)}</span>
      <span className="select-all font-mono text-sm font-medium tabular-nums text-text-primary">{value}</span>
      <button
        type="button"
        onClick={() => void copy(value)}
        aria-label={copied ? `${capitalize(name)} ${value} copied` : `Copy ${name} ${value}`}
        className="grid h-11 w-11 place-items-center rounded-md text-text-secondary transition-colors hover:text-brand-link focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {copied ? (
          <Check className="h-4 w-4 text-success" aria-hidden="true" />
        ) : (
          <Copy className="h-4 w-4" aria-hidden="true" />
        )}
      </button>
      <span className="sr-only" aria-live="polite">
        {copied ? "Copied" : ""}
      </span>
    </span>
  );
}

function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}
