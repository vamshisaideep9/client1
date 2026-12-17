"use client";

import * as React from "react";

import { FieldError } from "@/components/ui/field-error";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { CampaignMediaPicker } from "./campaign-media-picker";

type BusinessLine = "loans" | "real_estate" | "both";

/**
 * The two video fields a new banner sends. A YouTube link wins over an
 * uploaded video (the API accepts one source); every placement, the signed-in
 * dashboard included, may carry one.
 */
export function bannerVideoPayload(youtubeUrl: string, videoAssetId: string): {
  youtube_url: string | null;
  video_media_asset_id: string | null;
} {
  const youtube = youtubeUrl.trim();
  return {
    youtube_url: youtube || null,
    video_media_asset_id: !youtube && videoAssetId ? videoAssetId : null,
  };
}

/**
 * Optional banner video: a YouTube link or an uploaded MP4 from the Media
 * Library. Uploads go through the picker's upload dialog, which rejects a
 * video longer than 60 seconds in the browser before the server checks again.
 */
export function BannerVideoFields({
  audience,
  businessLine,
  youtubeUrl,
  onYoutubeUrlChange,
  videoAssetId,
  onVideoAssetChange,
  error,
}: {
  /** Who presses play: visitors on public pages, the viewer on a dashboard. */
  audience: "public" | "dashboard";
  businessLine: BusinessLine;
  youtubeUrl: string;
  onYoutubeUrlChange: (value: string) => void;
  videoAssetId: string;
  onVideoAssetChange: (id: string, previewUrl: string | null) => void;
  error?: string;
}) {
  return (
    <section className="space-y-4 rounded-xl border border-border p-4" aria-labelledby="banner-video-heading">
      <div>
        <h3 id="banner-video-heading" className="text-sm font-semibold text-text-primary">
          Video (optional)
        </h3>
        <p className="mt-1 text-xs text-text-secondary">
          Add a YouTube link or an uploaded MP4 of up to 60 seconds. The video fills the banner and
          plays to the end; the artwork above becomes its poster. YouTube loads only when{" "}
          {audience === "public" ? "a visitor" : "the viewer"} presses play.
        </p>
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="banner-youtube-url">YouTube link</Label>
        <Input
          id="banner-youtube-url"
          type="url"
          inputMode="url"
          value={youtubeUrl}
          maxLength={300}
          onChange={(event) => onYoutubeUrlChange(event.target.value)}
          placeholder="https://www.youtube.com/watch?v=..."
          aria-invalid={Boolean(error)}
          aria-describedby={error ? "banner-video-error" : undefined}
        />
      </div>
      {youtubeUrl.trim() ? (
        <p className="text-xs text-text-secondary">
          Using the YouTube link. Clear it to choose an uploaded video instead.
        </p>
      ) : (
        <CampaignMediaPicker
          usageTypes={["banner_video"]}
          businessLine={businessLine}
          value={videoAssetId}
          onChange={(id, asset) => onVideoAssetChange(id, id ? asset?.image_url ?? null : null)}
          label="Uploaded video"
          invalid={Boolean(error)}
          describedBy={error ? "banner-video-error" : undefined}
        />
      )}
      <FieldError id="banner-video-error">{error}</FieldError>
    </section>
  );
}
