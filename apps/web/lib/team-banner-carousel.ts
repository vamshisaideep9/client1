import { isAllowedAssetUrl } from "@/lib/allowed-asset-url";
import type { MediaKind, TeamBannerFeedItem } from "@/lib/team-banners-api";

// Timing rules for the dashboard team banner carousel, kept free of React so
// they can be tested directly. features/dashboard/team-banner-carousel.tsx
// applies them.

/** How long an image slide stays before the carousel moves on. */
export const IMAGE_SLIDE_MS = 8000;
/** Refresh this long before the feed's signed media links expire. */
export const FEED_REFRESH_LEAD_SECONDS = 60;
/** Never poll faster than this, whatever the feed says. */
export const FEED_REFRESH_MIN_SECONDS = 30;

const YOUTUBE_ID = /^[A-Za-z0-9_-]{11}$/;

/**
 * When to fetch the feed again: a minute before its 300-second media links
 * expire, so the next slide never starts with a dead link. A missing or tiny
 * value falls back to the floor instead of hammering the API.
 */
export function feedRefreshDelayMs(mediaExpiresIn: number | null | undefined): number {
  const seconds = typeof mediaExpiresIn === "number" && Number.isFinite(mediaExpiresIn) ? mediaExpiresIn : 0;
  const early = Math.min(seconds - FEED_REFRESH_LEAD_SECONDS, seconds * 0.8);
  return Math.max(FEED_REFRESH_MIN_SECONDS, early) * 1000;
}

/**
 * Fail closed on anything the browser should not load: an image or MP4 must
 * be on the configured asset origin, a YouTube id exactly 11 safe characters.
 */
export function isDisplayableFeedItem(item: TeamBannerFeedItem): boolean {
  if (item.media_kind === "youtube") return Boolean(item.youtube_video_id && YOUTUBE_ID.test(item.youtube_video_id));
  return Boolean(item.media_url && isAllowedAssetUrl(item.media_url));
}

/** Items inside their window right now (the feed may be up to a refresh old). */
export function liveFeedItems(items: readonly TeamBannerFeedItem[], now: number): TeamBannerFeedItem[] {
  return items.filter((item) => Date.parse(item.starts_at) <= now && Date.parse(item.ends_at) > now);
}

export type AdvanceState = {
  count: number;
  kind: MediaKind | undefined;
  /** The viewer pressed pause. */
  paused: boolean;
  /** Pointer or keyboard focus is inside the carousel. */
  interacting: boolean;
  /** False for prefers-reduced-motion or Save-Data: nothing moves by itself. */
  motionAllowed: boolean;
  /** The active video finished. */
  ended: boolean;
  /** The viewer started the active YouTube video. */
  started: boolean;
};

/**
 * Milliseconds until the carousel moves on by itself, or null to stay.
 *
 * - Nothing moves for one slide, after a pause, or under reduced motion or
 *   Save-Data.
 * - Images (and a YouTube facade nobody has started) wait IMAGE_SLIDE_MS,
 *   held while the pointer or focus is inside the carousel.
 * - A playing video is never cut off: the carousel moves on only after the
 *   video's `ended` event.
 */
export function autoAdvanceDelay(state: AdvanceState): number | null {
  if (state.count < 2 || state.paused || !state.motionAllowed || !state.kind) return null;
  if (state.kind === "image" || (state.kind === "youtube" && !state.started)) {
    return state.interacting ? null : IMAGE_SLIDE_MS;
  }
  return state.ended ? 0 : null;
}

export function nextIndex(index: number, count: number): number {
  return count > 0 ? (index + 1) % count : 0;
}

export function previousIndex(index: number, count: number): number {
  return count > 0 ? (index - 1 + count) % count : 0;
}

/**
 * The signed link to render for a slide. The active slide keeps the link it
 * started with until it stops being active, so a refresh never swaps the
 * source of a video that is playing (which would restart it).
 */
export function slideMediaUrl(
  item: Pick<TeamBannerFeedItem, "id" | "media_url">,
  pinned: { id: string; url: string | null } | null,
): string | null {
  return pinned && pinned.id === item.id ? pinned.url : item.media_url;
}
