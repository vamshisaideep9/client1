"use client";

import * as React from "react";
import { useEffect, useState } from "react";
import Image from "next/image";
import { usePathname, useRouter } from "next/navigation";
import type { components } from "@contracts/generated/schema";
import { BannerVideo } from "@/components/banner-video";
import { fetchPublicMedia, observePublications, useMediaExpiry } from "@/lib/live-media";
import { isAllowedAssetUrl } from "@/lib/allowed-asset-url";
import { WEBSITE_PAGES, websiteKeyPath } from "@/lib/website-content";

type Media = components["schemas"]["WebsiteMediaRead"];

export function WebsiteMediaSlot({ documentKey }: { documentKey: string }) {
  const [items, setItems] = useState<Media[]>([]);
  useEffect(() => {
    let controller: AbortController | undefined;
    const refresh = () => {
      controller?.abort();
      controller = new AbortController();
      void fetchPublicMedia<Media[]>("/api/v1/public/website-content/media/" + websiteKeyPath(documentKey), controller.signal)
        .then(setItems).catch(() => {});
    };
    refresh();
    const stop = observePublications(refresh);
    return () => { stop(); controller?.abort(); };
  }, [documentKey]);
  const now = useMediaExpiry(items.map(item => item.ends_at));
  return <>{items.map((item, index) => {
    if (item.ends_at && Date.parse(item.ends_at) <= now) return null;
    if (item.kind !== "youtube" && !isAllowedAssetUrl(item.source)) return null;
    return <figure data-scheduled-media key={item.kind + item.source + index} className="relative mx-auto my-4 aspect-video max-w-5xl overflow-hidden rounded-xl">
      {item.kind === "image" ? <Image fill sizes="(max-width: 1024px) 100vw, 1024px" src={item.source} alt={item.label} className="h-full w-full object-contain" />
        : <BannerVideo className="absolute inset-0" title={item.label} videoUrl={item.kind === "video" ? item.source : undefined}
            youtubeId={item.kind === "youtube" ? item.source : undefined} />}
    </figure>;
  })}</>;
}

export function PublicPageMedia() {
  const path = usePathname();
  const router = useRouter();
  // Property cards and gallery data are server rendered. RSC refresh preserves
  // the document and client state while replacing their live inventory.
  useEffect(() => {
    if (path !== "/" && !path.startsWith("/real-estate")) return;
    return observePublications(() => router.refresh());
  }, [router, path]);
  let keys: string[] = [];
  if (path === "/") keys = ["page/home", "page/home-closing"];
  else if (path === "/about") keys = ["page/about", "page/success-stories", "page/milestones"];
  else if (path.startsWith("/knowledge/")) keys = ["article/" + path.split("/").pop()];
  else if (("page" + path) in WEBSITE_PAGES || /^\/(loans|calculators)\/[a-z0-9-]+$/.test(path)) keys = ["page" + path];
  return <>{keys.map(key => <WebsiteMediaSlot key={key} documentKey={key} />)}</>;
}
