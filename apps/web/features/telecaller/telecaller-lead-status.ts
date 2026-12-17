// Shared status/disposition vocabulary for the telecaller leads table and lead
// detail page — one set of maps, no drift between the two screens.

import type { LeadActivityCreate, LeadLifecycle, LeadStatusChoice } from "@/lib/telecaller-api";

export const STATUS_STYLE: Record<string, string> = {
  new: "bg-muted text-text-secondary",
  assigned: "bg-brand-cta-tint text-brand-cta",
  working: "bg-warning/10 text-warning",
  converted: "bg-success/10 text-success",
  closed: "bg-muted text-text-secondary",
  released: "bg-muted text-text-secondary",
};

export const STATUS_LABEL: Record<string, string> = {
  new: "New",
  assigned: "Assigned",
  working: "Working",
  converted: "Converted",
  closed: "Closed",
  released: "Released",
};

export const DISPOSITION_LABEL: Record<string, string> = {
  connected: "Connected",
  no_answer: "No answer",
  busy: "Busy",
  switched_off: "Switched off",
  not_connected: "Not connected",
  wrong_number: "Wrong number",
  number_not_exist: "Number does not exist",
  callback_requested: "Callback requested",
  not_interested: "Not interested",
};

export const DISPOSITION_OPTIONS: { value: LeadActivityCreate["disposition"]; label: string }[] = [
  { value: "connected", label: DISPOSITION_LABEL.connected },
  { value: "no_answer", label: DISPOSITION_LABEL.no_answer },
  { value: "busy", label: DISPOSITION_LABEL.busy },
  { value: "switched_off", label: DISPOSITION_LABEL.switched_off },
  { value: "not_connected", label: DISPOSITION_LABEL.not_connected },
  { value: "wrong_number", label: DISPOSITION_LABEL.wrong_number },
  { value: "number_not_exist", label: DISPOSITION_LABEL.number_not_exist },
  { value: "callback_requested", label: DISPOSITION_LABEL.callback_requested },
  { value: "not_interested", label: DISPOSITION_LABEL.not_interested },
];

export const INTEREST_OPTIONS: { value: NonNullable<LeadActivityCreate["interest_level"]>; label: string }[] = [
  { value: "hot", label: "Hot" },
  { value: "warm", label: "Warm" },
  { value: "cold", label: "Cold" },
];

export type LeadStatusValue = LeadStatusChoice["status"];

export const LEAD_STATUS_OPTIONS: { value: LeadStatusValue; label: string }[] = [
  { value: "working", label: "Working" },
  { value: "converted", label: "Converted" },
  { value: "closed", label: "Closed" },
];

export const LEAD_CLOSED_MESSAGE = "This lead is closed. It can't be changed or reopened.";

export type LeadStatusOption = {
  value: LeadStatusValue;
  label: string;
  /** The lead's status now: shown pressed, never clickable. */
  current: boolean;
  allowed: boolean;
  /** Why the server refuses this move right now, when it does. */
  reason: string | null;
};

export type LeadStatusControls = {
  /** Closed is final: no status change, call, task, deal or note. */
  readOnly: boolean;
  options: LeadStatusOption[];
  /** Each distinct refusal reason once, to show under the buttons. */
  reasons: string[];
};

/** Moves offered when an older API sent no lifecycle: shape only, no rules. */
function fallbackChoices(status: string): LeadStatusChoice[] {
  if (status === "converted") return [{ status: "closed", allowed: true }];
  if (status !== "assigned" && status !== "working") return [];
  return LEAD_STATUS_OPTIONS.filter((option) => option.value !== status).map((option) => ({
    status: option.value,
    allowed: true,
  }));
}

/**
 * Round 5 (items 11, 12) and round 6 S10b: the lead status controls follow
 * the server's lifecycle rules (`lifecycle` on the lead). A closed lead is
 * read-only; a negative latest call (Not interested, Wrong number, Number does
 * not exist) refuses Convert and open work refuses Close, each with its reason;
 * a converted lead offers only Close.
 */
export function leadStatusControls(
  status: string,
  lifecycle?: LeadLifecycle | null,
): LeadStatusControls {
  const readOnly = lifecycle ? lifecycle.read_only : status === "closed";
  if (readOnly) return { readOnly: true, options: [], reasons: [] };
  const choices = new Map(
    (lifecycle ? (lifecycle.status_choices ?? []) : fallbackChoices(status)).map((choice) => [
      choice.status,
      choice,
    ]),
  );
  const options: LeadStatusOption[] = [];
  for (const option of LEAD_STATUS_OPTIONS) {
    const choice = choices.get(option.value);
    if (option.value === status) {
      options.push({ ...option, current: true, allowed: false, reason: null });
    } else if (choice) {
      options.push({ ...option, current: false, allowed: choice.allowed, reason: choice.reason ?? null });
    }
  }
  const reasons = [
    ...new Set(options.flatMap((option) => (option.reason && !option.allowed ? [option.reason] : []))),
  ];
  return { readOnly: false, options, reasons };
}

// Call-history timeline dot color, keyed off the outcome of that call.
export function dispositionDotClass(disposition: string | null | undefined): string {
  if (disposition === "connected") return "bg-success";
  if (disposition === "not_interested" || disposition === "wrong_number" || disposition === "number_not_exist") {
    return "bg-destructive";
  }
  if (disposition === "callback_requested") return "bg-warning";
  return "bg-muted-foreground";
}

// Left-edge accent border on the lead detail header, echoing the status pill
// color at a glance — the same status vocabulary STATUS_STYLE already uses.
export function statusAccentBorderClass(status: string): string {
  if (status === "working") return "border-l-warning";
  if (status === "converted") return "border-l-success";
  if (status === "assigned") return "border-l-brand-cta";
  return "border-l-border";
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? "-"
    : d.toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}
