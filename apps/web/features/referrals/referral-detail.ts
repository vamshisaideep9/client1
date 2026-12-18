// What the referral "Details" dialog says about a referral, its lead, loan and
// bonus (round 6 S13). Pure, so the wording and the amount rule are unit-tested.
// The API decides what a referrer may see (services/referral_details.py).

import { formatDate, formatPaise, formatRupeesExact } from "@/lib/format";
import type { Referral, ReferralDetail } from "@/lib/referrals-api";

type ReferralLoan = NonNullable<ReferralDetail["loan"]>;

export type DatedStep = { key: string; label: string; date: string };

/** The loan's recorded milestones, oldest first; a stage without a date is left out. */
export function loanMilestones(loan: ReferralLoan): DatedStep[] {
  const steps: [string, string, string | null][] = [
    ["applied", "Applied", loan.applied_at],
    ["submitted", "Submitted to bank", loan.submitted_at],
    ["approved", "Approved", loan.approved_at],
    ["disbursed", "Disbursed", loan.disbursed_at],
    ["closed", loan.status === "rejected" ? "Rejected" : "Closed", loan.closed_at],
  ];
  return steps.flatMap(([key, label, at]) => (at ? [{ key, label, date: formatDate(at) }] : []));
}

/**
 * The final loan amount, or why there is none yet. Null for a rejected loan,
 * which never gets one. Only a closed loan's amount is ever printed.
 */
export function finalAmountText(loan: ReferralLoan): { amount: string | null; note: string | null } | null {
  if (loan.status === "rejected") return null;
  if (loan.status !== "closed") return { amount: null, note: "Shown once the loan is closed" };
  const amount = formatRupeesExact(loan.final_loan_amount);
  return amount ? { amount, note: null } : { amount: null, note: "Not recorded" };
}

/** Why the lead, or its loan, is not listed; null when there is nothing to explain. */
export function leadNote(detail: ReferralDetail): string | null {
  if (detail.lead_state === "not_registered") {
    return "They have not registered yet. Their lead appears here once they do.";
  }
  if (!detail.lead) return "Lead details are not available for this referral.";
  if (detail.lead.business_line === "loans" && !detail.loan) {
    return "Loan status appears here once a loan is linked to this referral.";
  }
  return null;
}

const STEP_ORDER = ["pending", "converted", "accrued", "paid"] as const;

export type RewardStep = { key: (typeof STEP_ORDER)[number]; label: string; done: boolean; date: string | null };

/**
 * The referral's one-time path to its bonus. Empty for a voided referral.
 * `detail` is null until it has loaded; it adds the payment date and whether
 * the person has registered at all.
 */
export function rewardSteps(referral: Referral, detail: ReferralDetail | null): RewardStep[] {
  const status = STEP_ORDER.indexOf(referral.conversion_status as (typeof STEP_ORDER)[number]);
  if (status < 0) return [];
  const reached = detail?.lead_state === "not_registered" ? -1 : status;
  const kind = referral.converted_item?.kind;
  const steps: Omit<RewardStep, "done">[] = [
    { key: "pending", label: "Signed up with your code", date: referral.created_at },
    {
      key: "converted",
      label:
        kind === "loan" ? "Loan closed" : kind === "property" ? "Property deal closed" : "First loan or property deal closed",
      date: referral.converted_at,
    },
    // The bonus is decided in the same step as the conversion.
    { key: "accrued", label: "Referral bonus earned, referral closed", date: referral.converted_at },
    { key: "paid", label: "Bonus paid to you", date: detail?.bonus_paid_at ?? null },
  ];
  return steps.map((step, index) => ({
    ...step,
    done: index <= reached,
    date: index <= reached && step.date ? formatDate(step.date) : null,
  }));
}

/** The referrer's own bonus in one line: the amount and where it stands. */
export function bonusSummary(referral: Referral): { amount: string | null; status: string } {
  const amount = referral.bonus_amount_paise != null ? formatPaise(referral.bonus_amount_paise) : null;
  switch (referral.conversion_status) {
    case "paid":
      return { amount, status: "Paid" };
    case "accrued":
      return { amount, status: "Earned, not paid yet" };
    case "converted":
      return { amount: null, status: "No bonus earned" };
    case "void":
      return { amount: null, status: "Not eligible" };
    default:
      return { amount: null, status: "Not earned yet" };
  }
}
