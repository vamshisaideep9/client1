"use client";

import { useEffect, useState } from "react";
import type { components } from "@contracts/generated/schema";
import { HeroCarousel } from "@/components/hero-carousel";
import { AdStrip } from "@/components/ad-strip";
import { FALLBACK_HERO_BANNERS, type HeroBanner } from "@/lib/banners";
import { mapPublicBanner } from "@/lib/map-public-banner";
import { fetchPublicMedia, observePublications, useMediaExpiry } from "@/lib/live-media";
import type { PublicBannerPlacement } from "@/lib/public-banners";

export function LiveBanners({ placement, initial }: { placement: PublicBannerPlacement; initial: HeroBanner[] }) {
  const [banners, setBanners] = useState(initial);
  useEffect(() => {
    let controller: AbortController | undefined;
    const refresh = () => {
      controller?.abort();
      controller = new AbortController();
      void fetchPublicMedia<components["schemas"]["PublicBannerListResponse"]>(
        "/api/v1/public/banners?placement=" + placement, controller.signal,
      ).then((data) => setBanners(data.banners.map(mapPublicBanner))).catch(() => {});
    };
    const stop = observePublications(refresh);
    refresh();
    return () => { stop(); controller?.abort(); };
  }, [placement]);
  const now = useMediaExpiry(banners.map((item) => item.endsAt));
  const live = banners.filter((item) => !item.endsAt || Date.parse(item.endsAt) > now);
  if (placement === "homepage_ad") return live[0] ? <AdStrip key={live[0].id} banner={live[0]} /> : null;
  if (placement === "homepage") return <HeroCarousel banners={live.length ? live : FALLBACK_HERO_BANNERS} />;
  return <HeroCarousel banners={live} variant="section" compact={placement === "properties"}
    label={placement === "properties" ? "Property campaigns" : "Financial services campaigns"} />;
}
