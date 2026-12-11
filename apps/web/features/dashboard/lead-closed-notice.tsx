import { LockKeyhole } from "lucide-react";

import { LEAD_CLOSED_MESSAGE } from "@/features/telecaller/telecaller-lead-status";
import { cn } from "@/lib/utils";

/**
 * Round 5 (item 11): a closed lead is final for everyone. Screens that would
 * otherwise offer a change show this instead of their controls.
 */
export function LeadClosedNotice({ id, className }: { id?: string; className?: string }) {
  return (
    <p
      id={id}
      data-testid="lead-closed-notice"
      className={cn(
        "flex items-start gap-2 rounded-lg border border-border bg-muted/40 px-3 py-2.5 text-sm text-text-primary",
        className,
      )}
    >
      <LockKeyhole className="mt-0.5 h-4 w-4 shrink-0 text-text-secondary" aria-hidden="true" />
      <span>{LEAD_CLOSED_MESSAGE}</span>
    </p>
  );
}
