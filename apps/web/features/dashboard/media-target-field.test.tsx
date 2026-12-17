import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { LoanApplication } from "@/lib/loans";

import { ApplicationInProgressNotice } from "./application-in-progress-notice";
import { MEDIA_TARGET_FIELD_ID, MediaTargetField, MediaTargetIntro, mediaTargetName } from "./media-target-field";

function application(id: string, label: string, ref: string, status: LoanApplication["status"]): LoanApplication {
  return {
    id,
    applicationRef: ref,
    loanTypeId: `type-${id}`,
    loanTypeLabel: label,
    status,
    statusReason: null,
    amountRequested: null,
    amountSanctioned: null,
    interestRate: null,
    processingFee: null,
    feeOutcome: null,
    openedOn: "2026-12-01T09:00:00Z",
    closedOn: null,
    formVersion: null,
    formSchema: null,
    formAnswers: null,
    leadProgress: null,
  };
}

const home = application("home", "Home Loan", "LN-00000042", "under_review");
const personal = application("personal", "Personal Loan", "LN-00000051", "new");

describe("MediaTargetField", () => {
  it("needs no picker for a single open application and names it instead", () => {
    expect(renderToStaticMarkup(<MediaTargetField targets={[home]} target={home} onSelect={() => {}} />)).toBe("");
    expect(renderToStaticMarkup(<MediaTargetIntro targets={[home]} target={home} />)).toContain(
      "Attach to Home Loan · LN-00000042.",
    );
  });

  it("offers a labelled application picker when several are open", () => {
    const html = renderToStaticMarkup(
      <MediaTargetField targets={[personal, home]} target={home} onSelect={() => {}} />,
    );
    expect(html).toContain(`<label for="${MEDIA_TARGET_FIELD_ID}"`);
    expect(html).toContain("Attach to application");
    expect(html).toMatch(new RegExp(`id="${MEDIA_TARGET_FIELD_ID}"[^>]*role="combobox"|role="combobox"[^>]*id="${MEDIA_TARGET_FIELD_ID}"`));
    expect(html).toContain("Home Loan · LN-00000042");
    expect(renderToStaticMarkup(<MediaTargetIntro targets={[personal, home]} target={home} />)).toContain(
      "You have 2 open loan applications.",
    );
  });

  it("falls back to the product name when a reference is missing", () => {
    expect(mediaTargetName({ ...home, applicationRef: "" })).toBe("Home Loan");
  });
});

describe("ApplicationInProgressNotice", () => {
  it("names the in-progress application with its status and a way forward", () => {
    const html = renderToStaticMarkup(<ApplicationInProgressNotice application={home} onChooseAnother={() => {}} />);
    expect(html).toContain("Your Home Loan application is in progress");
    expect(html).toContain("LN-00000042");
    expect(html).toContain("Under review");
    expect(html).toContain('href="/dashboard/loans/home"');
    expect(html).toContain("Choose another product");
  });
});
