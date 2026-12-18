import { expect, test, type Page, type Route } from "@playwright/test";

import { mockMobileApi } from "./helpers/mobile-fixtures";

// Round 5, items 2 and 3: team banners. Fictional fixtures only; every API
// call is mocked and no request reaches a live account, storage or backend.
// A Team Manager sends a banner for approval, their supervising Additional
// Admin approves it, and a Telecaller in the team sees it in the dashboard
// carousel, where a video slide waits for its `ended` event.
test.setTimeout(120_000);

const NOW = Date.now();
const iso = (offsetMs: number) => new Date(NOW + offsetMs).toISOString();
const HOUR = 3_600_000;
const BANNER_ID = "20000000-0000-4000-8000-000000000301";
const VIDEO_BANNER_ID = "20000000-0000-4000-8000-000000000302";
const MEDIA_ID = "30000000-0000-4000-8000-000000000301";
const TEAM = { id: "40000000-0000-4000-8000-000000000301", name: "North desk" };
const STORAGE = "http://localhost:9000";
const IMAGE_URL = `${STORAGE}/private/team-banners/a/image.webp?X-Amz-Signature=fixture`;
const VIDEO_URL = `${STORAGE}/private/team-banners/b/video.mp4?X-Amz-Signature=fixture`;

const pending = {
  id: BANNER_ID,
  creator_kind: "team_manager",
  business_line: "loans",
  audience_roles: null,
  teams: [TEAM],
  title: "Quarter close push",
  body: "Finish your follow-ups by Friday.",
  cta_path: "/dashboard/leads",
  cta_label: "Open leads",
  media_kind: "image",
  image_media_id: MEDIA_ID,
  video_media_id: null,
  media_url: IMAGE_URL,
  youtube_video_id: null,
  starts_at: iso(-HOUR),
  ends_at: iso(7 * 24 * HOUR),
  status: "pending_approval",
  auto_approved: false,
  decision_note: null,
  decided_at: null,
  withdrawn_at: null,
  version: 1,
  created_at: iso(-2 * HOUR),
  updated_at: iso(-2 * HOUR),
  media_expires_in: 300,
};

const feedImage = {
  id: BANNER_ID,
  title: pending.title,
  body: pending.body,
  cta_path: pending.cta_path,
  cta_label: pending.cta_label,
  media_kind: "image",
  media_url: IMAGE_URL,
  youtube_video_id: null,
  starts_at: pending.starts_at,
  ends_at: pending.ends_at,
};

const feedVideo = {
  ...feedImage,
  id: VIDEO_BANNER_ID,
  title: "Branch walkthrough",
  body: null,
  cta_path: null,
  cta_label: null,
  media_kind: "video",
  media_url: VIDEO_URL,
};

async function serveStorage(page: Page) {
  await page.route(`${STORAGE}/**`, (route: Route) => {
    const url = route.request().url();
    if (route.request().method() === "POST") return route.fulfill({ status: 204, body: "" });
    if (url.includes("video.mp4")) return route.fulfill({ contentType: "video/mp4", path: "e2e/fixtures/banner-playback.mp4" });
    return route.fulfill({ contentType: "image/webp", path: "public/banner-templates/homepage/general.webp" });
  });
}

async function signIn(page: Page, baseURL: string | undefined, role: Parameters<typeof mockMobileApi>[1], grants?: Parameters<typeof mockMobileApi>[3]) {
  await mockMobileApi(page, role, "loans", grants);
  await page.context().addCookies([{ name: "session_hint", value: "1", url: baseURL! }]);
  await serveStorage(page);
}

