"use client";

import * as React from "react";

import Link from "next/link";
import { Clock } from "lucide-react";

import { Button } from "@/components/ui/button";
import { STATUS_STYLES } from "@/features/dashboard/loan-format";
import { RecordRefText } from "@/features/dashboard/record-ref";
import type { LoanApplication } from "@/lib/loans";
import { cn } from "@/lib/utils";

/**
 * Shown on the apply form instead of the questions when the Client already has
 * an in-progress application of the same loan product. Other products stay
 * open to them, so the way forward is to view this one or pick another.
 */
export function ApplicationInProgressNotice({
  application,
  onChooseAnother,
}: {
  application: LoanApplication;
  onChooseAnother: () => void;
}) {
  const status = STATUS_STYLES[application.status];
  return (
    <div className="grid gap-4">
      <div className="rounded-xl border border-warning/30 bg-warning/5 p-4">
        <div className="flex items-start gap-3">
          <Clock className="mt-0.5 h-5 w-5 shrink-0 text-warning" aria-hidden="true" />
          <div className="min-w-0">
            <h3 className="font-semibold text-text-primary">
              Your {application.loanTypeLabel} application is in progress
            </h3>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <RecordRefText value={application.applicationRef} />
              <span className={cn("inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium", status.className)}>
                {status.label}
              </span>
            </div>
            <p className="mt-2 text-sm text-text-secondary">
              You can have one active application for each loan product. You can still apply for a
              different loan product while this one is being processed.
            </p>
          </div>
        </div>
      </div>
      <div className="flex flex-wrap gap-3">
        <Button asChild className="bg-brand-cta text-white hover:bg-brand-cta-hover focus-visible:ring-ring">
          <Link href={`/dashboard/loans/${application.id}`}>View application</Link>
        </Button>
        <Button type="button" variant="outline" onClick={onChooseAnother}>
          Choose another product
        </Button>
      </div>
    </div>
  );
}
