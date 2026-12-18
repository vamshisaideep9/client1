import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import {
  addMonths,
  advancePreview,
  installmentCount,
  installmentFor,
  monthText,
} from "./advance-request-math";
import {
  canDecide,
  DecisionControls,
  PendingRequest,
  withinLimitNow,
} from "./advance-request-queue";
import {
  AdvanceRequestForm,
  requestErrors,
  serverErrors,
  type AdvanceRequest,
  type Eligibility,
} from "./my-advance-requests";

// Fictional figures and people only.
const eligible: Eligibility = {
  eligible: true,
  blocked_reason: null,
  message: "",
  business_line: "loans",
  limit_paise: 2_500_000,
  max_months: 12,
  paid_month: "2026-12-01",
  recovery_start_month: "2027-01-01",
};

const request: AdvanceRequest = {
  id: "50000000-0000-4000-8000-000000000101",
  staff_id: "30000000-0000-4000-8000-000000000101",
  name: "Demo Officer",
  staff_code: "OF-DEMO-01",
  business_line: "loans",
  amount_paise: 1_000_000,
  months: 3,
  installment_paise: 333_334,
  installments: 3,
  limit_paise: 2_500_000,
  limit_now_paise: 2_500_000,
  reason: "Synthetic medical bill",
  status: "pending",
  created_at: "2026-12-12T06:00:00Z",
  mine: false,
  decided_by_name: "",
  decision_note: "",
  decided_at: null,
  cancelled_at: null,
  advance_id: null,
  paid_month: null,
  recovery_start_month: null,
};

const noop = () => undefined;

function buttons(html: string) {
  return [...html.matchAll(/<button([^>]*)>([^<]*)<\/button>/g)].map(([, attrs, label]) => ({
    label,
    disabled: /\sdisabled=""/.test(attrs),
  }));
}

describe("advance preview math", () => {
  it("cuts the ceiling of amount ÷ months and leaves the remainder to the last month", () => {
    expect(installmentFor(1_000_000, 3)).toBe(333_334);
    expect(installmentFor(1_200_000, 12)).toBe(100_000);
    expect(installmentCount(1_000_000, 333_334)).toBe(3);
    expect(installmentFor(1_000_000, 0)).toBe(0);
    expect(installmentFor(1_000_000, 13)).toBe(0);
    expect(installmentFor(0, 3)).toBe(0);
  });

  it("starts recovery the month after the advance is paid, across a year end", () => {
    expect(addMonths("2026-12-01", 1)).toBe("2027-01-01");
    expect(addMonths("2026-05-01", 12)).toBe("2027-05-01");
    expect(monthText("2027-01-01")).toBe("January 2027");
  });

  it("explains the monthly cut, the count, the start month and a smaller last cut", () => {
    expect(advancePreview(1_000_000, 3, "2027-01-01")).toBe(
      "₹3,333.34 will be deducted from your salary each month for 3 months, starting January 2027. The last cut is ₹3,333.32.",
    );
    expect(advancePreview(1_200_000, 12, "2027-01-01")).toBe(
      "₹1,000 will be deducted from your salary each month for 12 months, starting January 2027.",
    );
    expect(advancePreview(500_000, 1, null)).toBe(
      "₹5,000 will be deducted from your salary each month for 1 month.",
    );
    expect(advancePreview(500_000, 0, "2027-01-01")).toBe("");
  });
});

