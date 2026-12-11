import { describe, expect, it } from "vitest";

import {
  IMAGE_SLIDE_MS,
  autoAdvanceDelay,
  feedRefreshDelayMs,
  isDisplayableFeedItem,
  liveFeedItems,
  nextIndex,
  previousIndex,
  slideMediaUrl,
  type AdvanceState,
} from "@/lib/team-banner-carousel";
import type { TeamBannerFeedItem } from "@/lib/team-banners-api";

const base: AdvanceState = {
  count: 3,
  kind: "image",
  paused: false,
  interacting: false,
  motionAllowed: true,
  ended: false,
  started: false,
};

function item(overrides: Partial<TeamBannerFeedItem> = {}): TeamBannerFeedItem {
  return {
    id: "20000000-0000-4000-8000-000000000001",
    title: "Quarter close push",
    body: null,
    cta_path: null,
    cta_label: null,
    media_kind: "image",
    media_url: "http://localhost:9000/private/team-banners/a/image.png?X-Amz-Signature=x",
    youtube_video_id: null,
    starts_at: "2026-12-12T04:30:00Z",
    ends_at: "2026-12-19T12:30:00Z",
    ...overrides,
  };
}

describe("autoAdvanceDelay", () => {
  it("moves image slides on after the timer", () => {
    expect(autoAdvanceDelay(base)).toBe(IMAGE_SLIDE_MS);
  });

  it("waits for a video's ended event, then moves on at once", () => {
    expect(autoAdvanceDelay({ ...base, kind: "video" })).toBeNull();
    expect(autoAdvanceDelay({ ...base, kind: "video", ended: true })).toBe(0);
    // Ending a video moves on even while focus is inside (the play button).
    expect(autoAdvanceDelay({ ...base, kind: "video", ended: true, interacting: true })).toBe(0);
  });

  it("times an unstarted YouTube facade like an image, then waits for the end once started", () => {
    expect(autoAdvanceDelay({ ...base, kind: "youtube" })).toBe(IMAGE_SLIDE_MS);
    expect(autoAdvanceDelay({ ...base, kind: "youtube", started: true })).toBeNull();
    expect(autoAdvanceDelay({ ...base, kind: "youtube", started: true, ended: true })).toBe(0);
  });

  it("stops when the viewer pauses, and holds images while they interact", () => {
    expect(autoAdvanceDelay({ ...base, paused: true })).toBeNull();
    expect(autoAdvanceDelay({ ...base, kind: "video", ended: true, paused: true })).toBeNull();
    expect(autoAdvanceDelay({ ...base, interacting: true })).toBeNull();
  });

  it("never moves by itself under reduced motion or Save-Data, or for one slide", () => {
    expect(autoAdvanceDelay({ ...base, motionAllowed: false })).toBeNull();
    expect(autoAdvanceDelay({ ...base, kind: "video", ended: true, motionAllowed: false })).toBeNull();
    expect(autoAdvanceDelay({ ...base, count: 1 })).toBeNull();
    expect(autoAdvanceDelay({ ...base, kind: undefined })).toBeNull();
  });
});

describe("feedRefreshDelayMs", () => {
  it("refreshes a minute before the 300-second media links expire", () => {
    expect(feedRefreshDelayMs(300)).toBe(240_000);
    expect(feedRefreshDelayMs(300)).toBeLessThan(300_000);
  });

  it("never polls faster than every 30 seconds", () => {
    for (const value of [0, 20, 60, -5, Number.NaN, null, undefined]) {
      expect(feedRefreshDelayMs(value)).toBe(30_000);
    }
  });
});

describe("feed items", () => {
  it("drops media off the asset origin and malformed YouTube ids", () => {
    expect(isDisplayableFeedItem(item())).toBe(true);
    expect(isDisplayableFeedItem(item({ media_url: "https://evil.example/x.png" }))).toBe(false);
    expect(isDisplayableFeedItem(item({ media_url: null }))).toBe(false);
    expect(isDisplayableFeedItem(item({ media_kind: "youtube", media_url: null, youtube_video_id: "dQw4w9WgXcQ" }))).toBe(true);
    expect(isDisplayableFeedItem(item({ media_kind: "youtube", media_url: null, youtube_video_id: "bad id" }))).toBe(false);
  });

  it("keeps only banners inside their window", () => {
    const now = Date.parse("2026-12-12T06:00:00Z");
    const ended = item({ id: "ended", ends_at: "2026-12-12T05:59:59Z" });
    const later = item({ id: "later", starts_at: "2026-12-12T07:00:00Z" });
    expect(liveFeedItems([item(), ended, later], now).map((row) => row.id)).toEqual([item().id]);
  });

  it("keeps the active slide's link across refreshes so a playing video is not restarted", () => {
    const refreshed = item({ media_url: "http://localhost:9000/new?X-Amz-Signature=y" });
    expect(slideMediaUrl(refreshed, { id: refreshed.id, url: "http://localhost:9000/old" })).toBe("http://localhost:9000/old");
    expect(slideMediaUrl(refreshed, { id: "other", url: "http://localhost:9000/old" })).toBe(refreshed.media_url);
    expect(slideMediaUrl(refreshed, null)).toBe(refreshed.media_url);
  });

  it("wraps in both directions", () => {
    expect(nextIndex(2, 3)).toBe(0);
    expect(previousIndex(0, 3)).toBe(2);
    expect(nextIndex(0, 0)).toBe(0);
  });
});
