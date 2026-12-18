"use client";

import Link from "next/link";
import { Building2, Check, Circle, Landmark } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { FetchError } from "@/features/dashboard/fetch-error";
import { LeadProgressBadge } from "@/features/dashboard/lead-progress-badge";
import { LeadRefText } from "@/features/dashboard/lead-ref";
import { STATUS_STYLES } from "@/features/dashboard/loan-format";
import { RecordRefText } from "@/features/dashboard/record-ref";
import { getReferral, type Referral, type ReferralDetail } from "@/lib/referrals-api";
import { useWorkspaceRead } from "@/lib/use-workspace-read";
import { cn } from "@/lib/utils";

import { bonusSummary, finalAmountText, leadNote, loanMilestones, rewardSteps } from "./referral-detail";

// Per-referral detail for the referrer: the referred person's name and masked
// mobile, the lead's reference, product and progress, the loan's status with
// dates, the final loan amount once the loan is closed, and the referrer's own
// bonus. No other amount, form answer, document, call or note is sent by the
// API (ReferralDetailRead), so nothing here has to hide one.
export function ReferralDetailDialog({ referral }: { referral: Referral }) {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="ghost" size="sm" className="min-h-9">
          Details
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Referral {referral.referred_mobile_masked}</DialogTitle>
          <DialogDescription>
            A referral earns a bonus once, on the referred person&apos;s first completed loan or
            property deal. After that the referral is closed.
          </DialogDescription>
        </DialogHeader>
        {/* Mounted only while open, so the list page makes no per-row request. */}
        <ReferralDetailBody referral={referral} />
      </DialogContent>
    </Dialog>
  );
}

function ReferralDetailBody({ referral }: { referral: Referral }) {
  const { state, retry } = useWorkspaceRead(() => getReferral(referral.id), [referral.id], { live: false });
  const detail = state.status === "ready" ? state.data : null;
  // The list row fills the bonus section until the newer answer arrives.
  const current: Referral = detail ?? referral;
  const item = current.converted_item ?? null;
  // A loan's product is named with the lead below; the card stands in for it
  // when the lead cannot be shown.
  const showItem =
    item !== null && (item.kind === "property" || state.status === "error" || (detail !== null && !detail.lead));

  return (
    <>
      {showItem ? <ConvertedItem item={item} /> : null}
      {state.status === "error" ? (
        <FetchError status={state.code} message={state.error} onRetry={() => void retry()} />
      ) : detail ? (
        <ReferredLead detail={detail} />
      ) : (
        <LeadLoading />
      )}
      <RewardStatus referral={current} detail={detail} />
    </>
  );
}

function LeadLoading() {
  return (
    <div role="status" className="grid gap-3 rounded-xl border border-border p-4">
      <span className="sr-only">Loading lead details…</span>
      <Skeleton className="h-4 w-32" />
      <Skeleton className="h-4 w-full" />
      <Skeleton className="h-4 w-3/4" />
    </div>
  );
}

function ConvertedItem({ item }: { item: NonNullable<Referral["converted_item"]> }) {
  return (
    <div className="flex gap-3 rounded-xl border border-border bg-surface p-4">
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-brand-cta-tint text-brand-link">
        {item.kind === "property" ? (
          <Building2 className="h-5 w-5" aria-hidden />
        ) : (
          <Landmark className="h-5 w-5" aria-hidden />
        )}
      </span>
      <div className="min-w-0">
        <p className="text-xs font-medium text-text-secondary">
          {item.kind === "property" ? "Property" : "Loan product"}
        </p>
        <p className="font-semibold text-text-primary [overflow-wrap:anywhere]">{item.title}</p>
        {item.location ? <p className="text-sm text-text-secondary">{item.location}</p> : null}
        {item.property_type ? <p className="text-xs text-text-secondary">{item.property_type}</p> : null}
        {item.property_id ? (
          <Link
            href={`/real-estate/properties/${item.property_id}`}
            className="mt-1 inline-block text-sm font-medium text-brand-link hover:underline"
          >
            View listing
          </Link>
        ) : null}
      </div>
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5">
      <dt className="text-text-secondary">{label}</dt>
      <dd className="min-w-0 font-medium text-text-primary [overflow-wrap:anywhere]">{children}</dd>
    </div>
  );
}

