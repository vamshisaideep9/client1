import { AlertTriangle } from "lucide-react";

import { cn } from "@/lib/utils";

import {
  LEAD_PROGRESS_HINT,
  NEEDS_REVIEW_HINT,
  NEEDS_REVIEW_LABEL,
  isLeadProgress,
  leadProgressLabel,
  leadProgressTone,
} from "./lead-progress";
import { StatusBadge } from "./status-badge";

/**
 * The lead's derived progress (round 6 S10b); nothing when the API sent none.
 * `hint` adds the staff explanation as a tooltip; Client views leave it off.
 */
export function LeadProgressBadge({
  value,
  className,
  hint = true,
}: {
  value: string | null | undefined;
  className?: string;
  hint?: boolean;
}) {
  const label = leadProgressLabel(value);
  if (!label || !isLeadProgress(value)) return null;
  return (
    <StatusBadge tone={leadProgressTone(value)} className={className}>
      <span title={hint ? LEAD_PROGRESS_HINT[value] : undefined} data-testid="lead-progress">
        {label}
      </span>
    </StatusBadge>
  );
}

/** A negative call after disbursal, closure or conversion: Team Managers, Admins and the introducing Agent. */
export function NeedsReviewMarker({ show, className }: { show: boolean | null | undefined; className?: string }) {
  if (!show) return null;
  return (
    <span
      className={cn(
        "inline-flex w-fit items-center gap-1 rounded-full bg-destructive/10 px-2.5 py-0.5 text-xs font-medium whitespace-nowrap text-destructive",
        className,
      )}
      title={NEEDS_REVIEW_HINT}
      data-testid="lead-needs-review"
    >
      <AlertTriangle className="h-3 w-3" aria-hidden="true" />
      {NEEDS_REVIEW_LABEL}
      <span className="sr-only">: {NEEDS_REVIEW_HINT}</span>
    </span>
  );
}
