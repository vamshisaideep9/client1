"use client";

import * as React from "react";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { STATUS_STYLES } from "@/features/dashboard/loan-format";
import type { LoanApplication } from "@/lib/loans";

export const MEDIA_TARGET_FIELD_ID = "loan-media-application";

/** "Home Loan · LN-00000042": the product and, when present, its reference. */
export function mediaTargetName(application: LoanApplication): string {
  return application.applicationRef
    ? `${application.loanTypeLabel} · ${application.applicationRef}`
    : application.loanTypeLabel;
}

/** Introduces where new media goes: named when only one application is open. */
export function MediaTargetIntro({ targets, target }: { targets: readonly LoanApplication[]; target: LoanApplication }) {
  return (
    <p className="mt-1 text-sm text-text-secondary">
      {targets.length > 1
        ? `You have ${targets.length} open loan applications. Choose the one these files belong to.`
        : `Attach to ${mediaTargetName(target)}.`}{" "}
      Images and PDFs can be up to 5 MiB; MP4 videos can be up to 20 MiB and 1 minute. Limit 12 files,
      including 2 videos.
    </p>
  );
}

/**
 * The application picker, shown only when more than one application can take
 * new media. One open application needs no choice, so nothing renders.
 */
export function MediaTargetField({
  targets,
  target,
  onSelect,
  disabled,
}: {
  targets: readonly LoanApplication[];
  target: LoanApplication;
  onSelect: (applicationId: string) => void;
  disabled?: boolean;
}) {
  if (targets.length < 2) return null;
  return (
    <div className="w-full sm:w-80">
      <label htmlFor={MEDIA_TARGET_FIELD_ID} className="mb-1.5 block text-xs font-medium text-text-secondary">
        Attach to application
      </label>
      <Select value={target.id} onValueChange={onSelect} disabled={disabled}>
        <SelectTrigger id={MEDIA_TARGET_FIELD_ID} className="w-full">
          <SelectValue>{mediaTargetName(target)}</SelectValue>
        </SelectTrigger>
        <SelectContent>
          {targets.map((application) => (
            <SelectItem key={application.id} value={application.id}>
              {mediaTargetName(application)} ({STATUS_STYLES[application.status].label})
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
