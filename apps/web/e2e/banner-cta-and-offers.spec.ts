import { expect, test } from "@playwright/test";

import { FIXTURE_ID, mockMobileApi } from "./helpers/mobile-fixtures";
import type { AuthenticatedPlacement } from "@/lib/personalization-api";

// External and YouTube CTAs need server-rendered public banners. Run against a
// web server whose API_INTERNAL_URL is release-catalogue-server.mjs started
// with --external-cta (see that fixture for the synthetic campaigns).
test.describe("external banner calls to action", () => {
  test.skip(
    process.env.PLAYWRIGHT_EXTERNAL_CTA_FIXTURE !== "1",
    "Requires the opt-in --external-cta server-side catalogue fixture.",
  );

  test("an https CTA opens in a new tab and says so", async ({ page }) => {
    await page.goto("/");
    const hero = page.locator('[aria-roledescription="carousel"]').first();
    const partner = hero.getByRole("link", { name: /Visit the partner/ });
    await expect(partner).toHaveAttribute("href", "https://partner.example/home-loans");
    await expect(partner).toHaveAttribute("target", "_blank");
    await expect(partner).toHaveAttribute("rel", "noopener noreferrer");
    await expect(partner).toHaveAccessibleName("Visit the partner (opens in a new tab)");

    const sponsor = page.getByRole("region", { name: "Sponsored", exact: true });
    const sponsorLink = sponsor.getByRole("link", { name: /Compare plans/ });
    await expect(sponsorLink).toHaveAttribute("href", "https://partner.example/plans");
    await expect(sponsorLink).toHaveAttribute("target", "_blank");

    // The synthetic partner domain does not resolve; serve a stub page so the
    // new tab can be inspected.
    await page.context().route("https://partner.example/**", (route) =>
      route.fulfill({ contentType: "text/html", body: "<title>Partner</title>" }),
    );
    const [popup] = await Promise.all([page.waitForEvent("popup"), sponsorLink.click()]);
    await popup.waitForLoadState();
    expect(popup.url()).toBe("https://partner.example/plans");
    expect(await popup.evaluate(() => window.opener)).toBeNull();
    await popup.close();
    await expect(page).toHaveURL(/\/$/);
  });

  for (const width of [390, 1440]) {
    test(`video fills the slide and advances only on completion at ${width}px`, async ({ page }) => {
      test.setTimeout(90000);
      await page.setViewportSize({ width, height: 850 });
      await page.emulateMedia({ reducedMotion: width === 390 ? "reduce" : "no-preference" });
      // The stub uses the embed origin and the iframe's own WindowProxy. No live provider is needed.
      await page.route("https://www.youtube-nocookie.com/embed/**", route => route.fulfill({
        contentType: "text/html",
        body: `<script>addEventListener("message", e => {
          const m = JSON.parse(e.data);
          if (m.event === "listening") parent.postMessage(JSON.stringify({event:"onReady"}), e.origin);
          if (m.func === "addEventListener") document.body.dataset.ready = "1";
        });</script><body></body>`,
      }));
      await page.route("**/banner-templates/test/video.mp4", route =>
        route.fulfill({ contentType: "video/mp4", path: "e2e/fixtures/banner-playback.mp4" }),
      );
      await page.goto("/");
      const hero = page.getByRole("region", { name: "Highlights", exact: true });
      await hero.getByRole("button", { name: "Go to slide 2" }).click();
      const player = hero.locator('[data-banner-video="youtube"]');
      await expect(player).toBeVisible();
      await expect(hero.getByRole("heading", { name: "Take the video tour" })).toHaveCount(0);
      await expect(player.locator("iframe")).toHaveCount(0);
      const fills = await player.evaluate(el => {
        const box = el.getBoundingClientRect();
        const slide = el.closest('[aria-roledescription="slide"]')!.getBoundingClientRect();
        return Math.abs(box.width - slide.width) <= 1 && Math.abs(box.height - slide.height) <= 1;
      });
      expect(fills).toBe(true);
      await player.getByRole("button", { name: "Play video: Take the video tour" }).click();
      const frame = player.frameLocator("iframe").locator("body");
      await expect(frame).toHaveAttribute("data-ready", "1");
      await page.evaluate(() => window.postMessage(JSON.stringify({event:"onStateChange",info:0}), location.origin));
      await expect(hero.locator("[data-slide-counter]")).toHaveText("2/3");
      await frame.evaluate(() => parent.postMessage(JSON.stringify({event:"onStateChange",info:0}), "*"));
      await expect(hero.locator("[data-slide-counter]")).toHaveText("3/3");
      const upload = hero.locator("video");
      await expect(upload).toHaveJSProperty("loop", false);
      if (width === 390) {
        await expect(upload).toHaveJSProperty("paused", true);
        await hero.getByRole("button", { name: "Play video: Uploaded tour" }).click();
      }
      await page.mouse.move(0, 0);
      await page.evaluate(() => (document.activeElement as HTMLElement)?.blur());
      await expect.poll(() => upload.evaluate(el => (el as HTMLVideoElement).currentTime), { timeout: 15000 }).toBeGreaterThan(5);
      await expect(hero.locator("[data-slide-counter]")).toHaveText("3/3");
      await expect(hero.locator("[data-slide-counter]")).toHaveText("1/3", { timeout: 6000 });
      await upload.dispatchEvent("ended");
      await expect(hero.locator("[data-slide-counter]")).toHaveText("1/3");
    });
  }

  test("a YouTube banner without a destination links to the video", async ({ page }) => {
    await page.goto("/");
    const hero = page.getByRole("region", { name: "Highlights", exact: true });
    await hero.getByRole("button", { name: "Go to slide 2" }).click();
    const watch = hero.getByRole("link", { name: /Watch on YouTube/, includeHidden: true });
    await expect(watch).toHaveAttribute("href", "https://www.youtube.com/watch?v=dQw4w9WgXcQ");
    await expect(watch).toHaveAttribute("target", "_blank");
    await expect(watch).toHaveAttribute("rel", "noopener noreferrer");
  });
});

