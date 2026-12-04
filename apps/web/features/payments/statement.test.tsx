import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import {
  STATEMENT_PRINT_CSS,
  StatementDocument,
  statementDay,
  statementFilename,
  statementPath,
  type EarningsStatement,
} from "./statement";

// Fictional statement only: no real names, codes or references.
const doc: EarningsStatement = {
  recipient_id: "00000000-0000-4000-8000-000000000010",
  recipient: "Demo Agent",
  role: "agent",
  code: "AG-DEMO/01",
  business_line: "real_estate",
  lines: ["real_estate"],
  period: "month",
  start: "2026-11-01",
  end: "2026-11-30",
  label: "November 2026",
  generated_at: "2026-12-04T06:00:00Z",
  earnings: [
    {
      category: "commission",
      label: "Commission",
      subtotal_paise: 15_000_500,
      rows: [
        {
          payout_id: "p1",
          paid_on: "2026-11-03",
          category: "commission",
          description: "Commission",
          references: ["LD-00000012 · RE-00000034"],
          receipt_reference: "pout_test_demo",
          gross_paise: 10_000_000,
          tds_bps: 1_000,
          tds_paise: 1_000_000,
          gst_bps: 200,
          gst_paise: 200_000,
          net_paise: 8_800_000,
        },
        {
          payout_id: "p2",
          paid_on: "2026-11-09",
          category: "commission",
          description: "Commission",
          references: [],
          receipt_reference: "pout_test_demo2",
          gross_paise: 5_000_500,
          tds_bps: 0,
          tds_paise: 0,
          gst_bps: 0,
          gst_paise: 0,
          net_paise: 5_000_500,
        },
      ],
    },
    { category: "contest_reward", label: "Special contest prize", subtotal_paise: 0, rows: [] },
  ],
  deductions: [
    { key: "tds", label: "TDS (10%)", bps: 1_000, paise: 1_000_000 },
    { key: "gst", label: "GST (2%)", bps: 200, paise: 200_000 },
  ],
  total_earnings_paise: 15_000_500,
  total_tds_paise: 1_000_000,
  total_gst_paise: 200_000,
  total_deductions_paise: 1_200_000,
  net_paid_paise: 13_800_500,
};

describe("earnings statement", () => {
  it("puts earnings beside deductions with totals and the net in words", () => {
    const html = renderToStaticMarkup(<StatementDocument doc={doc} />);
    expect(html).toContain('aria-label="Earnings statement November 2026"');
    expect(html).toContain("pay-document");
    expect(html).toContain("md:grid-cols-2");
    expect(html).toContain("EARNINGS STATEMENT");
    expect(html).toContain("Real Estate");
    expect(html).toContain("01 Nov 2026 – 30 Nov 2026");
    // Each payout is a row; one without references shows what it was.
    expect(html).toContain("LD-00000012 · RE-00000034");
    expect(html).toContain("03 Nov 2026");
    expect(html).toContain("1,00,000.00");
    expect(html).toContain("SPECIAL CONTEST PRIZE");
    expect(html).toContain("None");
    expect(html).toContain("Total Earnings (A)");
    expect(html).toContain("1,50,005.00");
    expect(html).toContain("TDS (10%)");
    expect(html).toContain("GST (2%)");
    expect(html).toContain("12,000.00");
    expect(html).toContain("Net Paid (A − B)");
    expect(html).toContain("1,38,005.00");
    expect(html).toContain("Rupees One Lakh Thirty Eight Thousand and Five Only");
    expect(html).not.toContain("No payments were settled");
  });

  it("says when nothing was paid", () => {
    const empty = {
      ...doc,
      earnings: doc.earnings.map((group) => ({ ...group, rows: [], subtotal_paise: 0 })),
    };
    const html = renderToStaticMarkup(<StatementDocument doc={empty} />);
    expect(html).toContain("No payments were settled in this period.");
  });

  it("builds the API paths and the CSV name the API sends", () => {
    expect(statementPath({ kind: "me" }, "month", "2026-11-01", undefined)).toBe(
      "/me/statement?period=month&start=2026-11-01",
    );
    expect(statementPath({ kind: "me" }, "year", "2026-04-01", "loans", true)).toBe(
      "/me/statement/export?period=year&start=2026-04-01&line=loans",
    );
    expect(
      statementPath({ kind: "person", userId: "abc", line: "real_estate" }, "week", "2026-11-30", "loans"),
    ).toBe("/statements/abc?period=week&start=2026-11-30&line=real_estate");
    expect(statementFilename(doc)).toBe(
      "dhanadhara-earnings-statement-AG-DEMO01-real-estate-month-2026-11-01.csv",
    );
    expect(statementDay("2026-04-01")).toBe("01 Apr 2026");
  });

  it("prints only the statement, without the rest of the page", () => {
    expect(STATEMENT_PRINT_CSS).toContain("size:A4 portrait");
    expect(STATEMENT_PRINT_CSS).toContain(
      "body *:not(:has(.pay-document)):not(.pay-document):not(.pay-document *){display:none!important}",
    );
  });
});
