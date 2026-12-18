import type { components } from "@contracts/generated/schema";
import type { ApiValidationIssue } from "@/lib/api/client";

type Schema = components["schemas"];
export type Intake = Schema["LoanInformation-Input"];
export type Disbursement = Schema["Disbursement-Input"];
export type Details = Schema["LoanDetailsRead"];
export type Update = Schema["LoanApplicationProgressUpdate"];

export const rupees = (amount: number) => (amount / 100).toFixed(2);

/** S11 disbursement types, as Telecallers enter them and Agents read them. */
export const DISBURSEMENT_KIND_LABEL: Record<Disbursement["kind"], string> = {
  fresh: "New loan",
  bt: "Balance transfer",
  bt_fresh: "Balance transfer and fresh funds",
};

export const CHEQUE_STATUS_LABEL: Record<NonNullable<Disbursement["bt_cheque"]>, string> = {
  deposited: "Deposited",
  returned: "Returned",
};

function paise(value: string | number | undefined) {
  const text = String(value ?? "");
  if (!/^\d{1,12}(?:\.\d{0,2})?$/.test(text)) return 0;
  const [whole, fraction = ""] = text.split(".");
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}

export function disbursedTotal(rows: Disbursement[]) {
  return rupees(
    rows.reduce((sum, row) => sum + paise(row.bt_amount) + paise(row.direct_amount), 0),
  );
}

export function debtTotals(rows: Intake["debts"]) {
  return {
    emi: rupees(rows.reduce((sum, row) => sum + paise(row.emi), 0)),
    outstanding: rupees(rows.reduce((sum, row) => sum + paise(row.outstanding), 0)),
  };
}

export function hasReturn(rows: Disbursement[]) {
  return rows.some((row) => row.bt_cheque === "returned" || row.direct_cheque === "returned");
}

export function loanIssues(issues: ApiValidationIssue[] | undefined) {
  const errors: Record<string, string> = {};
  for (const issue of issues ?? []) {
    // FastAPI includes the selected union variant in the validation location.
    const name = issue.field
      .replace(/^(information\.employment)\.(salaried|self_employed)(?=\.|$)/, "$1")
      .replace(/^(information\.debts\.\d+)\.(pl|bl|hl|lap|el|cc|vehicle|other)(?=\.|$)/, "$1");
    errors[name] ??= issue.message;
  }
  return errors;
}
