// Record references are formatted by the API (apps/api/app/core/record_reference.py):
// `LN-00000123` for a loan application, `RE-00000123` for a property deal,
// `CC-00000123` / `IN-00000123` for a credit-card / insurance enquiry. The web
// only shows them and matches searches against them, in the same tolerant forms
// the API accepts: `LN-00000123`, `ln-123`, `LN 123`, `LN123` and a bare `123`,
// leading zeros ignored. A prefixed search matches only that prefix; a bare
// number matches any reference with that number. Digits are compared as
// strings, so numbers past 2^53 stay exact. Lead references (`LD-`) keep their
// own helpers in lib/lead-ref.ts.

export const RECORD_REF_PREFIXES = ["LN", "RE", "CC", "IN"] as const;
export type RecordRefPrefix = (typeof RECORD_REF_PREFIXES)[number];

const SEARCH_PATTERN = /^(?:(LN|RE|CC|IN)[\s-]?)?0*(\d{1,18})$/i;
const MAX_INPUT = 32;

export type RecordRefSearch = { prefix: RecordRefPrefix | null; digits: string };

/** The record a search term names (`{ prefix: "LN", digits: "123" }`), or null. */
export function parseRecordRef(value: string | null | undefined): RecordRefSearch | null {
  const text = (value ?? "").trim();
  if (!text || text.length > MAX_INPUT) return null;
  const match = SEARCH_PATTERN.exec(text);
  const digits = match?.[2];
  if (!match || !digits || /^0+$/.test(digits)) return null;
  const prefix = match[1] ? (match[1].toUpperCase() as RecordRefPrefix) : null;
  return { prefix, digits };
}

/** True when `search` names exactly this reference. */
export function matchesRecordRef(search: string, recordRef: string | null | undefined): boolean {
  const wanted = parseRecordRef(search);
  const actual = parseRecordRef(recordRef);
  if (!wanted || !actual?.prefix) return false;
  return wanted.digits === actual.digits && (wanted.prefix === null || wanted.prefix === actual.prefix);
}

/** True when `search` names exactly one of these references. */
export function matchesAnyRecordRef(
  search: string,
  recordRefs: readonly (string | null | undefined)[] | null | undefined,
): boolean {
  return (recordRefs ?? []).some((ref) => matchesRecordRef(search, ref));
}

const KIND_LABEL: Record<RecordRefPrefix, string> = {
  LN: "Loan ref",
  RE: "Deal ref",
  CC: "Card ref",
  IN: "Insurance ref",
};

/** A short visible label for a reference's badge, e.g. "Loan ref". */
export function recordRefLabel(recordRef: string | null | undefined): string {
  const prefix = parseRecordRef(recordRef)?.prefix;
  return prefix ? KIND_LABEL[prefix] : "Ref";
}