test("a Team Manager sends a banner for approval", async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await signIn(page, baseURL, "sub_admin");
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ json: {
    first_name: "Manager", last_name: "Demo", email: "manager@example.test", email_verified: true, profiles: [],
    sub_admin_access: { status: "active", version: 1, grants: [
      { assignment: "team_manager", business_line: "loans", actions: ["view", "edit", "review"] },
    ] },
  } }));
  const created: Record<string, unknown>[] = [];
  const mine: unknown[] = [];
  await page.route("**/api/v1/team-banners**", (route) => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    if (path.endsWith("/options")) {
      return route.fulfill({ json: { kinds: [{ kind: "team_manager", lines: ["loans"], teams: [TEAM], audience_roles: [] }], can_review: false } });
    }
    if (path.endsWith("/media/upload-url")) {
      return route.fulfill({ json: { media_id: MEDIA_ID, upload_url: `${STORAGE}/bucket`, fields: { key: "staging/x" }, max_bytes: 5 * 1024 * 1024, expires_in: 300 } });
    }
    if (path.endsWith("/media")) {
      return route.fulfill({ status: 201, json: {
        id: MEDIA_ID, kind: "image", content_type: "image/webp", bytes: 2048, duration_seconds: null,
        width: 1600, height: 900, preview_url: IMAGE_URL, media_expires_in: 300,
      } });
    }
    if (path.endsWith("/mine")) return route.fulfill({ json: mine });
    if (path.endsWith("/feed")) return route.fulfill({ json: { items: [], media_expires_in: 300 } });
    if (path === "/api/v1/team-banners" && method === "POST") {
      created.push(route.request().postDataJSON());
      if (created.length === 1) {
        return route.fulfill({ status: 422, json: { detail: [
          { loc: ["body", "ends_at"], msg: "A banner can run for up to 90 days.", type: "value_error" },
          // This form shows one kind, so a refused kind has no input to sit under.
          { loc: ["body", "as_kind"], msg: "You do not hold that assignment.", type: "value_error" },
        ] } });
      }
      mine.push(pending);
      return route.fulfill({ status: 201, json: pending });
    }
    return route.fulfill({ status: 404, json: { detail: "Not mocked" } });
  });

  await page.goto("/dashboard/team-banners", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("link", { name: "Team banners" }).first()).toBeVisible();
  const form = page.getByRole("form", { name: "New team banner" });
  await expect(form.getByText("The Telecallers and Officers in the teams you manage")).toBeVisible();
  await expect(form.getByLabel(/^Department/)).toHaveValue("loans");
  await form.getByLabel("North desk").check();

  // Nothing is sent while required fields are missing; the first error takes focus.
  await form.getByRole("button", { name: "Send for approval" }).click();
  await expect(form.getByText("Enter a title.")).toBeVisible();
  await expect(form.getByLabel(/^Title/)).toBeFocused();
  expect(created).toEqual([]);

  await form.getByLabel(/^Title/).fill(pending.title);
  await form.getByLabel("Message (optional)").fill(pending.body);
  await form.getByLabel("Button label (optional)").fill("Open leads");
  await form.getByLabel("Button page (optional)").fill("/dashboard/leads");
  await form.getByLabel("Image file").setInputFiles({
    name: "banner.webp",
    mimeType: "image/webp",
    buffer: Buffer.from("RIFF0000WEBPVP8 fixture"),
  });
  await expect(form.getByText("Image uploaded and checked.")).toBeVisible();
  await expect(form.getByRole("img", { name: "Preview of the banner image" })).toBeVisible();
  await form.getByLabel(/^Starts/).fill("2030-01-01T10:00");
  await form.getByLabel(/^Ends/).fill("2030-01-08T18:00");
  await expect(form.getByText("Sent to your supervising Admin or the Main Admin for approval.")).toBeVisible();
  await form.getByRole("button", { name: "Send for approval" }).click();

  // A refused end date shows under it and takes focus; what was typed stays.
  const ends = form.getByLabel(/^Ends/);
  await expect(form.getByRole("alert").filter({ hasText: "A banner can run for up to 90 days." })).toBeVisible();
  await expect(form.getByRole("alert").filter({ hasText: "You do not hold that assignment." })).toBeVisible();
  await expect(ends).toHaveAttribute("aria-invalid", "true");
  await expect(ends).toBeFocused();
  await expect(form.getByLabel(/^Title/)).toHaveValue(pending.title);
  await ends.fill("2030-01-08T18:30");
  await expect(form.getByText("A banner can run for up to 90 days.")).toHaveCount(0);
  await ends.fill("2030-01-08T18:00");
  await form.getByRole("button", { name: "Send for approval" }).click();

  await expect(page.getByRole("status").filter({ hasText: "was sent for approval" })).toBeVisible();
  expect(created).toHaveLength(2);
  expect(created.slice(1)).toEqual([{
    as_kind: "team_manager",
    business_line: "loans",
    audience_roles: null,
    team_ids: [TEAM.id],
    title: pending.title,
    body: pending.body,
    cta_path: "/dashboard/leads",
    cta_label: "Open leads",
    image_media_id: MEDIA_ID,
    video_media_id: null,
    youtube_url: null,
    starts_at: "2030-01-01T04:30:00.000Z",
    ends_at: "2030-01-08T12:30:00.000Z",
  }]);
  const list = page.getByRole("list", { name: "Your team banners" });
  await expect(list.getByText("Pending approval")).toBeVisible();
  await expect(list.getByRole("button", { name: "Edit" })).toBeVisible();
});