function ReferredLead({ detail }: { detail: ReferralDetail }) {
  const { lead, loan } = detail;
  const note = leadNote(detail);
  const finalAmount = loan ? finalAmountText(loan) : null;
  return (
    <div className="grid gap-4 rounded-xl border border-border p-4 text-sm">
      <section aria-labelledby="referral-lead-heading" className="grid gap-2">
        <h3 id="referral-lead-heading" className="font-semibold text-text-primary">
          Referred lead
        </h3>
        <dl className="grid gap-2">
          {detail.referred_name ? <Row label="Name">{detail.referred_name}</Row> : null}
          <Row label="Mobile">{detail.referred_mobile_masked}</Row>
          {lead ? (
            <>
              <Row label="Lead ref">
                <LeadRefText value={lead.lead_ref} />
              </Row>
              {lead.product_label ? <Row label="Product">{lead.product_label}</Row> : null}
              <Row label="Lead progress">
                <LeadProgressBadge value={lead.lead_progress} hint={false} />
              </Row>
            </>
          ) : null}
        </dl>
        {note ? <p className="text-text-secondary">{note}</p> : null}
      </section>

      {loan ? (
        <section aria-labelledby="referral-loan-heading" className="grid gap-2 border-t border-border pt-4">
          <h3 id="referral-loan-heading" className="font-semibold text-text-primary">
            Loan status
          </h3>
          <dl className="grid gap-2">
            <Row label="Application ref">
              <RecordRefText value={loan.application_ref} />
            </Row>
            <Row label="Status">
              <span
                className={cn(
                  "inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium",
                  STATUS_STYLES[loan.status].className,
                )}
              >
                {STATUS_STYLES[loan.status].label}
              </span>
            </Row>
            {loanMilestones(loan).map((step) => (
              <Row key={step.key} label={step.label}>
                <span className="font-normal tabular-nums">{step.date}</span>
              </Row>
            ))}
            {finalAmount ? (
              <Row label="Final loan amount">
                {finalAmount.amount ? (
                  <span className="text-base font-semibold tabular-nums">{finalAmount.amount}</span>
                ) : (
                  <span className="font-normal text-text-secondary">{finalAmount.note}</span>
                )}
              </Row>
            ) : null}
          </dl>
        </section>
      ) : null}
    </div>
  );
}

function RewardStatus({ referral, detail }: { referral: Referral; detail: ReferralDetail | null }) {
  const steps = rewardSteps(referral, detail);
  const bonus = bonusSummary(referral);
  const reason = referral.eligibility === "not_eligible" ? referral.eligibility_reason_label : null;
  return (
    <section aria-labelledby="referral-reward-heading" className="grid gap-3">
      <h3 id="referral-reward-heading" className="text-sm font-semibold text-text-primary">
        Your referral bonus
      </h3>
      {steps.length > 0 ? (
        <ol className="grid gap-3" aria-label="Referral progress">
          {steps.map((step) => (
            <li key={step.key} className="flex items-start gap-3">
              <span
                className={cn(
                  "mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full",
                  step.done ? "bg-success text-white" : "border border-border text-text-secondary",
                )}
              >
                {step.done ? <Check className="h-3 w-3" aria-hidden /> : <Circle className="h-2 w-2" aria-hidden />}
              </span>
              <div className="text-sm">
                <p className={cn(step.done ? "font-medium text-text-primary" : "text-text-secondary")}>
                  {step.label}
                  <span className="sr-only">{step.done ? " (done)" : " (not yet)"}</span>
                </p>
                {step.date ? <p className="text-xs text-text-secondary">{step.date}</p> : null}
              </div>
            </li>
          ))}
        </ol>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-xl bg-muted/60 px-4 py-3 text-sm">
        <span className="text-text-secondary">
          {bonus.status}
          {reason ? <span className="block text-xs">{reason}</span> : null}
        </span>
        {bonus.amount ? <span className="font-semibold tabular-nums text-text-primary">{bonus.amount}</span> : null}
      </div>
    </section>
  );
}
