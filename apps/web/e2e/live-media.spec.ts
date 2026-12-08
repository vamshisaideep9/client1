import { expect, test, type Page } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

const placements = [
  { path: "/", placement: "homepage" },
  { path: "/", placement: "homepage_ad" },
  { path: "/loans", placement: "financial_services" },
  { path: "/real-estate", placement: "properties" },
];

async function installPublicationStream(page: Page) {
    await page.addInitScript(() => {
      class PublicationStream {
        onmessage?: (event: MessageEvent) => void;
        constructor() { window.addEventListener("test-publication", this.update); }
        update = () => this.onmessage?.(new MessageEvent("message", { data: new Date().toISOString() }));
        close() { window.removeEventListener("test-publication", this.update); }
      }
      Object.defineProperty(window, "EventSource", { value: PublicationStream });
    });
}

for (const { path, placement } of placements) {
  test(placement + " opens an empty slot and expires media in the same document", async ({ page }) => {
    let reads = 0;
    let starts = Infinity;
    let ends = Infinity;
    const title = "Publication boundary " + placement;
    await installPublicationStream(page);
    await page.route("**/api/v1/public/banners?*", async route => {
      const match = new URL(route.request().url()).searchParams.get("placement") === placement;
      if (match) reads++;
      const now = Date.now();
      await route.fulfill({ json: { banners: match && now >= starts && now < ends ? [{
        id: "77111111-1111-4111-8111-111111111111", title, subtitle: null, cta_label: "Details",
        deep_link: "/about", image_url: "/banner-templates/homepage/loans.webp",
        ends_at: new Date(ends).toISOString(),
      }] : [] } });
    });
    await page.goto(path);
    await expect(page.locator("main")).toBeVisible();
    await expect.poll(() => reads, { timeout: 30000 }).toBeGreaterThan(0);
    await page.evaluate(() => { document.body.dataset.sameDocument = "yes"; });
    await expect(page.getByText(title, { exact: true }).first()).toHaveCount(0);
    starts = Date.now();
    ends = starts + 3500;
    await page.evaluate(() => window.dispatchEvent(new Event("test-publication")));
    await expect(page.getByText(title, { exact: true }).first()).toBeVisible({ timeout: 1000 });
    // No end event or refresh: the browser must remove already displayed media itself.
    await expect(page.getByText(title, { exact: true })).toHaveCount(0, { timeout: 4500 });
    await expect(page.locator("body")).toHaveAttribute("data-same-document", "yes");
  });
}

for (const line of ["loans", "real_estate"]) {
  test(line + " client sees eligible banners and offers change in place", async ({ page, baseURL }) => {
    await installPublicationStream(page);
    await mockMobileApi(page, "client", line);
    await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
    let reads = 0;
    let end = 0;
    await page.route("**/api/v1/personalization/placements?**", route => {
      reads++;
      const live = Date.now() < end;
      const ends_at = new Date(end).toISOString();
      return route.fulfill({ json: {
        banners: live ? [{ id: "banner", title: "Timed client banner", banner_type: "default", subtitle: null, cta_label: null, deep_link: null, image_url: null, ends_at }] : [],
        offers: live ? [{ id: "offer", title: "Timed client offer", partner_name: "Partner", discount_type: "flat",
          discount_value: "100", image_url: "/banner-templates/dashboard_offer/shopping.webp", description: null, terms_url: null, code: "TEST", redemption_url: "https://example.com", terms_summary: "Terms", ends_at }] : [],
      } });
    });
    await page.goto("/dashboard");
    await expect.poll(() => reads).toBeGreaterThan(0);
    await page.evaluate(() => { document.body.dataset.sameDocument = "yes"; });
    end = Date.now() + 3500;
    await page.evaluate(() => window.dispatchEvent(new Event("test-publication")));
    for (const title of ["Timed client banner", "Timed client offer"]) {
      await expect(page.getByRole("heading", { name: title })).toBeVisible({ timeout: 1000 });
    }
    await expect(page.getByText("Timed client banner")).toHaveCount(0, { timeout: 4500 });
    await expect(page.getByText("Timed client offer")).toHaveCount(0);
    await expect(page.locator("body")).toHaveAttribute("data-same-document", "yes");
  });
}

test("expiring a website placement unmounts its video and preserves the second placement", async ({ page }) => {
  await installPublicationStream(page);
  await page.route("https://www.youtube-nocookie.com/**", route => route.fulfill({ contentType: "text/html", body: "<html></html>" }));
  let end = 0;
  let reads = 0;
  await page.route("**/api/v1/public/website-content/media/page/home", route => {
    reads++;
    const second = { position: 1, label: "Second video", kind: "youtube", source: "abcdefghijk", ends_at: null };
    return route.fulfill({ json: Date.now() < end ? [
      { position: 0, label: "First video", kind: "youtube", source: "abcdefghijk", ends_at: new Date(end).toISOString() },
      second,
    ] : end ? [{ ...second, label: "Updated second video" }] : [] });
  });
  await page.goto("/");
  await expect.poll(() => reads, { timeout: 30000 }).toBeGreaterThan(0);
  end = Date.now() + 4000;
  await page.evaluate(() => window.dispatchEvent(new Event("test-publication")));
  const first = page.locator("figure").filter({ has: page.getByRole("button", { name: /First video/i }) });
  await first.getByRole("button").first().click();
  await expect(page.locator('figure iframe')).toHaveCount(1);
  await expect(page.locator("figure iframe")).toHaveCount(0, { timeout: 5000 });
  await page.getByRole("button", { name: /Second video/i }).click();
  const player = page.locator("figure iframe");
  await player.evaluate(node => { node.dataset.originalPlayer = "yes"; });
  const before = reads;
  await page.evaluate(() => window.dispatchEvent(new Event("test-publication")));
  await expect.poll(() => reads).toBeGreaterThan(before);
  await expect(player).toHaveAttribute("title", "Updated second video");
  await expect(player).toHaveAttribute("data-original-player", "yes");
});
