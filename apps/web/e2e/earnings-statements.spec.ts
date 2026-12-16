import { expect, test, type Page, type Route } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// Round 4 slice 10: weekly, monthly and financial-year earnings statements and a
// per-person GST rate. Fictional fixtures only: no real names, codes or references.
test.use({ contextOptions: { reducedMotion: "reduce" } });
test.setTimeout(120_000);

const PERSON_ID = "00000000-0000-4000-8000-000000000110";

const LABELS: Record<string, string> = { week: "Demo week", month: "Demo month", year: "Demo year" };

function statement(params: URLSearchParams, role: "agent" | "client") {
  const period = params.get("period") ?? "month";
  const start = params.get("start") ?? "2026-11-01";
  const agent = role === "agent";
  const gross = agent ? 10_000_000 : 50_000;
  const tds = agent ? 1_000_000 : 5_000;
  const gst = agent ? 200_000 : 0;
  const primary = agent ? "commission" : "referral_bonus";
  return {
    recipient_id: PERSON_ID,
    recipient: agent ? "Demo Agent" : "Demo Client",
    role,
    code: agent ? "AG-DEMO-01" : "CL-DEMO-01",
    business_line: params.get("line") ?? "loans",
    lines: ["loans"],
    period,
    start,
    end: start,
    label: LABELS[period],
    generated_at: "2026-12-04T06:00:00Z",
    earnings: [
      {
        category: primary,
        label: agent ? "Commission" : "Referral rewards",
        subtotal_paise: gross,
        rows: [
          {
            payout_id: "00000000-0000-4000-8000-000000000111",
            paid_on: start,
            category: primary,
            description: agent ? "Commission" : "Referral reward",
            references: [agent ? "LD-00000012 · LN-00000034" : "Referral ***1234"],
            receipt_reference: "pout_test_demo",
            gross_paise: gross,
            tds_bps: 1_000,
            tds_paise: tds,
            gst_bps: agent ? 200 : 0,
            gst_paise: gst,
            net_paise: gross - tds - gst,
          },
        ],
      },
      { category: "contest_reward", label: "Special contest prize", subtotal_paise: 0, rows: [] },
    ],
    deductions: [
      { key: "tds", label: "TDS (10%)", bps: 1_000, paise: tds },
      agent
        ? { key: "gst", label: "GST (2%)", bps: 200, paise: gst }
        : { key: "gst", label: "GST", bps: null, paise: 0 },
    ],
    total_earnings_paise: gross,
    total_tds_paise: tds,
    total_gst_paise: gst,
    total_deductions_paise: tds + gst,
    net_paid_paise: gross - tds - gst,
  };
}

/** Answers statement reads and CSV exports, recording every request URL. */
async function routeStatements(page: Page, role: "agent" | "client", prefix: string) {
  const seen: URL[] = [];
  await page.route(
    (url) => url.pathname.startsWith(prefix),
    (route: Route) => {
      const url = new URL(route.request().url());
      seen.push(url);
      if (url.pathname.endsWith("/export")) {
        return route.fulfill({
          status: 200,
          headers: {
            "content-type": "text/csv; charset=utf-8",
            "content-disposition": 'attachment; filename="dhanadhara-earnings-statement.csv"',
            "cache-control": "private, no-store",
          },
          body: "\ufeffEarnings statement\r\nNet paid,880.00\r\n",
        });
      }
      return route.fulfill({ json: statement(url.searchParams, role) });
    },
  );
  return seen;
}

