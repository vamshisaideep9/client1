// Formatting and labels for the Agent's commission, transaction and lead
// history views (CS-022). Pure and unit-tested.
//
// User decision of 2026-12-18: an Agent keeps seeing the requested and
// sanctioned amounts, call outcomes and call notes of their own leads, and
// also gets round 6: the final loan amount, each disbursed loan and whether
// the final amount still awaits confirmation. The API applies the Admin's
// Agent rules first (a hidden amount arrives as null); the loan intake,
// documents and KYC never reach an Agent.
import { CHEQUE_STATUS_LABEL, DISBURSEMENT_KIND_LABEL } from "@/features/loans/loan-information";
import type { AgentLeadHistory } from "@/lib/agent-api";
import { formatRupeesExact } from "@/lib/format";

import { humanizeStatus } from "./agent-earnings-filters";

const WHEN = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "Asia/Kolkata",
});

/** "5 Oct 2026" (IST), or "—" when there is no date. */
export function formatWhen(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "—" : WHEN.format(date);
}

const RUPEES = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

/** A deal amount the API sends as a decimal string in rupees ("2500000.00"). */
export function formatDealAmount(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const amount = Number(value);
  return Number.isFinite(amount) ? RUPEES.format(amount) : "—";
}

export type HistoryRequestKind =
  | "loan_application"
  | "service_enquiry"
  | "property_deal"
  | "property_enquiry"
  | "site_visit";

export const HISTORY_KIND_LABEL: Record<HistoryRequestKind, string> = {
  loan_application: "Loan application",
  service_enquiry: "Card / insurance request",
  property_deal: "Property deal",
  property_enquiry: "Property enquiry",
  site_visit: "Site visit",
};

type HistoryApplication = AgentLeadHistory["applications"][number];
type HistoryDisbursementRow = NonNullable<HistoryApplication["disbursements"]>[number];

export type HistoryDisbursementPart = {
  /** "Balance transfer" or "Direct". */
  label: string;
  /** "₹12,00,000", or null when the Admin hides amounts. */
  amount: string | null;
  /** "Cheque deposited", "Cheque returned" or "Cheque status not recorded". */
  cheque: string;
  returned: boolean;
};

export type HistoryDisbursement = {
  key: string;
  /** "Home Loan · Canara Bank" */
  title: string;
  /** "Balance transfer and fresh funds · Disbursed 20 Sept 2026" */
  detail: string;
  parts: HistoryDisbursementPart[];
};

function chequeText(status: HistoryDisbursementRow["bt_cheque"]): string {
  return status ? `Cheque ${CHEQUE_STATUS_LABEL[status].toLowerCase()}` : "Cheque status not recorded";
}

/** Each disbursed loan of an application, in the order the Telecaller entered them. */
export function historyDisbursements(application: HistoryApplication): HistoryDisbursement[] {
  return (application.disbursements ?? []).map((row, index) => {
    const parts: HistoryDisbursementPart[] = [];
    if (row.kind !== "fresh") {
      parts.push({
        label: "Balance transfer",
        amount: formatRupeesExact(row.bt_amount),
        cheque: chequeText(row.bt_cheque),
        returned: row.bt_cheque === "returned",
      });
    }
    if (row.kind !== "bt") {
      parts.push({
        label: "Direct",
        amount: formatRupeesExact(row.direct_amount),
        cheque: chequeText(row.direct_cheque),
        returned: row.direct_cheque === "returned",
      });
    }
    return {
      key: `${application.id}:${index}`,
      title: [row.product, row.bank].filter(Boolean).join(" · ") || "Disbursed loan",
      detail: [
        DISBURSEMENT_KIND_LABEL[row.kind] ?? null,
        row.disbursed_on ? `Disbursed ${formatWhen(`${row.disbursed_on}T06:30:00Z`)}` : null,
      ]
        .filter(Boolean)
        .join(" · "),
      parts,
    };
  });
}

export type HistoryRequest = {
  key: string;
  kind: HistoryRequestKind;
  title: string;
  detail: string | null;
  /** The amount confirmed when the loan closed; null for anything else (round 6 S13). */
  finalAmount: string | null;
  /** A disbursed loan whose final amount awaits confirmation (amounts visible only). */
  finalPending: boolean;
  /** Each disbursed loan; empty for anything but a loan application. */
  disbursements: HistoryDisbursement[];
  /** The record's own reference (`LN-`, `CC-`/`IN-`, `RE-`), when it has one. */
  reference: string | null;
  status: string;
  at: string;
};

