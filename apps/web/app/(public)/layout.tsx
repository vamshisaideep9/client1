import type { ReactNode } from "react";

import { PublicPageMedia } from "@/components/live-website-media";
import { AnnouncementBanner } from "@/components/announcement-banner";
import { SiteFooter } from "@/components/site-footer";
import { ReferralCapture } from "@/components/referral-capture";
import { SiteHeader } from "@/components/site-header";
import { PublicChat } from "@/features/public/public-chat";
import { getPublishedServiceProducts } from "@/lib/financial-catalog";
import { SITE_WHATSAPP_HREF } from "@/lib/site";

// Site navigation shares Admin-controlled publication state. Individual CMS
// fetches retain their caches; the complete public page must not freeze links.
export const dynamic = "force-dynamic";

export default async function PublicLayout({ children }: { children: ReactNode }) {
  const products = (await getPublishedServiceProducts()).map(({ slug, label, category }) => ({ slug, label, category }));
  return (
    // `public-site` scopes the tablet header height (--site-header-h) used by
    // the two-row iPad header and the sticky bars/anchors beneath it.
    <div className="public-site">
      <a
        href="#main-content"
        className="fixed left-4 top-4 z-[100] -translate-y-24 rounded-md bg-brand-navy px-4 py-2 text-sm font-semibold text-white shadow-lg transition-transform focus:translate-y-0 focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 motion-reduce:transition-none"
      >
        Skip to main content
      </a>
      <ReferralCapture />
      <AnnouncementBanner />
      <SiteHeader products={products} />
      <main id="main-content" tabIndex={-1}>
        <PublicPageMedia />
        {children}
      </main>
      <SiteFooter products={products} />
      <PublicChat whatsappHref={SITE_WHATSAPP_HREF} />
    </div>
  );
}
