// URL schemas shared by the lead and task lists (client feedback round 4): the
// lead filters behind "More filters", the lead-history filters and the people
// filters, with short, readable URL keys. Each list adds its own search,
// status, dates, sort, tab and page on top (see `url-filters.ts`).

import { DISPOSITION_LABEL } from "@/features/telecaller/telecaller-lead-status";
import {
  INTEREST_LABEL,
  LOAN_STATUS_OPTIONS,
  REFERRER_SOURCE_LABEL,
  type LeadHistoryFilters,
  type LeadPeopleFilters,
  type LeadSignalFilters,
} from "@/features/telecaller/lead-signal-filters";

import type { FilterOption } from "./filter-options";
import {
  DEAL_STATUS_LABEL,
  PROPERTY_CATEGORY_LABEL,
  PROPERTY_SUBTYPE_LABEL,
  TRANSACTION_PRESENCE_LABEL,
} from "./product-filter-options";
import {
  FILTER_VALUE_PATTERN,
  choiceCodec,
  dateCodec,
  patternCodec,
  staffCodeListCodec,
  textCodec,
  uuidListCodec,
  yesNoCodec,
  type UrlCodec,
  type UrlSchema,
} from "./url-filters";

function labelChoices<T extends string>(labels: Readonly<Record<string, string>>, extra: readonly string[] = []) {
  return choiceCodec(["all", ...extra, ...Object.keys(labels)]) as unknown as UrlCodec<T>;
}

/** The "More filters" lead filters. `product=` is also what the home links use. */
export const LEAD_SIGNAL_URL_SCHEMA: UrlSchema<LeadSignalFilters> = {
  loanStatus: {
    key: "loan",
    codec: choiceCodec(["all", ...LOAN_STATUS_OPTIONS]) as UrlCodec<LeadSignalFilters["loanStatus"]>,
  },
  callStatus: { key: "call", codec: labelChoices<LeadSignalFilters["callStatus"]>(DISPOSITION_LABEL, ["not_called"]) },
  interest: { key: "interest", codec: labelChoices<LeadSignalFilters["interest"]>(INTEREST_LABEL) },
  source: { key: "source", codec: labelChoices<LeadSignalFilters["source"]>(REFERRER_SOURCE_LABEL) },
  referredBy: { key: "ref", codec: textCodec(40) },
  loanTypeIds: { key: "product", codec: uuidListCodec },
  bankId: { key: "bank", codec: patternCodec(FILTER_VALUE_PATTERN) },
  dealStatus: { key: "deal", codec: labelChoices<string>(DEAL_STATUS_LABEL) },
  propertyCategory: { key: "pcat", codec: labelChoices<string>(PROPERTY_CATEGORY_LABEL) },
  propertySubtype: { key: "ptype", codec: labelChoices<string>(PROPERTY_SUBTYPE_LABEL) },
  txnPresence: {
    key: "txn",
    codec: labelChoices<LeadSignalFilters["txnPresence"]>(TRANSACTION_PRESENCE_LABEL),
  },
  txnFrom: { key: "txnFrom", codec: dateCodec },
  txnTo: { key: "txnTo", codec: dateCodec },
  txnBank: { key: "txnBank", codec: textCodec(100) },
  txnAmountMin: { key: "txnMin", codec: textCodec(20) },
  txnAmountMax: { key: "txnMax", codec: textCodec(20) },
};

export const LEAD_HISTORY_URL_SCHEMA: UrlSchema<LeadHistoryFilters> = {
  resubmission: { key: "resubmitted", codec: yesNoCodec },
  expired: { key: "expired", codec: yesNoCodec },
  reassigned: { key: "reassigned", codec: yesNoCodec },
};

export const LEAD_PEOPLE_URL_SCHEMA: UrlSchema<LeadPeopleFilters> = {
  telecallerCodes: { key: "telecaller", codec: staffCodeListCodec },
  officerCodes: { key: "officer", codec: staffCodeListCodec },
};

/** A column sort in the URL: `sort=<column>&dir=desc`. */
export type UrlSort<K extends string> = { sortKey: K; sortDir: "asc" | "desc" };

export function sortUrlSchema<const K extends string>(keys: readonly K[]): UrlSchema<UrlSort<K>> {
  return {
    sortKey: { key: "sort", codec: choiceCodec(keys) },
    sortDir: { key: "dir", codec: choiceCodec(["asc", "desc"] as const) },
  };
}

/** A staff member as a people-filter option: "Olga Field · EM-LN7K9OLGA". */
export type StaffRef = { name?: string | null; staff_code: string };

export function staffOption(staff: StaffRef): FilterOption {
  const name = staff.name?.trim();
  return { value: staff.staff_code, label: name ? `${name} · ${staff.staff_code}` : staff.staff_code };
}

/** One option per staff code, first label winning, sorted by label. */
export function staffOptions(staff: readonly (StaffRef | null | undefined)[]): FilterOption[] {
  const byCode = new Map<string, FilterOption>();
  for (const member of staff) {
    if (member?.staff_code && !byCode.has(member.staff_code)) byCode.set(member.staff_code, staffOption(member));
  }
  return [...byCode.values()].sort((a, b) => a.label.localeCompare(b.label));
}
