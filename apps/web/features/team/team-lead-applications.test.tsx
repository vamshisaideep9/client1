import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { TelecallerLoanAppsSection } from "@/features/telecaller/telecaller-loan-apps-section";
import { TelecallerTasksSection } from "@/features/telecaller/telecaller-tasks-section";
import type { TeamLeadDetail } from "@/lib/staff-teams-api";

import { TeamLeadApplications, TeamLeadCallStatus } from "./team-lead-applications";

// Components compiled with the classic JSX runtime expect a global React.
vi.stubGlobal("React", React);

// Fictional people, banks and references only.
const NOW = "2026-12-10T09:30:00Z";
const LEAD = "40000000-0000-4000-8000-000000000001";
const APP = "41000000-0000-4000-8000-000000000001";
const CARD = "42000000-0000-4000-8000-000000000001";
const ASHA = "30000000-0000-4000-8000-000000000001";
const BALA = "30000000-0000-4000-8000-000000000002";

const member = {
  staff_profile_uuid: ASHA,
  first_name: "Asha",
  last_name: "Rao",
  staff_code: "TC-0001",
  status: "active",
  business_line: "loans",
  added_at: NOW,
};

function call(id: string, request: TeamLeadDetail["activities"][number]["request"], caller: string | null, note: string) {
  return {
    id,
    lead_uuid: LEAD,
    disposition: "connected" as const,
    interest_level: "warm" as const,
    notes: note,
    follow_up_at: null,
    created_at: NOW,
    request,
    caller: caller ? { staff_profile_uuid: caller, first_name: caller === ASHA ? "Asha" : "Bala", last_name: "Rao" } : null,
  };
}

const loansLead = {
  lead: {
    id: LEAD,
    lead_ref: "LD-00000101",
    name: "Kiran Kumar",
    mobile: "+919800000001",
    status: "working",
    business_line: "loans",
    created_at: NOW,
    updated_at: NOW,
    requests: [],
    last_call: null,
    hidden_fields: [],
  },
  assigned_to: member,
  notes: [],
  loan_applications: [
    {
      id: APP,
      application_ref: "LN-00000012",
      loan_type_id: "43000000-0000-4000-8000-000000000001",
      loan_type_name: "Home Loan",
      bank_id: null,
      bank_name: "Demo Bank",
      amount_requested: "750000",
      amount_sanctioned: "600000",
      interest_rate: "8.25",
      processing_fee: "5000",
      fee_outcome: "cashback",
      status: "sanctioned",
      status_reason: null,
      opened_at: NOW,
      closed_at: null,
      txns: [
        {
          id: "44000000-0000-4000-8000-000000000002",
          loan_application_uuid: APP,
          bank_name: "Second Quote Bank",
          amount: "600000",
          interest_rate: "8.25",
          txn_date: "2026-12-09",
          created_at: NOW,
        },
        {
          id: "44000000-0000-4000-8000-000000000001",
          loan_application_uuid: APP,
          bank_name: "First Quote Bank",
          amount: "500000",
          interest_rate: "8.5",
          txn_date: "2026-12-07",
          created_at: NOW,
        },
      ],
    },
  ],
  financial_enquiries: [
    {
      id: CARD,
      enquiry_ref: "CC-00000007",
      product_name: "Platinum Card",
      product_category: "credit_card",
      status: "submitted",
      submitted_at: NOW,
    },
  ],
  tasks: [
    {
      id: "45000000-0000-4000-8000-000000000001",
      lead_uuid: LEAD,
      task_type: "document_collection",
      status: "completed",
      notes: "Collect salary slips",
      due_at: null,
      assigned_employee_profile_uuid: null,
      created_at: NOW,
    },
  ],
  activities: [
    call("50000000-0000-4000-8000-000000000003", { kind: "financial_enquiry", id: CARD }, ASHA, "About the card"),
    call("50000000-0000-4000-8000-000000000002", null, BALA, "General follow-up"),
    call("50000000-0000-4000-8000-000000000001", { kind: "loan_application", id: APP }, null, "About the loan"),
  ],
} as unknown as TeamLeadDetail;

