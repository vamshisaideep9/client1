import { expect, test, type Page } from "@playwright/test";
import type { NotificationType } from "@/lib/notifications";
import { FIXTURE_ID, mockMobileApi } from "./helpers/mobile-fixtures";

test("open feeds and bells follow the same recipient across sessions", async ({ page, browser, baseURL }) => {
  test.setTimeout(120_000);
  const secondContext = await browser.newContext({ baseURL });
  const second = await secondContext.newPage();
  const makeItem = (id: number, title: string, type: NotificationType) => ({
    id: FIXTURE_ID.slice(0, -1) + id, title, type, body: "Workspace update", href: null,
    created_at: "2026-12-09T08:00:00Z", read_at: null as string | null,
  });
  const rows = [makeItem(1, "Update A", "admin_broadcast")];
  const feedReads = new Map<Page, number>();
  let pausePageFeed = false;
  let heldRequests = 0;
  let releaseFirst = () => {};
  let releaseNext = () => {};
  async function signIn(tab: Page) {
    await mockMobileApi(tab, "client");
    await tab.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
    await tab.route("**/api/v1/notifications**", async route => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith("/unread-count")) return route.fulfill({ json: { count: rows.filter(n => !n.read_at).length } });
      if (path.endsWith("/read-all")) {
        for (const row of rows) row.read_at = "2026-12-09T09:00:00Z";
        return route.fulfill({ status: 204 });
      }
      feedReads.set(tab, (feedReads.get(tab) ?? 0) + 1);
      // Capture the server response before the gate so the held GET really is stale.
      const body = JSON.stringify({ notifications: rows });
      if (tab === page && pausePageFeed) {
        heldRequests++;
        await new Promise<void>(resolve => {
          if (heldRequests === 1) releaseFirst = resolve;
          else releaseNext = resolve;
        });
      }
      return route.fulfill({ contentType: "application/json", body });
    });
  }
  try {
    await signIn(page);
    await signIn(second);
    await page.goto("/dashboard/notifications", { waitUntil: "domcontentloaded" });
    const search = page.getByPlaceholder("Title or description");
    await expect(page.getByText("Update A", { exact: true })).toBeVisible({ timeout: 30_000 });
    await search.fill("Update");
    await second.goto("/dashboard/settings", { waitUntil: "domcontentloaded" });
    const secondBell = second.getByRole("button", { name: "Notifications, 1 unread" });
    await expect(secondBell).toBeVisible({ timeout: 30_000 });
    expect(feedReads.get(second) ?? 0).toBe(0);
    await secondBell.click();
    const preview = second.locator('[data-slot="popover-content"]');
    await expect(preview.getByText("Update A", { exact: true })).toBeVisible();

    // Simulate two commits in another session between ticks. The total stays at 1.
    rows[0].read_at = "2026-12-09T08:01:00Z";
    rows.unshift(makeItem(2, "Update B", "loan_status_updated"));
    await expect(page.getByText("Update B", { exact: true })).toBeVisible({ timeout: 20_000 });
    await expect(preview.getByText("Update B", { exact: true })).toBeVisible({ timeout: 20_000 });
    await expect(preview.getByText("Update A", { exact: true })).toHaveCount(0);

    pausePageFeed = true;
    await expect.poll(() => heldRequests, { timeout: 10_000 }).toBe(1);
    await page.getByRole("button", { name: "Mark all as read" }).click();
    await expect(second.getByRole("button", { name: "Notifications", exact: true })).toBeVisible({ timeout: 20_000 });
    await expect(preview.getByText("Update B", { exact: true })).toHaveCount(0);
    expect(heldRequests).toBe(1);
    releaseFirst();
    await expect.poll(() => heldRequests, { timeout: 10_000 }).toBe(2);
    // The old unread response has now completed while the fresh read is still
    // held. Neither the optimistic badge nor the current search can regress.
    await expect(page.getByRole("button", { name: "Notifications", exact: true })).toBeVisible();
    pausePageFeed = false;
    releaseNext();
    await expect(search).toHaveValue("Update");
    await expect(page.getByText("Update B", { exact: true })).toBeVisible();
  } finally {
    pausePageFeed = false;
    releaseFirst();
    releaseNext();
    await secondContext.close();
  }
});

test("a failed foreground check keeps the last feed visible and automatically recovers", async ({ page, baseURL }) => {
  await mockMobileApi(page, "client");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  let failed = true;
  let attempts = 0;
  const notice = {
    id: FIXTURE_ID, title: "Recovered update", type: "admin_broadcast", body: "Example",
    created_at: "2026-12-09T08:00:00Z", read_at: null, href: null,
  };
  await page.route("**/api/v1/notifications/unread-count", route => route.fulfill({ json: { count: 1 } }));
  await page.route("**/api/v1/notifications", route => {
    attempts++;
    return failed
      ? route.fulfill({ status: 503, json: { detail: "Temporarily unavailable" } })
      : route.fulfill({ json: { notifications: [notice] } });
  });
  await page.goto("/dashboard/notifications", { waitUntil: "domcontentloaded" });
  const retry = page.getByRole("main").getByRole("button", { name: "Try again" });
  await expect(retry).toBeVisible({ timeout: 30_000 });
  await retry.focus();
  const firstAttempts = attempts;
  await expect.poll(() => attempts).toBeGreaterThan(firstAttempts);
  await expect(retry).toBeFocused();
  failed = false;
  const item = page.getByText(notice.title, { exact: true });
  await expect(item).toBeVisible({ timeout: 10_000 });
  const successfulAttempts = attempts;
  failed = true;
  await expect.poll(() => attempts).toBeGreaterThan(successfulAttempts);
  await expect(item).toBeVisible();
  await expect(retry).toHaveCount(0);
});