const TEMPLATE = {
  id: "30000000-0000-4000-8000-000000000001", placement: "homepage", category_key: "general",
  label: "General", version: 1, image_url: "/banner-templates/homepage/general.webp",
  media_asset_id: null, active: true, created_at: "2026-11-16T09:00:00Z",
};

function bannerRow(status: string, title = "Partner campaign") {
  return {
    id: "20000000-0000-4000-8000-000000000001", business_line: "both", placement: "homepage",
    category_key: "general", template_id: TEMPLATE.id, offer_id: null, property_id: null,
    replaces_banner_id: null, banner_type: "default", title, subtitle: null,
    cta_label: "Visit partner", image_key: null, image_url: null, media_asset_id: null,
    youtube_video_id: null, video_media_asset_id: null, video_url: null,
    deep_link: "https://partner.example/offer", audience_rules: { version: 1 }, priority: 0,
    status, created_by_uuid: FIXTURE_ID, approved_by_uuid: null, review_note: null, version: 1,
    removed_by_uuid: null, removal_reason: null, removed_at: null, starts_at: null, ends_at: null,
    created_at: "2026-11-16T09:00:00Z", updated_at: "2026-11-16T09:00:00Z",
  };
}

test("a new banner is submitted for approval only when the author asks", async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await mockMobileApi(page, "sub_admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  const writes: string[] = [];
  await page.route("**/api/v1/banners/templates?**", (route) => route.fulfill({ json: { templates: [TEMPLATE] } }));
  await page.route("**/api/v1/banners", (route) => {
    if (route.request().method() === "POST") {
      writes.push(`create ${route.request().postDataJSON().deep_link}`);
      return route.fulfill({ status: 201, json: bannerRow("draft") });
    }
    return route.fulfill({ json: { banners: [] } });
  });
  await page.route("**/api/v1/banners/*/submit", (route) => {
    writes.push(`submit ${new URL(route.request().url()).pathname}`);
    return route.fulfill({ json: bannerRow("pending_approval") });
  });
  await page.goto("/dashboard/banners", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "New banner" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "Next" }).click();
  await dialog.getByRole("radio", { name: /General/ }).click();
  await dialog.getByRole("button", { name: "Next" }).click();

  // Reaching the last step must not submit anything by itself.
  await expect(dialog.getByRole("button", { name: "Submit for approval" })).toBeVisible();
  await expect(dialog.getByText("Title is required.")).toHaveCount(0);
  expect(writes).toEqual([]);

  await dialog.getByLabel(/^Title/).fill("Partner campaign");
  await dialog.getByLabel("Button label").fill("Visit partner");
  await dialog.getByLabel("Button destination").fill("http://partner.example/offer");
  await dialog.getByRole("button", { name: "Submit for approval" }).click();
  await expect(dialog.getByText("Use a page path like /loans or a full https:// link.")).toBeVisible();
  expect(writes).toEqual([]);

  await dialog.getByLabel("Button destination").fill("https://partner.example/offer");
  await dialog.getByRole("button", { name: "Submit for approval" }).click();
  await expect(page.getByText("Submitted for approval")).toBeVisible();
  expect(writes).toEqual([
    "create https://partner.example/offer",
    "submit /api/v1/banners/20000000-0000-4000-8000-000000000001/submit",
  ]);
});

