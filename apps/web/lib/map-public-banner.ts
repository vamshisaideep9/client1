import type { components } from "@contracts/generated/schema";

import { isAllowedAssetUrl } from "@/lib/allowed-asset-url";
import { resolveBannerCta } from "@/lib/banner-cta";
import type { HeroBanner } from "@/lib/banners";

type Schemas = components["schemas"];

export function mapPublicBanner(raw: Schemas["PublicBannerRead"]): HeroBanner {
  // Re-checked like image_url: an id that is not exactly 11 safe characters is
  // dropped, both as the embed and as the default CTA destination.
  const youtubeId =
    raw.youtube_video_id && /^[A-Za-z0-9_-]{11}$/.test(raw.youtube_video_id)
      ? raw.youtube_video_id
      : undefined;
  return {
    id: raw.id,
    endsAt: raw.ends_at ?? undefined,
    title: raw.title,
    subtitle: raw.subtitle ?? undefined,
    // The component's cream-placeholder branch handles undefined -- kept
    // for a banner with no image, or one whose image_url somehow isn't on
    // an allowed host (shouldn't happen post write-validator; see the guard
    // above and services/storage.py::public_asset_url).
    image: raw.image_url && isAllowedAssetUrl(raw.image_url) ? raw.image_url : undefined,
    reraVerified: raw.rera_verified || undefined,
    youtubeId,
    // A video URL off the asset allowlist is dropped.
    videoUrl: raw.video_url && isAllowedAssetUrl(raw.video_url) ? raw.video_url : undefined,
    // deep_link is CMS copy that becomes an href. lib/banner-cta.ts accepts a
    // same-origin path (next/link) or a strict https link (new-tab anchor)
    // and drops anything else -- protocol-relative, backslash, http:,
    // javascript: or credential-bearing -- rather than trusting it. With no
    // destination, an attached YouTube video becomes the destination. Without
    // a button the title/subtitle still render.
    cta: resolveBannerCta({
      deepLink: raw.deep_link,
      ctaLabel: raw.cta_label,
      youtubeVideoId: youtubeId,
    }) ?? undefined,
  };
}
