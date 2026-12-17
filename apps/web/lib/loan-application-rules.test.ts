import { describe, expect, it } from "vitest";

import type { LoanApplication, LoanStatus } from "@/lib/loans";

import {
  findInProgressApplicationOfType,
  isLoanApplicationInProgress,
  mediaTargetApplications,
  resolveMediaTarget,
} from "./loan-application-rules";

const HOME = "type-home";
const PERSONAL = "type-personal";

function application(id: string, loanTypeId: string, status: LoanStatus, openedOn: string): LoanApplication {
  return {
    id,
    applicationRef: `LN-0000000${id.length}`,
    loanTypeId,
    loanTypeLabel: loanTypeId === HOME ? "Home Loan" : "Personal Loan",
    status,
    statusReason: null,
    amountRequested: null,
    amountSanctioned: null,
    interestRate: null,
    processingFee: null,
    feeOutcome: null,
    openedOn,
    closedOn: null,
    formVersion: null,
    formSchema: null,
    formAnswers: null,
    leadProgress: null,
  };
}

describe("isLoanApplicationInProgress", () => {
  it("treats closed, rejected and disbursed as finished", () => {
    expect(isLoanApplicationInProgress("closed")).toBe(false);
    expect(isLoanApplicationInProgress("rejected")).toBe(false);
    expect(isLoanApplicationInProgress("disbursed")).toBe(false);
    for (const status of ["new", "under_review", "sanctioned", "on_hold"] as const) {
      expect(isLoanApplicationInProgress(status)).toBe(true);
    }
  });
});

describe("findInProgressApplicationOfType", () => {
  it("blocks only the same loan product while it is in progress", () => {
    const home = application("home", HOME, "under_review", "2026-12-01T09:00:00Z");
    expect(findInProgressApplicationOfType([home], HOME)).toBe(home);
    expect(findInProgressApplicationOfType([home], PERSONAL)).toBeNull();
  });

  it("does not block after the earlier one is disbursed, closed or rejected", () => {
    for (const status of ["disbursed", "closed", "rejected"] as const) {
      const finished = application("old", HOME, status, "2026-10-01T09:00:00Z");
      expect(findInProgressApplicationOfType([finished], HOME)).toBeNull();
    }
  });

  it("names the newest in-progress application of that product", () => {
    const older = application("older", HOME, "on_hold", "2026-10-01T09:00:00Z");
    const newer = application("newer", HOME, "new", "2026-12-01T09:00:00Z");
    expect(findInProgressApplicationOfType([older, newer], HOME)).toBe(newer);
  });
});

describe("media upload targets", () => {
  const disbursedHome = application("disbursed", HOME, "disbursed", "2026-09-01T09:00:00Z");
  const closedHome = application("closed", HOME, "closed", "2026-11-15T09:00:00Z");
  const activeHome = application("home", HOME, "submitted_to_bank", "2026-11-01T09:00:00Z");
  const activePersonal = application("personal", PERSONAL, "new", "2026-12-01T09:00:00Z");
  const all = [disbursedHome, closedHome, activeHome, activePersonal];

  it("lists every application the API still accepts media for, newest first", () => {
    expect(mediaTargetApplications(all).map((item) => item.id)).toEqual(["personal", "home", "disbursed"]);
  });

  it("defaults to the newest and keeps a valid choice", () => {
    const targets = mediaTargetApplications(all);
    expect(resolveMediaTarget(targets, null)).toBe(activePersonal);
    expect(resolveMediaTarget(targets, "home")).toBe(activeHome);
  });

  it("falls back to the newest when the chosen application closes", () => {
    const targets = mediaTargetApplications(all);
    expect(resolveMediaTarget(targets, "closed")).toBe(activePersonal);
    expect(resolveMediaTarget([], "home")).toBeNull();
  });
});