test("the supervising Additional Admin approves it after a version conflict", async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  // An Additional Admin without any campaign grant: only the Team banners tab.
  await signIn(page, baseURL, "admin", [{ action: "admin_teams.list", scope: "platform" }]);
  let queue = [{ ...pending, creator_name: "Manager Demo", creator_code: "SA-0301", creator_role_label: "Team Manager" }];
  const decisions: { path: string; body: unknown }[] = [];
  await page.route("**/api/v1/team-banners**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/review")) return route.fulfill({ json: queue });
    if (path.endsWith("/feed")) return route.fulfill({ json: { items: [], media_expires_in: 300 } });
    if (path.endsWith("/approve") || path.endsWith("/reject")) {
      const body = route.request().postDataJSON();
      decisions.push({ path, body });
      if (decisions.length === 1) {
        // Edited by its creator meanwhile: the queue now carries version 2.
        queue = [{ ...queue[0], version: 2, updated_at: iso(0) }];
        return route.fulfill({ status: 409, json: { detail: "This banner changed. Refresh and review it again." } });
      }
      queue = [];
      return route.fulfill({ json: { ...pending, status: "approved", version: 3 } });
    }
    return route.fulfill({ status: 404, json: { detail: "Not mocked" } });
  });

  await page.goto("/dashboard/campaign-approvals?tab=team-banners", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("tab", { name: /Team banners/ })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("tab", { name: /Dashboard offers/ })).toHaveCount(0);
  const queueList = page.getByRole("list", { name: "Team banners waiting for approval" });
  await expect(queueList.getByText("Manager Demo · SA-0301 · Team Manager")).toBeVisible();
  await expect(queueList.getByText("Teams: North desk · Loans")).toBeVisible();

  // A rejection needs a note.
  await queueList.getByRole("button", { name: "Reject" }).click();
  await expect(queueList.getByText("Add a note explaining why the banner is rejected.")).toBeVisible();
  expect(decisions).toEqual([]);

  await queueList.getByRole("button", { name: "Approve" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Approve banner" }).click();
  await expect(page.getByText("This banner changed; reloaded.")).toBeVisible();
  await queueList.getByRole("button", { name: "Approve" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Approve banner" }).click();
  await expect(page.getByText(/Approved “Quarter close push”/)).toBeVisible();
  await expect(page.getByText("No team banners are waiting for your decision.")).toBeVisible();
  expect(decisions.map(({ path, body }) => [path.replace(`/${BANNER_ID}`, "/:id"), body])).toEqual([
    ["/api/v1/team-banners/:id/approve", { expected_version: 1, note: null }],
    ["/api/v1/team-banners/:id/approve", { expected_version: 2, note: null }],
  ]);
});

async function mockFeed(page: Page, items: unknown[]) {
  await page.route("**/api/v1/team-banners/feed", (route) => route.fulfill({ json: { items, media_expires_in: 300 } }));
}

test("a Telecaller sees the approved banner, and a video slide waits for its end", async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await signIn(page, baseURL, "telecaller");
  await mockFeed(page, [feedImage, feedVideo]);

  await page.goto("/dashboard", { waitUntil: "domcontentloaded" });
  const carousel = page.getByRole("region", { name: "Team updates" });
  await expect(carousel).toHaveAttribute("aria-roledescription", "carousel");
  await expect(carousel.getByRole("heading", { name: "Quarter close push" })).toBeVisible();
  await expect(carousel.getByRole("link", { name: "Open leads" })).toHaveAttribute("href", "/dashboard/leads");
  await expect(carousel.getByRole("group", { name: "1 of 2" })).toBeVisible();
  await expect(carousel.getByRole("button", { name: "Pause banners" })).toBeVisible();

  // Move the pointer and focus away so rotation runs; the image moves on after its timer.
  await page.mouse.move(0, 0);
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
  await expect(carousel.locator("[data-slide-counter]")).toHaveText("2/2", { timeout: 12_000 });
  const video = carousel.locator('[data-banner-video="upload"] video');
  await expect(video).toHaveJSProperty("loop", false);
  const fills = await video.evaluate((element) => {
    const box = element.getBoundingClientRect();
    const frame = element.closest('[aria-roledescription="slide"]')!.querySelector("div")!.getBoundingClientRect();
    return Math.abs(box.width - frame.width) <= 1 && Math.abs(box.height - frame.height) <= 1;
  });
  expect(fills).toBe(true);

  // Well past the image timer, the video slide is still showing.
  await page.waitForTimeout(9_000);
  await expect(carousel.locator("[data-slide-counter]")).toHaveText("2/2");
  await video.dispatchEvent("ended");
  await expect(carousel.locator("[data-slide-counter]")).toHaveText("1/2");

  // Pause stops the rotation; arrow keys still move it by hand and are announced.
  await carousel.getByRole("button", { name: "Pause banners" }).click();
  await expect(carousel.getByRole("button", { name: "Play banners" })).toBeVisible();
  await page.keyboard.press("ArrowRight");
  await expect(carousel.locator("[data-slide-counter]")).toHaveText("2/2");
  await expect(carousel.locator('[aria-live="polite"]')).toHaveCount(1);
});

test("reduced motion turns off autoplay and auto-advance", async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await signIn(page, baseURL, "employee");
  await mockFeed(page, [feedVideo, feedImage]);
  await page.goto("/dashboard", { waitUntil: "domcontentloaded" });
  const carousel = page.getByRole("region", { name: "Team updates" });
  const video = carousel.locator('[data-banner-video="upload"] video');
  await expect(video).toHaveJSProperty("paused", true);
  await expect(carousel.getByRole("button", { name: "Pause banners" })).toHaveCount(0);
  await video.dispatchEvent("ended");
  await page.waitForTimeout(9_000);
  await expect(carousel.locator("[data-slide-counter]")).toHaveText("1/2");
  await carousel.getByRole("button", { name: "Next banner" }).click();
  await expect(carousel.locator("[data-slide-counter]")).toHaveText("2/2");
});

