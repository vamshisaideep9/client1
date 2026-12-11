import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { AdStrip } from "@/components/ad-strip";
import type { HeroBanner } from "@/lib/banners";

const SPONSOR: HeroBanner = {
  id: "sponsor-1",
  title: "Compare home loans from 12 lenders",
  subtitle: "Sponsored by a KYC-verified partner",
  image: "/banner-templates/homepage_ad/sponsor.webp",
  cta: { label: "Explore", href: "/loans#home-loan" },
};

describe("AdStrip", () => {
  it("labels itself as sponsored and offers a labelled dismiss control", () => {
    const markup = renderToStaticMarkup(<AdStrip banner={SPONSOR} />);
    expect(markup).toContain('aria-label="Sponsored"');
    expect(markup).toContain('data-layout="ad-strip"');
    expect(markup).toContain('data-presentation="static-sponsor-card"');
    expect(markup).toContain("Sponsored");
    expect(markup).toContain('aria-label="Hide sponsored banner"');
  });

  it("omits the dismiss control in CMS previews", () => {
    const markup = renderToStaticMarkup(<AdStrip banner={SPONSOR} dismissible={false} />);
    expect(markup).not.toContain("<button");
  });

  it("renders the sponsor's copy, artwork and internal CTA", () => {
    const markup = renderToStaticMarkup(<AdStrip banner={SPONSOR} />);
    expect(markup).toContain("Compare home loans from 12 lenders");
    expect(markup).toContain("/banner-templates/homepage_ad/sponsor.webp");
    expect(markup).toContain('href="/loans#home-loan"');
    expect(markup).toContain('alt=""');
  });

  it("shows a full-width sponsored video with a dismiss control and accessible campaign link", () => {
    const markup = renderToStaticMarkup(<AdStrip banner={{ ...SPONSOR, videoUrl: "/campaign.mp4" }} />);
    expect(markup).toContain('data-banner-video="upload"');
    expect(markup).toContain('aria-label="Hide sponsored banner"');
    expect(markup).toContain('href="/loans#home-loan"');
    expect(markup).not.toContain("sm:grid-cols-");
    expect(markup).not.toContain(SPONSOR.subtitle!);
  });

  it("keeps sponsored copy out of the document outline", () => {
    // The strip sits above the hero, so a heading here would put an ad at the
    // top of the homepage's heading structure.
    const markup = renderToStaticMarkup(<AdStrip banner={SPONSOR} />);
    expect(markup).not.toMatch(/<h[1-6][\s>]/);
  });

  it("server-renders the complete ad without reveal layers or state", () => {
    const markup = renderToStaticMarkup(<AdStrip banner={SPONSOR} />);
    expect(markup).not.toContain("data-reveal");
    expect(markup).not.toContain("sponsor-curtain");
    expect(markup).not.toContain("<canvas");
    expect(markup).toContain(SPONSOR.subtitle);
    expect(markup).toContain('href="/loans#home-loan"');
  });

  it("shows one sponsor with no carousel affordances", () => {
    // Only one sponsor runs at a time -- the successor waits in the CMS
    // replacement queue -- so there is nothing to rotate between and no
    // arrows, dots or autoplay to build.
    const markup = renderToStaticMarkup(<AdStrip banner={SPONSOR} />);
    expect(markup).not.toContain("Previous slide");
    expect(markup).not.toContain("Next slide");
    expect(markup).not.toContain('aria-roledescription="carousel"');
  });

  it("opens an external sponsor CTA in a new tab and announces it", () => {
    const markup = renderToStaticMarkup(
      <AdStrip
        banner={{
          ...SPONSOR,
          cta: { label: "Compare plans", href: "https://partner.example/plans", external: true },
        }}
      />,
    );
    expect(markup).toContain('href="https://partner.example/plans"');
    expect(markup).toContain('target="_blank"');
    expect(markup).toContain('rel="noopener noreferrer"');
    expect(markup).toContain('<span class="sr-only"> (opens in a new tab)</span>');
  });

  it("keeps an internal sponsor CTA in the same tab", () => {
    const markup = renderToStaticMarkup(<AdStrip banner={SPONSOR} />);
    expect(markup).not.toContain('target="_blank"');
    expect(markup).not.toContain("opens in a new tab");
  });

  it("renders without a CTA or subtitle when the campaign omits them", () => {
    const bare: HeroBanner = { id: "sponsor-2", title: "A sponsor with no call to action" };
    const markup = renderToStaticMarkup(<AdStrip banner={bare} />);
    expect(markup).toContain("A sponsor with no call to action");
    expect(markup).not.toContain("<a ");
    expect(markup).not.toContain("<img ");
  });
});
