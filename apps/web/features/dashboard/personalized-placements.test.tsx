import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { AuthenticatedBanner, AuthenticatedOffer } from "@/lib/personalization-api";

import { DashboardBannerCard, DashboardOfferCard } from "./personalized-placements";

const OFFER: AuthenticatedOffer = {
  id: "offer-1",
  title: "Processing fee waiver",
  description: "Save on your next home loan.",
  discount_type: "percentage",
  discount_value: "10",
  code: "SAVE10",
  partner_name: "Example Bank",
  image_url: "/banner-templates/homepage/loans.webp",
  redemption_url: "https://partner.example/checkout",
  terms_summary: "Valid for new applications.",
  terms_url: "https://partner.example/terms",
};

describe("DashboardOfferCard", () => {
  it("is a horizontal banner from md up with the artwork on the left", () => {
    const markup = renderToStaticMarkup(<DashboardOfferCard offer={OFFER} />);
    expect(markup).toContain('data-layout="offer-banner"');
    // Stacked by default; artwork column then copy from md.
    expect(markup).toContain("md:grid-cols-[minmax(0,40%)_minmax(0,1fr)]");
    expect(markup).toContain("aspect-[16/7]");
    expect(markup).toContain("md:aspect-auto");
    // The artwork fills its column by cropping, never by stretching.
    expect(markup).toContain("object-cover");
    expect(markup.indexOf("<img")).toBeLessThan(markup.indexOf("Processing fee waiver"));
  });

  it("drops the artwork column when there is no allowed image", () => {
    const markup = renderToStaticMarkup(
      <DashboardOfferCard offer={{ ...OFFER, image_url: "https://untrusted.example/x.png" }} />,
    );
    expect(markup).not.toContain("<img");
    expect(markup).not.toContain("md:grid-cols-[minmax(0,40%)_minmax(0,1fr)]");
  });

  it("keeps the coupon copy and opens partner links in a new tab, announced", () => {
    const markup = renderToStaticMarkup(<DashboardOfferCard offer={OFFER} />);
    expect(markup).toContain("Coupon code");
    expect(markup).toContain("SAVE10");
    expect(markup).toContain("10% off");
    expect(markup).toContain("Copy the code, open the partner checkout");
    expect(markup).toContain('href="https://partner.example/checkout" target="_blank" rel="noopener noreferrer"');
    expect(markup).toContain('href="https://partner.example/terms" target="_blank" rel="noopener noreferrer"');
    expect(markup.match(/\(opens in a new tab\)/g)).toHaveLength(2);
    expect(markup).toContain("focus-visible:ring-2");
  });

  it("renders inert controls in the CMS preview", () => {
    const markup = renderToStaticMarkup(<DashboardOfferCard offer={OFFER} interactive={false} />);
    expect(markup).not.toContain("<a ");
    expect(markup).toContain("disabled");
  });
});

const BANNER: AuthenticatedBanner = {
  id: "banner-1",
  banner_type: "action",
  title: "Finish your KYC",
  subtitle: null,
  cta_label: "Continue",
  deep_link: "/dashboard/settings",
  image_url: null,
};

describe("DashboardBannerCard", () => {
  it("keeps internal destinations in the same tab", () => {
    const markup = renderToStaticMarkup(<DashboardBannerCard banner={BANNER} />);
    expect(markup).toContain('href="/dashboard/settings"');
    expect(markup).not.toContain("target=");
  });

  it("opens an https destination in a new tab and says so", () => {
    const markup = renderToStaticMarkup(
      <DashboardBannerCard banner={{ ...BANNER, deep_link: "https://partner.example/kyc" }} />,
    );
    expect(markup).toContain('href="https://partner.example/kyc"');
    expect(markup).toContain('target="_blank"');
    expect(markup).toContain('rel="noopener noreferrer"');
    expect(markup).toContain("(opens in a new tab)");
  });

  it("renders no button for an unsafe destination", () => {
    for (const deepLink of ["javascript:alert(1)", "//evil.example", "http://partner.example"]) {
      const markup = renderToStaticMarkup(
        <DashboardBannerCard banner={{ ...BANNER, deep_link: deepLink }} />,
      );
      expect(markup).not.toContain("Continue");
    }
  });
});