test("an empty feed shows nothing on an Agent home", async ({ page, baseURL }) => {
  await signIn(page, baseURL, "agent");
  await mockFeed(page, []);
  await page.goto("/dashboard", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
  await expect(page.getByRole("status", { name: "Loading team updates" })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Team updates" })).toHaveCount(0);
});

test("Clients never get the carousel or ask for the feed", async ({ page, baseURL }) => {
  await signIn(page, baseURL, "client");
  let feedRequests = 0;
  await page.route("**/api/v1/team-banners/feed", (route) => {
    feedRequests += 1;
    return route.fulfill({ json: { items: [feedImage], media_expires_in: 300 } });
  });
  await page.goto("/dashboard", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
  await expect(page.getByRole("region", { name: "Team updates" })).toHaveCount(0);
  expect(feedRequests).toBe(0);
});

test("the carousel and the creator page fit a 390 px screen", async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await signIn(page, baseURL, "telecaller");
  await mockFeed(page, [feedImage, feedVideo]);
  await page.goto("/dashboard", { waitUntil: "domcontentloaded" });
  const carousel = page.getByRole("region", { name: "Team updates" });
  await expect(carousel.getByRole("heading", { name: "Quarter close push" })).toBeVisible();
  const layout = await carousel.evaluate((element) => {
    const card = element.getBoundingClientRect();
    const slide = element.querySelector('[data-slide-current]')!;
    const frame = slide.querySelector("div")!.getBoundingClientRect();
    const heading = slide.querySelector("h3")!.getBoundingClientRect();
    return {
      overflow: document.scrollingElement!.scrollWidth - window.innerWidth,
      frameFillsCard: Math.abs(frame.width - card.width) <= 2,
      sixteenByNine: Math.abs(frame.width / frame.height - 16 / 9) < 0.02,
      copyBelowMedia: heading.top >= frame.bottom,
    };
  });
  expect(layout).toEqual({ overflow: 0, frameFillsCard: true, sixteenByNine: true, copyBelowMedia: true });
  for (const name of ["Previous banner", "Next banner"]) {
    const box = await carousel.getByRole("button", { name }).boundingBox();
    expect(box!.width).toBeGreaterThanOrEqual(44);
    expect(box!.height).toBeGreaterThanOrEqual(44);
  }
});
