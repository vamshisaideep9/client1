"use client";

import { Film } from "lucide-react";

import { BannerVideo } from "@/components/banner-video";
import { isAllowedAssetUrl } from "@/lib/allowed-asset-url";
import { YOUTUBE_THUMBNAIL_ORIGIN } from "@/lib/security-headers";
import type { TeamBanner } from "@/lib/team-banners-api";
import { cn } from "@/lib/utils";

const YOUTUBE_ID = /^[A-Za-z0-9_-]{11}$/;

type PreviewBanner = Pick<TeamBanner, "title" | "media_kind" | "media_url" | "youtube_video_id">;

/**
 * A banner's media in the same 16:9 frame the dashboard carousel uses.
 *
 * `compact` is a list thumbnail (no players are loaded); otherwise an MP4
 * plays on request with native controls and YouTube stays a click-to-play
 * facade, so a review list never autoplays anything.
 */
export function TeamBannerPreview({
  banner,
  compact = false,
  className,
}: {
  banner: PreviewBanner;
  compact?: boolean;
  className?: string;
}) {
  const frame = cn("relative aspect-video w-full overflow-hidden rounded-lg border border-border bg-muted", className);
  const url = banner.media_url && isAllowedAssetUrl(banner.media_url) ? banner.media_url : null;
  const youtubeId = banner.youtube_video_id && YOUTUBE_ID.test(banner.youtube_video_id) ? banner.youtube_video_id : null;

  if (banner.media_kind === "image") {
    return (
      <div className={frame} data-preview-media="image">
        {url ? (
          // Short-lived signed link on the asset origin.
          // eslint-disable-next-line @next/next/no-img-element
          <img src={url} alt="" loading="lazy" decoding="async" className="absolute inset-0 h-full w-full object-contain" />
        ) : null}
      </div>
    );
  }

  if (banner.media_kind === "youtube") {
    if (compact) {
      return (
        <div className={frame} data-preview-media="youtube">
          {youtubeId ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={`${YOUTUBE_THUMBNAIL_ORIGIN}/vi/${youtubeId}/hqdefault.jpg`}
              alt=""
              loading="lazy"
              decoding="async"
              className="absolute inset-0 h-full w-full object-cover"
            />
          ) : null}
          <span className="absolute bottom-1.5 left-1.5 rounded bg-black/70 px-1.5 py-0.5 text-[11px] font-medium text-white">
            YouTube
          </span>
        </div>
      );
    }
    return (
      <div className={frame} data-preview-media="youtube">
        {youtubeId ? <BannerVideo youtubeId={youtubeId} title={banner.title} className="absolute inset-0" /> : null}
      </div>
    );
  }

  if (compact || !url) {
    return (
      <div className={cn(frame, "grid place-items-center text-text-secondary")} data-preview-media="video">
        <span className="flex items-center gap-1.5 text-xs font-medium">
          <Film className="h-4 w-4" aria-hidden="true" />
          MP4 video
        </span>
      </div>
    );
  }
  return (
    <div className={cn(frame, "bg-black")} data-preview-media="video">
      <video
        src={url}
        controls
        muted
        playsInline
        preload="metadata"
        aria-label={`Video: ${banner.title}`}
        className="absolute inset-0 h-full w-full object-contain"
      />
    </div>
  );
}
