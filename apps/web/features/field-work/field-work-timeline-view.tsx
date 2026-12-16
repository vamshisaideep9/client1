"use client";

import * as React from "react";
import { Check, Circle, CircleDot, X } from "lucide-react";

import { cn } from "@/lib/utils";

import {
  fieldWorkSteps,
  type FieldWorkTimeline,
  type TimelineStepState,
} from "./field-work-timeline";

function formatWhen(iso: string | null): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
}

const STATE_ICON: Record<TimelineStepState, React.ComponentType<{ className?: string }>> = {
  done: Check,
  current: CircleDot,
  upcoming: Circle,
  stopped: X,
};

const STATE_CLASS: Record<TimelineStepState, string> = {
  done: "bg-success/10 text-success",
  current: "bg-warning/10 text-warning",
  upcoming: "bg-muted text-text-secondary",
  stopped: "bg-destructive/10 text-destructive",
};

const STATE_WORD: Record<TimelineStepState, string> = {
  done: "Done",
  current: "Now",
  upcoming: "Next",
  stopped: "Stopped",
};

/**
 * Requested -> approved or rejected -> assigned (by whom, or automatically)
 * -> completed, with times. Everyone in the chain sees the same steps; the
 * server decides who may read the request at all.
 */
export function FieldWorkTimelineView({
  timeline,
  label = "Field-work progress",
  showReason = true,
  className,
}: {
  timeline: FieldWorkTimeline;
  label?: string;
  /** Off where the card already shows the rejection reason. */
  showReason?: boolean;
  className?: string;
}) {
  // Recomputed per render: the auto-assign countdown reads the clock.
  const steps = fieldWorkSteps(timeline, new Date());
  return (
    <div className={cn("space-y-2", className)}>
      <ol aria-label={label} className="space-y-2">
        {steps.map((step) => {
          const Icon = STATE_ICON[step.state];
          const when = formatWhen(step.at);
          return (
            <li key={step.key} className="flex gap-3" aria-current={step.state === "current" ? "step" : undefined}>
              <span
                aria-hidden="true"
                className={cn("mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full", STATE_CLASS[step.state])}
              >
                <Icon className="size-3.5" />
              </span>
              <div className="min-w-0 text-sm">
                <p className="font-medium text-text-primary">
                  <span className="sr-only">{STATE_WORD[step.state]}: </span>
                  {step.title}
                </p>
                {step.detail || when ? (
                  <p className="text-xs text-text-secondary">
                    {[step.detail, when ? <time key="t" dateTime={step.at ?? undefined}>{when}</time> : null]
                      .filter(Boolean)
                      .reduce<React.ReactNode[]>((parts, part, index) => (index ? [...parts, " · ", part] : [part]), [])}
                  </p>
                ) : null}
              </div>
            </li>
          );
        })}
      </ol>
      {showReason && timeline.approval === "rejected" && timeline.rejection_reason ? (
        <p className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-text-primary">
          <span className="font-medium">Reason: </span>
          {timeline.rejection_reason}
        </p>
      ) : null}
    </div>
  );
}
