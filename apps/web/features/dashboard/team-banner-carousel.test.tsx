import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { TeamBannerFeedItem } from "@/lib/team-banners-api";

import { TeamBannerCarousel, TeamBannerCarouselView, TeamBannerFeedState } from "./team-banner-carousel";

vi.stubGlobal("React", React);

// Fictional fixtures only. Timing rules are covered in lib/team-banner-carousel.test.ts.
const NOW = Date.parse("2026-12-12T06:00:00Z");
const IMAGE: TeamBannerFeedItem = {
  id: "20000000-0000-4000-8000-000000000001",
  title: "Quarter close push",
  body: "Finish follow-ups by Friday.",
  cta_path: "/dashboard/leads",
  cta_label: "Open leads",
  media_kind: "image",
  media_url: "http://localhost:9000/private/team-banners/a/image.png?X-Amz-Signature=x",
  youtube_video_id: null,
  starts_at: "2026-12-12T04:30:00Z",
  ends_at: "2026-12-19T12:30:00Z",
};
const VIDEO: TeamBannerFeedItem = {
  ...IMAGE,
  id: "20000000-0000-4000-8000-000000000002",
  title: "Branch walkthrough",
  body: null,
  cta_path: "https://evil.example/phish",
  cta_label: "Open",
  media_kind: "video",
  media_url: "http://localhost:9000/private/team-banners/b/video.mp4?X-Amz-Signature=y",
};

describe("TeamBannerCarousel", () => {
  it("shows a loading skeleton sized like the carousel before the feed arrives", () => {
    const markup = renderToStaticMarkup(<TeamBannerCarousel />);
    expect(markup).toContain('aria-label="Loading team updates"');
    expect(markup).toContain("aspect-video");
    expect(markup).toContain("min-h-[3.25rem]");
  });

  it("renders nothing for an empty or fully ended feed", () => {
    expect(renderToStaticMarkup(<TeamBannerFeedState items={[]} now={NOW} />)).toBe("");
    const ended = { ...IMAGE, ends_at: "2026-12-12T05:00:00Z" };
    expect(renderToStaticMarkup(<TeamBannerFeedState items={[ended]} now={NOW} />)).toBe("");
    expect(renderToStaticMarkup(<TeamBannerFeedState items={[IMAGE]} now={NOW} />)).toContain("Quarter close push");
  });

  it("is a labelled carousel of n-of-m slides with previous and next controls", () => {
    const markup = renderToStaticMarkup(<TeamBannerCarouselView items={[IMAGE, VIDEO]} />);
    expect(markup).toContain('aria-roledescription="carousel"');
    expect(markup).toContain('aria-label="Team updates"');
    expect(markup).toContain('aria-roledescription="slide"');
    expect(markup).toContain('aria-label="1 of 2"');
    expect(markup).toContain('aria-label="2 of 2"');
    expect(markup).toContain('aria-label="Previous banner"');
    expect(markup).toContain('aria-label="Next banner"');
    expect(markup).toContain(">1/2<");
    // Not rotating yet (motion is only allowed after mount): changes are announced.
    expect(markup).toContain('aria-live="polite"');
  });

  it("loads media for the active slide only and keeps the others inert", () => {
    const markup = renderToStaticMarkup(<TeamBannerCarouselView items={[IMAGE, VIDEO]} />);
    expect(markup).toContain(`src="${IMAGE.media_url}"`);
    expect(markup).not.toContain("video.mp4");
    expect(markup).toMatch(/aria-label="2 of 2" aria-hidden="true" inert=""/);
    expect(markup).toContain("invisible");
  });

  it("renders an in-app button and drops an unsafe destination", () => {
    const markup = renderToStaticMarkup(<TeamBannerCarouselView items={[IMAGE, VIDEO]} />);
    expect(markup).toContain('href="/dashboard/leads"');
    expect(markup).toContain("Open leads");
    expect(markup).not.toContain("evil.example");
  });

  it("plays an MP4 full-bleed with its own pause control and no rotation control for one slide", () => {
    const markup = renderToStaticMarkup(<TeamBannerCarouselView items={[VIDEO]} />);
    expect(markup).toContain('data-banner-video="upload"');
    expect(markup).toContain("Play video: Branch walkthrough");
    expect(markup).not.toContain("Pause banners");
    expect(markup).not.toContain("Next banner");
    expect(markup).not.toContain("loop");
  });
});
