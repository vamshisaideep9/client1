// Round 6: who funds a contest's prizes. A self-funded contest is run by a
// Team Manager for their own teams with prizes they give themselves (for
// example a team lunch); the company pays nothing for it, so it never shows a
// cash amount and never reaches payroll or Payouts.

import type { components } from "@contracts/generated/schema";

type Funding = components["schemas"]["ContestFunding"];

type Funded = { funding?: Funding | null; funded_by_name?: string | null };

export const FUNDING_LABEL: Record<Funding, string> = {
  company: "Company funded",
  self: "Self funded by me",
};

/** "Self-funded by <Team Manager>" for a self-funded contest, else null. */
export function fundingBadgeLabel(contest: Funded): string | null {
  if (contest.funding !== "self") return null;
  const name = contest.funded_by_name?.trim();
  return `Self-funded by ${name || "their Team Manager"}`;
}

/** One line for the prize area of a self-funded contest. */
export function selfFundedNote(contest: Funded): string | null {
  if (contest.funding !== "self") return null;
  const name = contest.funded_by_name?.trim() || "the Team Manager";
  return `${name} gives these prizes. The company pays nothing for this contest, and it is not part of anyone's pay.`;
}