describe("staff advance request form", () => {
  it("shows the limit and a live preview while the person can ask", () => {
    const html = renderToStaticMarkup(
      <AdvanceRequestForm
        eligibility={eligible}
        values={{ amount: "10000", months: "3", reason: "Rent" }}
        errors={{}}
        busy={false}
        onChange={noop}
        onSubmit={noop}
      />,
    );
    expect(html).toContain("You can request up to <strong>₹25,000</strong>");
    expect(html).toContain("paid with the December 2026 payroll");
    expect(html).toContain("₹3,333.34 will be deducted from your salary each month for 3 months");
    expect(html).toContain('<label for="advance-amount"');
    expect(buttons(html)).toEqual([{ label: "Request advance", disabled: false }]);
  });

  it("is disabled with the blocking reason when the person cannot ask", () => {
    const html = renderToStaticMarkup(
      <AdvanceRequestForm
        eligibility={{
          ...eligible,
          eligible: false,
          blocked_reason: "unrecovered_advance",
          message: "Your earlier advance is still being repaid.",
        }}
        values={{ amount: "10000", months: "3", reason: "Rent" }}
        errors={{}}
        busy={false}
        onChange={noop}
        onSubmit={noop}
      />,
    );
    expect(html).toContain('role="note"');
    expect(html).toContain("Your earlier advance is still being repaid.");
    expect(html).toMatch(/<fieldset disabled=""/);
    expect(html).not.toContain("will be deducted");
    expect(buttons(html)).toEqual([{ label: "Request advance", disabled: true }]);
  });

  it("puts each error under its input, including located 422 issues", () => {
    expect(requestErrors({ amount: "30000", months: "", reason: " " }, 2_500_000)).toEqual({
      amount: "You can request up to ₹25,000.",
      months: "Choose how many months to pay it back.",
      reason: "Tell your Account Manager what it is for.",
    });
    expect(requestErrors({ amount: "250", months: "2", reason: "Fees" }, 2_500_000)).toEqual({});
    expect(
      serverErrors({
        error: "You can ask for at most one month's pay.",
        issues: [
          { field: "amount_paise", message: "You can ask for at most one month's pay." },
          { field: "other", message: "Something else." },
          { field: "extra", message: "And another." },
        ],
      }),
    ).toEqual({
      amount: "You can ask for at most one month's pay.",
      form: "Something else. And another.",
    });
    expect(serverErrors({ error: "Already waiting." })).toEqual({ form: "Already waiting." });

    const html = renderToStaticMarkup(
      <AdvanceRequestForm
        eligibility={eligible}
        values={{ amount: "30000", months: "3", reason: "Rent" }}
        errors={{ amount: "You can request up to ₹25,000." }}
        busy={false}
        onChange={noop}
        onSubmit={noop}
      />,
    );
    expect(html).toContain('aria-invalid="true" aria-describedby="advance-amount-error"');
    expect(html).toContain('<p id="advance-amount-error" role="alert"');
  });
});

describe("Account Manager decision panel", () => {
  it("needs a note to reject but not to approve", () => {
    expect(canDecide("", true)).toBe(true);
    expect(canDecide("  ", false)).toBe(false);
    expect(canDecide("Over budget", false)).toBe(true);
    const empty = renderToStaticMarkup(
      <DecisionControls request={request} note="" busy={false} onNote={noop} onDecide={noop} />,
    );
    expect(buttons(empty)).toEqual([
      { label: "Approve", disabled: false },
      { label: "Reject", disabled: true },
    ]);
    expect(empty).toContain("Note (required to reject)");
    const noted = renderToStaticMarkup(
      <DecisionControls
        request={request}
        note="Over budget"
        busy={false}
        onNote={noop}
        onDecide={noop}
      />,
    );
    expect(buttons(noted)).toEqual([
      { label: "Approve", disabled: false },
      { label: "Reject", disabled: false },
    ]);
  });

  it("never offers a decision on the manager's own request", () => {
    const html = renderToStaticMarkup(
      <DecisionControls
        request={{ ...request, mine: true }}
        note="x"
        busy={false}
        onNote={noop}
        onDecide={noop}
      />,
    );
    expect(buttons(html)).toEqual([]);
    expect(html).toContain("Another Account Manager or an Admin decides it.");
  });

  it("shows the amount, months, installment, reason and both limits", () => {
    const html = renderToStaticMarkup(
      <ul>
        <PendingRequest request={request}>{null}</PendingRequest>
      </ul>,
    );
    expect(html).toContain("₹10,000 over 3 months · ₹3,333.34 a month");
    expect(html).toContain("Synthetic medical bill");
    expect(html).toContain("Limit when asked ₹25,000 · limit today ₹25,000");
    expect(html).not.toContain("cannot be approved");
  });

  it("blocks approval when today's limit no longer covers the amount", () => {
    const lowered = { ...request, limit_now_paise: 900_000 };
    expect(withinLimitNow(lowered)).toBe(false);
    expect(withinLimitNow({ ...request, limit_now_paise: null })).toBe(false);
    const html = renderToStaticMarkup(
      <ul>
        <PendingRequest request={lowered}>
          <DecisionControls
            request={lowered}
            note=""
            busy={false}
            approvable={withinLimitNow(lowered)}
            onNote={noop}
            onDecide={noop}
          />
        </PendingRequest>
      </ul>,
    );
    expect(html).toContain("cannot be approved");
    expect(buttons(html)[0]).toEqual({ label: "Approve", disabled: true });
  });
});