// Round 5, item 3: video on the signed-in Client/Agent dashboard banner.
const VIDEO_URL = "http://localhost:9000/task-documents/public/campaign-media/11111111-1111-4111-8111-111111111111/video.mp4";
const POSTER = "/banner-templates/dashboard/loan-progress.webp";

describe("DashboardBannerCard video", () => {
  it("fills the card with an uploaded MP4 that plays once to the end, muted, with no copy over it", () => {
    const markup = renderToStaticMarkup(
      <DashboardBannerCard banner={{ ...BANNER, banner_type: "default", subtitle: "Visible only on image cards", image_url: POSTER, video_url: VIDEO_URL }} />,
    );
    expect(markup).toContain('data-banner-media="video"');
    expect(markup).toContain('data-banner-video="upload"');
    expect(markup).toContain(`src="${VIDEO_URL}"`);
    expect(markup).toContain(`poster="${POSTER}"`);
    // Full-bleed: the video covers the whole card.
    expect(markup).toContain("absolute inset-0 h-full w-full object-cover");
    expect(markup).toContain("aspect-video w-full");
    expect(markup).toContain("muted");
    expect(markup).toContain("playsInline");
    // Plays to the end: never looped. Autoplay is decided after mount and
    // skipped for reduced motion or Save-Data, so it is never in the markup.
    expect(markup).not.toMatch(/\sloop[\s=>]/);
    expect(markup).not.toMatch(/\sautoplay[\s=>]/i);
    // A keyboard-reachable pause/play control (WCAG 2.2.2).
    expect(markup).toContain('aria-label="Play video: Finish your KYC"');
    // No text overlay; the title remains for assistive tech only.
    expect(markup).toContain('<h2 class="sr-only">Finish your KYC</h2>');
    expect(markup).not.toContain("Visible only on image cards");
    expect(markup).not.toContain("Next step");
    // The campaign link stays reachable as a labelled icon.
    expect(markup).toContain('href="/dashboard/settings"');
    expect(markup).toContain('<span class="sr-only">Continue</span>');
  });

  it("uses the click-to-play YouTube facade, with the watch link when there is no destination", () => {
    const markup = renderToStaticMarkup(
      <DashboardBannerCard banner={{ ...BANNER, deep_link: null, cta_label: null, youtube_video_id: "dQw4w9WgXcQ" }} />,
    );
    expect(markup).toContain('data-banner-video="youtube"');
    expect(markup).toContain('aria-label="Play video: Finish your KYC"');
    // Nothing loads from YouTube until the viewer presses play.
    expect(markup).not.toContain("<iframe");
    expect(markup).toContain("/vi/dQw4w9WgXcQ/hqdefault.jpg");
    expect(markup).toContain('href="https://www.youtube.com/watch?v=dQw4w9WgXcQ"');
    expect(markup).toContain("Watch on YouTube");
  });

  it("falls back to the image card for an unsafe video URL or a malformed YouTube id", () => {
    for (const video of [
      { video_url: "https://evil.example/video.mp4" },
      { youtube_video_id: 'x"><script>' },
    ]) {
      const markup = renderToStaticMarkup(<DashboardBannerCard banner={{ ...BANNER, ...video }} />);
      expect(markup).not.toContain("data-banner-video");
      expect(markup).not.toContain("evil.example");
      expect(markup).not.toContain("<script>");
      expect(markup).toContain('<h2 class="max-w-2xl text-xl font-semibold sm:text-2xl">Finish your KYC</h2>');
    }
  });

  it("keeps the CMS preview inert", () => {
    const markup = renderToStaticMarkup(
      <DashboardBannerCard banner={{ ...BANNER, video_url: VIDEO_URL }} interactive={false} />,
    );
    expect(markup).toContain('data-banner-video="upload"');
    expect(markup).toContain("disabled");
    expect(markup).not.toContain("<a ");
  });
});
