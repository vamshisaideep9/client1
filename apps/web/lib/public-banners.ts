// Server-only client for the three public campaign placements
// (GET /api/v1/public/banners). Same division of labor as
// lib/public-properties.ts: this module returns the display HeroBanner shape
// and goes through the server-only serverFetchJson, so it must never be
// imported by a Client Component.

import type { components } from "@contracts/generated/schema";

import { serverFetchJson } from "@/lib/api/server";
import { mapPublicBanner } from "@/lib/map-public-banner";
import type { HeroBanner } from "@/lib/banners";
import { PUBLIC_BANNERS_TAG } from "@/lib/public-banners-cache";

type Schemas = components["schemas"];

// A single leading "/" not followed by another "/" or a backslash. Plain
// startsWith("/") is not enough: "//evil.com" also starts with "/" but
// browsers (and next/link, which treats a "//"-prefixed href as non-local and
// renders a plain anchor) resolve it as protocol-relative to an off-site
// origin, and "/\evil.com" normalizes the same way under WHATWG URL parsing.
// Both would otherwise sail through a naive same-origin check.
// Mirrors next.config.ts's remotePatterns allowlist -- a host outside it
// makes next/image throw at RENDER time (not a graceful broken-image icon),
// which would take the whole homepage down. This guard is what stops that:
// image_url is server-computed and should already be one of these two
// hosts, but "should" isn't a load-bearing guarantee for an origin crash, so
// it's re-checked here rather than trusted blindly.
export { isAllowedAssetUrl } from "@/lib/allowed-asset-url";

export { mapPublicBanner } from "@/lib/map-public-banner";
// Never throws, never rejects, same contract as getPublicListings(): the
// homepage must keep rendering when the fetch fails or the table is simply
// empty. The hero caller (app/(public)/page.tsx) falls back to
// FALLBACK_HERO_BANNERS on an empty array; the ad strip deliberately does not,
// because an empty ad slot must vanish rather than show placeholder inventory.
// The two failure shapes are not distinguished here, since a visitor cannot
// act on the difference.
//
// Derived from the generated contract rather than hand-written, so it cannot
// drift from the router's Literal. "dashboard" is excluded for the same reason
// the API excludes it: that placement carries authenticated, audience-targeted
// content and is not anonymously reachable.
export type PublicBannerPlacement = Exclude<Schemas["BannerPlacement"], "dashboard">;

export async function getHeroBanners(
  placement: PublicBannerPlacement = "homepage",
): Promise<HeroBanner[]> {
  const res = await serverFetchJson<Schemas["PublicBannerListResponse"]>(
    `/api/v1/public/banners?placement=${encodeURIComponent(placement)}`,
    // Fetch current publication state on every server render.
    { revalidate: 0, tags: [PUBLIC_BANNERS_TAG] },
  );
  if (!res.ok) return [];
  return res.data.banners.map(mapPublicBanner);
}
