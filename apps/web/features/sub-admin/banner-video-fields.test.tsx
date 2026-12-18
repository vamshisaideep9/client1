import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { BannerVideoFields, bannerVideoPayload } from "./banner-video-fields";

// Components compiled with the classic JSX runtime expect a global React.
vi.stubGlobal("React", React);

// The picker loads the Media Library after mount; its own upload dialog holds
// the 60-second browser pre-check (lib/campaign-media-api.test.ts).
vi.mock("./campaign-media-picker", () => ({
  CampaignMediaPicker: ({ label, usageTypes }: { label: string; usageTypes: readonly string[] }) => (
    <div data-picker={usageTypes.join(",")}>{label}</div>
  ),
}));

function render(props: Partial<React.ComponentProps<typeof BannerVideoFields>> = {}): string {
  return renderToStaticMarkup(
    <BannerVideoFields
      audience="dashboard"
      businessLine="loans"
      youtubeUrl=""
      onYoutubeUrlChange={() => {}}
      videoAssetId=""
      onVideoAssetChange={() => {}}
      {...props}
    />,
  );
}

describe("BannerVideoFields", () => {
  it("offers a YouTube link or an uploaded MP4 for a dashboard banner", () => {
    const markup = render();
    expect(markup).toContain("Video (optional)");
    expect(markup).toContain('id="banner-youtube-url"');
    expect(markup).toContain('data-picker="banner_video"');
    expect(markup).toContain("Uploaded video");
    expect(markup).toContain("up to 60 seconds");
    expect(markup).toContain("plays to the end");
    expect(markup).toContain("the viewer");
  });

  it("hides the upload picker while a YouTube link is entered", () => {
    const markup = render({ youtubeUrl: "https://youtu.be/dQw4w9WgXcQ" });
    expect(markup).not.toContain("data-picker");
    expect(markup).toContain("Using the YouTube link.");
  });

  it("links a field error to the YouTube input", () => {
    const markup = render({ error: "Enter a valid YouTube video link." });
    expect(markup).toContain('aria-invalid="true"');
    expect(markup).toContain('aria-describedby="banner-video-error"');
    expect(markup).toContain("Enter a valid YouTube video link.");
  });
});

describe("bannerVideoPayload", () => {
  it("sends one video source, preferring the YouTube link", () => {
    expect(bannerVideoPayload("  https://youtu.be/dQw4w9WgXcQ ", "asset-1")).toEqual({
      youtube_url: "https://youtu.be/dQw4w9WgXcQ",
      video_media_asset_id: null,
    });
    expect(bannerVideoPayload("", "asset-1")).toEqual({
      youtube_url: null,
      video_media_asset_id: "asset-1",
    });
    expect(bannerVideoPayload(" ", "")).toEqual({ youtube_url: null, video_media_asset_id: null });
  });
});