/** Every application, request, deal, enquiry and visit on the lead, newest first. */
export function historyRequests(history: AgentLeadHistory): HistoryRequest[] {
  const items: HistoryRequest[] = [
    ...history.applications.map((a) => {
      const finalAmount = a.status === "closed" ? formatRupeesExact(a.final_loan_amount) : null;
      // The requested and sanctioned amounts stay next to the final amount.
      const requested = a.amount_requested ? `Requested ${formatDealAmount(a.amount_requested)}` : null;
      const sanctioned = a.amount_sanctioned ? `Sanctioned ${formatDealAmount(a.amount_sanctioned)}` : null;
      return {
        key: `loan_application:${a.id}`,
        kind: "loan_application" as const,
        title: a.product_label ?? "Loan",
        detail:
          [
            a.bank_name,
            requested,
            sanctioned,
            a.disbursed_at ? `Disbursed ${formatWhen(a.disbursed_at)}` : null,
            a.status === "closed" && a.closed_at ? `Closed ${formatWhen(a.closed_at)}` : null,
          ]
            .filter(Boolean)
            .join(" · ") || null,
        finalAmount,
        finalPending: !finalAmount && a.final_amount_pending === true,
        disbursements: historyDisbursements(a),
        reference: a.application_ref ?? null,
        status: a.status,
        at: a.opened_at,
      };
    }),
    ...history.service_enquiries.map((s) => ({
      key: `service_enquiry:${s.id}`,
      kind: "service_enquiry" as const,
      title: s.product_label ?? "Request",
      detail: s.product_category ? humanizeStatus(s.product_category) : null,
      finalAmount: null,
      finalPending: false,
      disbursements: [],
      reference: s.enquiry_ref ?? null,
      status: s.status,
      at: s.submitted_at,
    })),
    ...history.deals.map((d) => ({
      key: `property_deal:${d.id}`,
      kind: "property_deal" as const,
      title: d.property_title ?? "Property",
      detail:
        [
          d.property_category ? humanizeStatus(d.property_category) : null,
          d.price_quoted ? `Quoted ${formatDealAmount(d.price_quoted)}` : null,
          d.booking_amount ? `Booked ${formatDealAmount(d.booking_amount)}` : null,
        ]
          .filter(Boolean)
          .join(" · ") || null,
      finalAmount: null,
      finalPending: false,
      disbursements: [],
      reference: d.deal_ref ?? null,
      status: d.status,
      at: d.opened_at,
    })),
    ...history.enquiries.map((q) => ({
      key: `property_enquiry:${q.id}`,
      kind: "property_enquiry" as const,
      title: q.title,
      detail: [q.locality, q.city].filter(Boolean).join(", ") || null,
      finalAmount: null,
      finalPending: false,
      disbursements: [],
      reference: null,
      status: q.status,
      at: q.created_at,
    })),
    ...history.site_visits.map((v) => ({
      key: `site_visit:${v.id}`,
      kind: "site_visit" as const,
      title: v.title,
      detail: `Visit ${formatWhen(`${v.preferred_date}T06:30:00Z`)} · ${humanizeStatus(v.preferred_time_slot)}`,
      finalAmount: null,
      finalPending: false,
      disbursements: [],
      reference: null,
      status: v.status,
      at: v.created_at,
    })),
  ];
  return items.sort((a, b) => b.at.localeCompare(a.at));
}

type HistoryEvent = AgentLeadHistory["timeline"][number];

/** One plain-language line per timeline event. */
export function timelineLabel(event: HistoryEvent): string {
  const to = event.to_status ? humanizeStatus(event.to_status) : null;
  const from = event.from_status ? humanizeStatus(event.from_status) : null;
  switch (event.event) {
    case "introduced":
      return "You introduced this lead";
    case "lead_assigned":
      return "Assigned to a telecaller";
    case "agent_lead_expired":
      return "Your 30-day window ended and the lead returned to the pool";
    case "agent_lead_resubmitted":
      return "You resubmitted the lead";
    case "team_lead_status_updated":
      return to ? `Marked ${to.toLowerCase()} by a team manager` : "Status changed by a team manager";
    case "team_lead_reassigned":
      return "Moved to another telecaller";
    case "loan_application_updated":
      return from && to ? `Loan application: ${from} → ${to}` : `Loan application ${to ?? "updated"}`;
    case "property_deal_updated":
      return from && to ? `Property deal: ${from} → ${to}` : `Property deal ${to ?? "updated"}`;
    default:
      return humanizeStatus(event.event);
  }
}

const HIDDEN_LABEL: Record<string, string> = {
  call_notes: "call notes",
  staff_names: "telecaller names",
  deal_amount: "loan and deal amounts",
  client_name: "client names",
};

/** "Your Admin hides call notes and telecaller names." or "". */
export function hiddenFieldsNote(hidden: readonly string[]): string {
  const labels = hidden.map((key) => HIDDEN_LABEL[key]).filter(Boolean);
  if (labels.length === 0) return "";
  const list =
    labels.length === 1 ? labels[0] : `${labels.slice(0, -1).join(", ")} and ${labels[labels.length - 1]}`;
  return `Your Admin hides ${list}.`;
}
