import { describe, expect, it } from "vitest";

import { formatDate } from "@/lib/format";
import type { ReferralDetail } from "@/lib/referrals-api";

import { bonusSummary, finalAmountText, leadNote, loanMilestones, rewardSteps } from "./referral-detail";

const loan: NonNullable<ReferralDetail["loan"]> = {
  application_ref: "LN-00000012",
  product_label: "Home Loan",
  status: "closed",
  applied_at: "2026-11-01T06:00:00Z",
  submitted_at: "2026-11-05T06:00:00Z",
  approved_at: null,
  disbursed_at: "2026-11-20T06:00:00Z",
  closed_at: "2026-12-01T06:00:00Z",
  final_loan_amount: "2400000.50",
};

const detail: ReferralDetail = {
  id: "ref-1",
  referred_mobile_masked: "***3210",
  business_line: "loans",
  conversion_status: "accrued",
  bonus_amount_paise: 50_000,
  converted_at: "2026-12-01T06:00:00Z",
  created_at: "2026-10-30T06:00:00Z",
  converted_item: { kind: "loan", title: "Home Loan" },
  eligibility: "eligible",
  eligibility_reason: null,
  eligibility_reason_label: null,
  referred_name: "Meera Nair",
  lead_state: "available",
  lead: {
    lead_ref: "LD-00000042",
    business_line: "loans",
    product_label: "Home Loan",
    lead_progress: "converted",
  },
  loan,
  bonus_paid_at: null,
};

describe("loanMilestones", () => {
  it("lists recorded stages in order and skips a stage without a date", () => {
    expect(loanMilestones(loan)).toEqual([
      { key: "applied", label: "Applied", date: formatDate(loan.applied_at) },
      { key: "submitted", label: "Submitted to bank", date: formatDate(loan.submitted_at) },
      { key: "disbursed", label: "Disbursed", date: formatDate(loan.disbursed_at) },
      { key: "closed", label: "Closed", date: formatDate(loan.closed_at) },
    ]);
  });

  it("names the end of a rejected loan", () => {
    const steps = loanMilestones({ ...loan, status: "rejected", submitted_at: null, disbursed_at: null });
    expect(steps.map((step) => step.label)).toEqual(["Applied", "Rejected"]);
  });
});

describe("finalAmountText", () => {
  it("prints the confirmed amount of a closed loan", () => {
    expect(finalAmountText(loan)).toEqual({ amount: "₹24,00,000.50", note: null });
  });

  it("never prints an amount before closure", () => {
    for (const status of ["new", "sanctioned", "disbursed", "on_hold"] as const) {
      expect(finalAmountText({ ...loan, status })?.amount).toBeNull();
    }
    expect(finalAmountText({ ...loan, status: "rejected" })).toBeNull();
  });

  it("says so when a loan was closed without one", () => {
    expect(finalAmountText({ ...loan, final_loan_amount: null })).toEqual({ amount: null, note: "Not recorded" });
  });
});

describe("leadNote", () => {
  it("explains a missing lead or loan and stays quiet otherwise", () => {
    expect(leadNote(detail)).toBeNull();
    expect(leadNote({ ...detail, loan: null })).toContain("Loan status appears here");
    expect(leadNote({ ...detail, lead_state: "not_registered", lead: null, loan: null })).toContain(
      "not registered yet",
    );
    expect(leadNote({ ...detail, lead_state: "unavailable", lead: null, loan: null })).toContain("not available");
    const property = { ...detail.lead!, business_line: "real_estate" as const };
    expect(leadNote({ ...detail, lead: property, loan: null })).toBeNull();
  });
});

describe("rewardSteps and bonusSummary", () => {
  it("dates each step that was reached", () => {
    const accrued = rewardSteps(detail, null);
    expect(accrued.map((step) => step.done)).toEqual([true, true, true, false]);
    expect(accrued[1]).toMatchObject({ label: "Loan closed", date: formatDate(detail.converted_at) });
    expect(accrued[3].date).toBeNull();
    expect(bonusSummary(detail)).toEqual({ amount: "₹500", status: "Earned, not paid yet" });

    const paid = { ...detail, conversion_status: "paid" };
    // Paid is known from the list; its date only from the loaded detail.
    expect(rewardSteps(paid, null)[3]).toMatchObject({ done: true, date: null });
    expect(rewardSteps(paid, { ...paid, bonus_paid_at: "2026-12-10T06:00:00Z" })[3]).toMatchObject({
      done: true,
      date: formatDate("2026-12-10T06:00:00Z"),
    });
    expect(bonusSummary(paid).status).toBe("Paid");
  });

  it("names a property deal, and has no steps for a voided referral", () => {
    const property = { ...detail, converted_item: { kind: "property" as const, title: "Lakeview" } };
    expect(rewardSteps(property, null)[1].label).toBe("Property deal closed");
    const voided = { ...detail, conversion_status: "void", bonus_amount_paise: null };
    expect(rewardSteps(voided, null)).toEqual([]);
    expect(bonusSummary(voided)).toEqual({ amount: null, status: "Not eligible" });
  });

  it("has only the sign-up step while pending", () => {
    const pending = { ...detail, conversion_status: "pending", converted_at: null, converted_item: null };
    expect(rewardSteps(pending, null).map((step) => [step.done, step.date !== null])).toEqual([
      [true, true],
      [false, false],
      [false, false],
      [false, false],
    ]);
    expect(bonusSummary({ ...pending, bonus_amount_paise: null }).status).toBe("Not earned yet");
    const unregistered = { ...pending, lead_state: "not_registered" as const, lead: null, loan: null };
    expect(rewardSteps(unregistered, unregistered).some((step) => step.done || step.date)).toBe(false);
  });
});