test("an Agent reads a monthly statement, switches to the year, downloads the CSV and prints", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "agent");
  await page.addInitScript(() => {
    (window as unknown as { printed: number }).printed = 0;
    window.print = () => {
      (window as unknown as { printed: number }).printed += 1;
    };
  });
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.route("**/api/v1/agent/earnings", (route) =>
    route.fulfill({
      json: {
        rows: [],
        totals: {
          pending_amount_paise: 0,
          paid_amount_paise: 10_000_000,
          total_amount_paise: 10_000_000,
          last_month_paid_amount_paise: 0,
          last_month_start: "2026-11-01",
          last_month_end: "2026-11-30",
        },
        hidden_fields: [],
      },
    }),
  );
  const seen = await routeStatements(page, "agent", "/api/v1/finance/me/statement");
  await page.goto("/dashboard/earnings", { waitUntil: "domcontentloaded" });

  const panel = page.getByRole("region", { name: "Earnings statement" });
  const doc = panel.getByRole("article", { name: "Earnings statement Demo month" });
  await expect(doc).toBeVisible();
  expect(seen[0].searchParams.get("period")).toBe("month");
  expect(seen[0].searchParams.get("start")).toMatch(/^\d{4}-\d{2}-01$/);
  await expect(doc.getByRole("rowheader", { name: "LD-00000012 · LN-00000034" })).toBeVisible();
  await expect(doc.getByRole("rowheader", { name: "TDS (10%)" })).toBeVisible();
  await expect(doc.getByRole("rowheader", { name: "GST (2%)" })).toBeVisible();
  await expect(doc.getByText("88,000.00")).toBeVisible();
  await expect(doc.getByText("Rupees Eighty Eight Thousand Only")).toBeVisible();
  await expect(panel.getByRole("button", { name: "Next month" })).toBeDisabled();

  await panel.getByRole("button", { name: "Year", exact: true }).click();
  await expect(panel.getByRole("article", { name: "Earnings statement Demo year" })).toBeVisible();
  await expect(panel.getByText(/^FY \d{4}-\d{2}$/)).toBeVisible();
  const year = seen.at(-1)!;
  expect(year.searchParams.get("period")).toBe("year");
  expect(year.searchParams.get("start")).toMatch(/^\d{4}-04-01$/);

  const download = page.waitForEvent("download");
  await panel.getByRole("button", { name: "Download CSV" }).click();
  expect((await download).suggestedFilename()).toBe(
    `dhanadhara-earnings-statement-AG-DEMO-01-loans-year-${year.searchParams.get("start")}.csv`,
  );
  const exported = seen.at(-1)!;
  expect(exported.pathname).toBe("/api/v1/finance/me/statement/export");
  expect(exported.searchParams.get("period")).toBe("year");
  expect(exported.searchParams.get("start")).toBe(year.searchParams.get("start"));
  await expect(panel.getByRole("status")).toHaveText("Statement CSV downloaded.");

  await panel.getByRole("button", { name: "Print or save PDF" }).click();
  expect(await page.evaluate(() => (window as unknown as { printed: number }).printed)).toBe(1);
  await page.emulateMedia({ media: "print" });
  await expect(page.getByRole("article", { name: "Earnings statement Demo year" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Download CSV" })).toBeHidden();
  await expect(page.getByText("No commissions recorded yet")).toBeHidden();
});

test("a Client sees referral rewards on the Referrals page", async ({ page, baseURL }) => {
  await mockMobileApi(page, "client");
  await page.route(
    (url) => url.pathname === "/api/v1/referrals/me",
    (route) =>
      route.fulfill({
        json: {
          code: "AB12CD34",
          eligible: false,
          ineligible_reason: null,
          stats: {
            total: 0,
            pending: 0,
            converted: 0,
            accrued: 0,
            paid: 1,
            void: 0,
            accrued_amount_paise: 0,
            paid_amount_paise: 50_000,
          },
        },
      }),
  );
  await page.route(
    (url) => url.pathname === "/api/v1/referrals",
    (route) => route.fulfill({ json: { referrals: [] } }),
  );
  const seen = await routeStatements(page, "client", "/api/v1/finance/me/statement");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/dashboard/referrals", { waitUntil: "domcontentloaded" });

  const doc = page.getByRole("article", { name: "Earnings statement Demo month" });
  await expect(doc).toBeVisible();
  expect(seen[0].pathname).toBe("/api/v1/finance/me/statement");
  await expect(doc.getByText("REFERRAL REWARDS")).toBeVisible();
  await expect(doc.getByRole("rowheader", { name: "Referral ***1234" })).toBeVisible();
  await expect(doc.getByText("CL-DEMO-01")).toBeVisible();
  await expect(doc.getByText("Rupees Four Hundred and Fifty Only")).toBeVisible();
  await expect(doc.getByText(/LD-\d/)).toHaveCount(0);
  // Earnings sit above deductions on a phone without horizontal scrolling.
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("Finance sets a person's GST rate and reads their statement", async ({ page, baseURL }) => {
  await mockMobileApi(page, "admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const saved: { path: string; query: string; body: unknown }[] = [];
  await page.route("**/api/v1/finance/**", (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname.startsWith("/api/v1/finance/gst/")) {
      saved.push({ path: url.pathname, query: url.search, body: request.postDataJSON() });
      return route.fulfill({ status: 204, body: "" });
    }
    if (url.pathname.endsWith("/tds")) {
      return route.fulfill({
        json: {
          rates: ["commission", "cashback", "referral_bonus", "contest_reward"].map((c) => ({
            category: c,
            rate_bps: 0,
          })),
          overrides: [],
          gst_rates: saved.length
            ? [
                {
                  user_id: PERSON_ID,
                  name: "Demo Agent",
                  rate_bps: 200,
                  note: "GST registered",
                  updated_at: "2026-12-04T06:00:00Z",
                },
              ]
            : [],
        },
      });
    }
    if (url.pathname.endsWith("/beneficiaries")) {
      return route.fulfill({
        json: [
          {
            id: PERSON_ID,
            name: "Demo Agent",
            hint: "de****@upi",
            method: "vpa",
            verified: true,
            version: "00000000-0000-4000-8000-000000000112",
          },
        ],
      });
    }
    if (url.pathname.endsWith("/statements/people")) {
      return route.fulfill({
        json: [{ id: PERSON_ID, name: "Demo Agent", role: "agent", code: "AG-DEMO-01" }],
      });
    }
    return route.fulfill({ json: [] });
  });
  const seen = await routeStatements(page, "agent", `/api/v1/finance/statements/${PERSON_ID}`);
  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });

  await page.getByRole("button", { name: "Payment settings" }).click();
  const gst = page
    .getByRole("region", { name: "TDS for Agents and Clients" })
    .getByRole("region", { name: "Per-person GST" });
  await expect(gst.getByText("No one has a GST rate.")).toBeVisible();
  await gst.getByLabel("Agent or Client").selectOption(PERSON_ID);
  await gst.getByLabel("GST (%)").fill("2");
  await gst.getByLabel("Reason").fill("GST registered");
  await gst.getByRole("button", { name: "Save GST rate" }).click();
  await expect(page.getByText("GST rate saved.")).toBeVisible();
  expect(saved).toEqual([
    {
      path: `/api/v1/finance/gst/${PERSON_ID}`,
      query: "?line=loans",
      body: { rate_bps: 200, note: "GST registered" },
    },
  ]);
  await expect(gst.getByText("Demo Agent · GST 2% · GST registered")).toBeVisible();

  await page.getByRole("button", { name: "Back to payments" }).click();
  await page.getByRole("button", { name: "Earnings statements" }).click();
  await page.getByLabel("Agent or Client").selectOption(PERSON_ID);
  await expect(page.getByRole("article", { name: "Earnings statement Demo month" })).toBeVisible();
  expect(seen[0].pathname).toBe(`/api/v1/finance/statements/${PERSON_ID}`);
  expect(seen[0].searchParams.get("line")).toBe("loans");
});