const offerPlacement: AuthenticatedPlacement = {
  banners: [],
  offers: [
    {
      id: FIXTURE_ID,
      title: "Synthetic horizontal offer",
      partner_name: "Example partner",
      description: "A short description that keeps the card readable at every width.",
      code: "SYNTHETIC10",
      discount_type: "percentage",
      discount_value: "10",
      image_url: "/banner-templates/properties/villas.webp",
      redemption_url: "https://example.com/checkout",
      terms_url: "https://example.com/terms",
      terms_summary: "Synthetic browser fixture.",
    },
  ],
};

for (const { width, horizontal } of [
  { width: 390, horizontal: false },
  { width: 768, horizontal: true },
  { width: 1280, horizontal: true },
]) {
  test(`dashboard offer is ${horizontal ? "a horizontal banner" : "stacked"} at ${width}px`, async ({ page, baseURL }) => {
    await page.setViewportSize({ width, height: 900 });
    await mockMobileApi(page, "agent");
    await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
    await page.route("**/api/v1/personalization/placements?**", (route) =>
      route.fulfill({ json: offerPlacement }),
    );
    await page.goto("/dashboard", { waitUntil: "networkidle" });

    const card = page.locator('[data-layout="offer-banner"]');
    await expect(card).toHaveCount(1);
    const artwork = card.locator("img");
    await expect(artwork).toBeVisible();
    await expect(artwork).toHaveCSS("object-fit", "cover");
    const heading = card.getByRole("heading", { name: "Synthetic horizontal offer" });
    await expect(heading).toBeVisible();

    const image = (await artwork.boundingBox())!;
    const title = (await heading.boundingBox())!;
    if (horizontal) {
      expect(title.x).toBeGreaterThanOrEqual(image.x + image.width - 1);
      expect(Math.abs(title.y - image.y)).toBeLessThan(image.height);
    } else {
      expect(title.y).toBeGreaterThanOrEqual(image.y + image.height - 1);
    }

    // Copy, focus and the new-tab links survive the new layout.
    const copy = card.getByRole("button", { name: "Copy" });
    await copy.focus();
    expect(await copy.evaluate((node) => node.matches(":focus-visible"))).toBe(true);
    await expect(card.getByRole("link", { name: /Use offer/ })).toHaveAttribute("target", "_blank");
    await expect(card.getByRole("link", { name: /Full terms/ })).toHaveAttribute("rel", "noopener noreferrer");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  });
}

// Round 5, item 3: video on the signed-in dashboard banners. Mocked API; the
// MP4 is the same synthetic fixture the public carousel spec plays.
const VIDEO_BANNER_TITLE = "Synthetic dashboard video";
const YOUTUBE_BANNER_TITLE = "Synthetic dashboard YouTube";
const videoPlacement: AuthenticatedPlacement = {
  banners: [
    {
      id: FIXTURE_ID, banner_type: "default", title: VIDEO_BANNER_TITLE,
      subtitle: "Never drawn over the video.", cta_label: "Explore", deep_link: "/dashboard/explore",
      image_url: "/banner-templates/dashboard/loan-progress.webp",
      youtube_video_id: null, video_url: "/banner-templates/test/video.mp4",
    },
    {
      id: "40000000-0000-4000-8000-000000000001", banner_type: "action", title: YOUTUBE_BANNER_TITLE,
      subtitle: null, cta_label: null, deep_link: null, image_url: null,
      youtube_video_id: "dQw4w9WgXcQ", video_url: null,
    },
  ],
  offers: [],
};

