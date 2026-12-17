"use client";

import * as React from "react";

import { RecordRefBadge, RecordRefList, RecordRefText } from "@/features/dashboard/record-ref";

/**
 * A lead's read-only reference (`LD-00000123`) as the API formats it. Staff
 * and Agent screens, and a referring Client's own referral details (round 6
 * S13); the public site and other client screens never show it.
 * Thin wrappers over the shared record-reference display, kept so lead call
 * sites and their accessible names stay unchanged.
 */
export function LeadRefText(props: { value: string | null | undefined; className?: string }) {
  return <RecordRefText {...props} />;
}

/** Several references (a grouped payout), comma separated. */
export function LeadRefList(props: { values: readonly string[] | null | undefined; className?: string }) {
  return <RecordRefList {...props} />;
}

/** The reference with a copy button, for a lead's detail header. */
export function LeadRefBadge({ value }: { value: string | null | undefined }) {
  return <RecordRefBadge value={value} label="Lead ref" name="lead reference" />;
}
