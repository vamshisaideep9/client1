"use client";

import type { PropertyMediaItem } from "@/lib/properties";
import { useMediaExpiry } from "@/lib/live-media";

export function useVisiblePropertyMedia<T extends { image?: string; coverEndsAt?: string | null; media?: PropertyMediaItem[] }>(listing: T): T {
  const now = useMediaExpiry([listing.coverEndsAt, ...(listing.media ?? []).map(m => m.ends_at)]);
  const expired = (end?: string | null) => !!end && Date.parse(end) <= now;
  const media = listing.media?.filter(item => !expired(item.ends_at));
  let image = listing.image;
  if (listing.media?.some(item => item.url === image && expired(item.ends_at))) {
    image = media?.find(item => item.kind === "image")?.url;
  }
  return { ...listing, image: expired(listing.coverEndsAt) ? undefined : image, media };
}
