import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { RelationshipManagerLine } from "@/features/dashboard/client-relationship-manager";
import {
  clientRecordSummary,
  recordStatusText,
  type RelationshipClient,
  type RelationshipClientRecord,
} from "@/lib/client-relationships";

import { ClientRecordsTable, RelationshipClientCards, clientDisplayName } from "./relationship-clients";

vi.mock("nuqs", () => ({
  parseAsString: { withOptions: () => ({}) },
  useQueryState: () => [null, () => Promise.resolve()],
}));
vi.mock("@/features/dashboard/me-provider", () => ({ useMe: () => ({ me: null }) }));

const client: RelationshipClient = {
  id: "c0000000-0000-4000-8000-000000000001",
  name: "Meera Client",
  customer_code: "DL-000123",
  mobile: "+919876543210",
  business_line: "loans",
  lead_count: 1,
  application_count: 2,
  deal_count: 0,
  enquiry_count: 0,
  latest_kind: "loan_application",
  latest_status: "under_review",
  latest_at: "2026-12-01T09:00:00Z",
  assigned_at: "2026-11-30T09:00:00Z",
};

const records: RelationshipClientRecord[] = [
  {
    kind: "loan_application",
    id: "a0000000-0000-4000-8000-000000000001",
    ref: "LN-00000042",
    business_line: "loans",
    status: "under_review",
    product_label: "Home Loan",
    created_at: "2026-11-30T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
  },
  {
    kind: "referral",
    id: "a0000000-0000-4000-8000-000000000002",
    ref: null,
    business_line: "loans",
    status: "pending",
    product_label: null,
    created_at: "2026-11-29T09:00:00Z",
    updated_at: null,
  },
];

describe("relationship clients", () => {
  it("summarises counts and humanises statuses", () => {
    expect(clientRecordSummary(client)).toBe("1 lead · 2 applications");
    expect(clientRecordSummary({ ...client, lead_count: 0, application_count: 0 })).toBe("No records yet");
    expect(recordStatusText("under_review")).toBe("Under review");
    expect(recordStatusText(null)).toBe("-");
    expect(clientDisplayName({ name: null, customer_code: "DL-1" })).toBe("DL-1");
  });

  it("lists assigned clients with code, department and mobile", () => {
    const markup = renderToStaticMarkup(
      <RelationshipClientCards clients={[client]} selectedId={client.id} empty="None" onSelect={() => undefined} />,
    );
    expect(markup).toContain("Meera Client · DL-000123");
    expect(markup).toContain("Loans");
    expect(markup).toContain("+91 98765 43210");
    expect(markup).toContain("Latest: Under review");
    expect(markup).toContain('aria-pressed="true"');
    expect(renderToStaticMarkup(
      <RelationshipClientCards clients={[]} empty="No Clients are assigned to you." onSelect={() => undefined} />,
    )).toContain("No Clients are assigned to you.");
  });

  it("shows read-only records with references and no write controls", () => {
    const markup = renderToStaticMarkup(<ClientRecordsTable name="Meera Client" records={records} />);
    expect(markup).toContain('aria-label="Records for Meera Client"');
    expect(markup).toContain("LN-00000042");
    expect(markup).toContain("Loan application");
    expect(markup).toContain("Home Loan");
    expect(markup).toContain("Referral");
    expect(markup).not.toMatch(/<(button|input|textarea|select)\b/);
    expect(renderToStaticMarkup(<ClientRecordsTable name="x" records={[]} />)).toContain("no records yet");
  });

  it("shows a Client their Relationship Manager's name and staff code only", () => {
    const markup = renderToStaticMarkup(
      <RelationshipManagerLine manager={{ business_line: "loans", name: "Riya Manager", staff_code: "SUB-0001" }} />,
    );
    expect(markup).toContain("Riya Manager");
    expect(markup).toContain("Staff code SUB-0001");
    expect(renderToStaticMarkup(
      <RelationshipManagerLine manager={{ business_line: "loans", name: null, staff_code: "SUB-0002" }} />,
    )).toContain("SUB-0002");
  });
});
