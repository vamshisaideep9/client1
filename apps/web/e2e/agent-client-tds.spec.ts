import { expect, test } from "@playwright/test";
import { mockMobileApi } from "./helpers/mobile-fixtures";

// Fictional fixtures only (CS-034): Agent and Client payments pay the Net Income.
test.setTimeout(120_000);

test("an Agent receipt shows Gross Income, TDS and Net Income in words", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "agent");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const receipt = {
    id: "00000000-0000-4000-8000-000000000034",
    demo: true,
    kind: "receipt",
    title: "Payment receipt",
    recipient: "Demo Agent",
    department: "loans",
    category: "commission",
    amount_paise: 9_000_000,
    status: "paid",
    issued_at: "2026-11-20T09:00:00Z",
    reference: "pout_sim_demo",
    method: "vpa",
    destination: "de****@upi",
    payment_mode: "UPI",
    bank_account: "de****@upi",
    gross_paise: 10_000_000,
    deductions_paise: 1_000_000,
    tds_bps: 1_000,
    earning_lines: [{ key: "gross", label: "Gross Income", paid: 10_000_000 }],
    deduction_lines: [{ key: "tds", label: "TDS (10%)", paid: 1_000_000 }],
  };
  await page.route("**/api/v1/finance/me/**", (route) =>
    route.fulfill({
      json: new URL(route.request().url()).pathname.endsWith("/documents") ? [receipt] : [],
    }),
  );
  await page.goto("/dashboard/my-pay", { waitUntil: "domcontentloaded" });
  await expect(page.getByText(/Payment receipt · Net Income ₹90,000/)).toBeVisible();
  await page.getByRole("button", { name: "View receipt" }).click();
  const doc = page.getByRole("article", { name: /Payment receipt/ });
  await expect(doc.getByRole("heading", { name: /RECEIPT/ })).toBeVisible();
  await expect(doc.getByRole("rowheader", { name: "Gross Income (A)" })).toBeVisible();
  await expect(doc.getByRole("rowheader", { name: "TDS (10%)" })).toBeVisible();
  await expect(doc.getByText("90,000.00")).toBeVisible();
  await expect(doc.getByText("Ninety Thousand Rupees only")).toBeVisible();
});

test("Finance sets a department TDS rate and sees Net Income in a bulk run", async ({
  page,
  baseURL,
}) => {
  await mockMobileApi(page, "admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const saved: unknown[] = [];
  const run = {
    id: "run-bulk",
    month: "2026-11-01",
    category: "commission",
    business_line: "loans",
    supplemental: false,
    owner_name: "Demo Admin",
    owner_id: "admin",
    mine: false,
    state: "submitted",
    version: 3,
    count: 1,
    total_paise: 90_000,
    updated_at: "2026-11-20T09:00:00Z",
  };
  await page.route("**/api/v1/finance/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path.includes("/tds/rates/")) {
      saved.push({ path, body: request.postDataJSON() });
      return route.fulfill({ status: 204, body: "" });
    }
    if (path.endsWith("/tds")) {
      return route.fulfill({
        json: {
          rates: ["commission", "cashback", "referral_bonus", "contest_reward"].map((c) => ({
            category: c,
            rate_bps: 0,
          })),
          overrides: [],
        },
      });
    }
    if (path.endsWith("/runs/run-bulk")) {
      return route.fulfill({
        json: {
          run,
          demo: true,
          items: [
            {
              key: "commission:demo",
              recipient_id: "agent",
              name: "Demo Agent",
              amount_paise: 90_000,
              gross_paise: 100_000,
              tds_bps: 1_000,
              deductions: { tds: 10_000 },
              destination: "de****@upi",
            },
          ],
          history: [],
        },
      });
    }
    if (path.endsWith("/runs")) return route.fulfill({ json: [run] });
    return route.fulfill({ json: [] });
  });
  await page.goto("/dashboard/payment-runs", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Payment setup", exact: true }).click();
  const panel = page.getByRole("region", { name: "TDS for Agents and Clients" });
  await panel.getByLabel("Agent commission TDS (%)").fill("10");
  await panel.getByRole("button", { name: "Save rate" }).first().click();
  await expect(panel.getByRole("status")).toContainText("Agent commission TDS saved");
  expect(saved).toEqual([
    { path: "/api/v1/finance/tds/rates/commission", body: { rate_bps: 1_000 } },
  ]);
  await page.getByRole("button", { name: "Bulk payments", exact: true }).click();
  await page.getByRole("button", { name: "View run" }).click();
  const row = page.getByRole("listitem").filter({ hasText: "Demo Agent" });
  await expect(row.getByText("Net Income ₹900")).toBeVisible();
  await expect(row.getByText("Gross Income")).toBeVisible();
  await expect(row.getByText("TDS (10%)")).toBeVisible();
});