for (const { width, reducedMotion } of [
  { width: 390, reducedMotion: true },
  { width: 1280, reducedMotion: false },
]) {
  test(`agent dashboard video banners fill the card and play to the end at ${width}px`, async ({ page, baseURL }) => {
    test.setTimeout(90000);
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ reducedMotion: reducedMotion ? "reduce" : "no-preference" });
    await mockMobileApi(page, "agent");
    await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
    await page.route("**/api/v1/personalization/placements?**", (route) => route.fulfill({ json: videoPlacement }));
    await page.route("**/banner-templates/test/video.mp4", (route) =>
      route.fulfill({ contentType: "video/mp4", path: "e2e/fixtures/banner-playback.mp4" }),
    );
    await page.goto("/dashboard", { waitUntil: "networkidle" });

    const highlights = page.getByRole("region", { name: "Dashboard highlights" });
    const cards = highlights.locator('[data-banner-media="video"]');
    await expect(cards).toHaveCount(2);

    // MP4: full-bleed, no copy over it, never looped.
    const upload = cards.nth(0);
    const video = upload.locator("video");
    await expect(upload).not.toContainText("Never drawn over the video.");
    const fills = await video.evaluate((el) => {
      const box = el.getBoundingClientRect();
      const card = el.closest("article")!.getBoundingClientRect();
      return Math.abs(box.width - card.width) <= 1 && Math.abs(box.height - card.height) <= 1;
    });
    expect(fills).toBe(true);
    await expect(video).toHaveJSProperty("loop", false);
    await expect(video).toHaveJSProperty("muted", true);
    const toggle = upload.getByRole("button", { name: new RegExp(`video: ${VIDEO_BANNER_TITLE}`) });
    if (reducedMotion) {
      // No autoplay: the poster and a play control wait for the viewer.
      await expect(video).toHaveJSProperty("paused", true);
      await expect(toggle).toHaveAccessibleName(`Play video: ${VIDEO_BANNER_TITLE}`);
      await toggle.focus();
      await page.keyboard.press("Enter");
    }
    await expect.poll(() => video.evaluate((el) => (el as HTMLVideoElement).currentTime), { timeout: 15000 }).toBeGreaterThan(0);
    // Pausable from the keyboard, then resumed.
    await toggle.focus();
    await page.keyboard.press("Enter");
    await expect(video).toHaveJSProperty("paused", true);
    await page.keyboard.press("Enter");
    // Plays through to its end and stops there (no loop, no restart).
    await expect.poll(() => video.evaluate((el) => (el as HTMLVideoElement).ended), { timeout: 30000 }).toBe(true);
    await expect(toggle).toHaveAccessibleName(`Play video: ${VIDEO_BANNER_TITLE}`);
    await expect(upload.getByRole("link", { name: "Explore", includeHidden: true })).toHaveAttribute("href", "/dashboard/explore");

    // YouTube: nothing is requested from YouTube until the viewer presses play.
    const youtube = cards.nth(1);
    await expect(youtube.locator('[data-banner-video="youtube"]')).toBeVisible();
    await expect(youtube.locator("iframe")).toHaveCount(0);
    await expect(youtube.getByRole("button", { name: `Play video: ${YOUTUBE_BANNER_TITLE}` })).toBeVisible();
    await expect(youtube.getByRole("link", { name: /Watch on YouTube/, includeHidden: true })).toHaveAttribute(
      "href", "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    );
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  });
}

test("a dashboard banner offers the video fields and previews a YouTube video", async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await mockMobileApi(page, "sub_admin");
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await page.route("**/api/v1/banners/templates?**", (route) => route.fulfill({ json: { templates: [] } }));
  await page.route("**/api/v1/banners", (route) => route.fulfill({ json: { banners: [] } }));
  await page.goto("/dashboard/banners", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "New banner" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("radio", { name: /Signed-in dashboard/ }).click();
  await dialog.getByRole("button", { name: "Next" }).click();

  const video = dialog.getByRole("region", { name: "Video (optional)" });
  await expect(video).toContainText("up to 60 seconds");
  await expect(video.getByText("Uploaded video")).toBeVisible();
  await video.getByLabel("YouTube link").fill("https://youtu.be/dQw4w9WgXcQ");
  await expect(video.getByText("Using the YouTube link.")).toBeVisible();
  await expect(dialog.locator('[data-banner-video="youtube"]')).toBeVisible();
});
