import type { components } from "@contracts/generated/schema";

type Document = components["schemas"]["PayDocument"];

export function receiptNumber(doc: Pick<Document, "kind" | "id" | "receipt_number">) {
  return doc.receipt_number || (doc.kind === "payslip" ? `PAY-${doc.id}` : "");
}

export function issuedTime(value: string | null | undefined) {
  if (!value || Number.isNaN(Date.parse(value))) return "\u2014";
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata",
  }).format(new Date(value)) + " IST";
}