const estateLead = {
  ...loansLead,
  lead: { ...loansLead.lead, business_line: "real_estate" },
  loan_applications: [],
  financial_enquiries: [],
  tasks: [],
  property_enquiries: [
    {
      id: "46000000-0000-4000-8000-000000000001",
      property_ref: "PR-1",
      title: "Lakeview Residency",
      locality: "Gachibowli",
      city: "Hyderabad",
      message: "Is parking included?",
      status: "new",
      created_at: NOW,
    },
  ],
  site_visits: [],
  property_deals: [
    {
      id: "47000000-0000-4000-8000-000000000001",
      deal_ref: "RE-00000003",
      property_title: "Lakeview Residency",
      property_location: "Gachibowli, Hyderabad",
      status: "negotiation",
      site_visit_uuid: null,
      opened_at: NOW,
      closed_at: null,
    },
  ],
  activities: [],
} as unknown as TeamLeadDetail;

describe("TeamLeadApplications", () => {
  it("shows every loan application with terms and transactions, and no action", () => {
    const html = renderToStaticMarkup(<TeamLeadApplications lead={loansLead} />);
    expect(html).toContain("Applications");
    expect(html).toContain("LN-00000012");
    expect(html).toContain("Demo Bank");
    expect(html).toContain("Transaction history");
    expect(html).toContain("Second Quote Bank");
    expect(html).toContain("First Quote Bank");
    expect(html).toContain("Approved amount");
    expect(html).toContain("Fee cashback");
    expect(html).toContain("Platinum Card");
    expect(html).toContain("CC-00000007");
    expect(html).toContain("Collect salary slips");
    // Read-only: no control, form or progress section of the Telecaller's page.
    expect(html).not.toContain("<button");
    expect(html).not.toContain("<form");
    expect(html).not.toContain("Add transaction");
    expect(html).not.toContain("Application progress");
    expect(html).not.toContain("Raise field task");
    expect(html).not.toContain("This lead is closed");
    // Dialog title h2 > section h3 > panels h4 > inner h5.
    expect(html).toContain('<h3 id="');
    expect(html).toMatch(/<h4[^>]*>Loan application<\/h4>/);
    expect(html).toMatch(/<h5[^>]*>Transaction history<\/h5>/);
    expect(html).toMatch(/<h5[^>]*>Terms<\/h5>/);
    expect(html).not.toMatch(/<h2/);
  });

  it("shows property enquiries and deals for a Real Estate lead without deal controls", () => {
    const html = renderToStaticMarkup(<TeamLeadApplications lead={estateLead} />);
    expect(html).toContain("RE-00000003");
    expect(html).toContain("Lakeview Residency");
    expect(html).toContain("Is parking included?");
    expect(html).toContain("No field tasks raised yet.");
    expect(html).not.toContain("Loan application");
    expect(html).not.toContain("<button");
    expect(html).not.toContain("Open deal");
  });
});

describe("TeamLeadCallStatus", () => {
  it("lists every call with the request it concerned and who called", () => {
    const html = renderToStaticMarkup(<TeamLeadCallStatus lead={loansLead} />);
    expect(html).toContain("Call status");
    expect(html).toContain("3 calls by your team on this lead, newest first.");
    const order = ["About the card", "General follow-up", "About the loan"].map((note) => html.indexOf(note));
    expect([...order].sort((a, b) => a - b)).toEqual(order);
    expect(html).toContain("Platinum Card");
    expect(html).toContain("Home Loan");
    expect(html).toContain("General");
    expect(html).toContain("By Asha Rao");
    expect(html).toContain("By Bala Rao");
    expect(html).toContain("By someone outside this team");
    expect(html).not.toContain("<button");
  });

  it("says so when no call was logged", () => {
    const html = renderToStaticMarkup(<TeamLeadCallStatus lead={estateLead} />);
    expect(html).toContain("0 calls by your team");
    expect(html).toContain("No calls logged on this lead yet.");
  });
});

describe("Telecaller sections keep their defaults", () => {
  it("still offers transactions, progress and new tasks to the Telecaller", () => {
    const noop = async () => ({ ok: true as const, data: null, status: 200 });
    const loan = renderToStaticMarkup(
      <TelecallerLoanAppsSection
        applications={loansLead.loan_applications ?? []}
        onAddTxn={noop}
        onUpdateApp={noop}
      />,
    );
    expect(loan).toMatch(/<h2[^>]*>Loan application<\/h2>/);
    expect(loan).toContain("Application progress");
    expect(loan).toContain("Add transaction");
    expect(loan).not.toMatch(/>Terms<\/h3>/);
    const tasks = renderToStaticMarkup(<TelecallerTasksSection tasks={[]} onRaiseTask={noop} />);
    expect(tasks).toContain("Raise field task");
  });
});
