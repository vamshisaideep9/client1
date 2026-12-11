"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, ChevronLeft, ChevronRight, Megaphone, Pause, Play } from "lucide-react";

import { BannerVideo } from "@/components/banner-video";
import { Button } from "@/components/ui/button";
import { LoadingRegion } from "@/components/ui/loading-region";
import { Skeleton } from "@/components/ui/skeleton";
import { observePublications, useMediaExpiry } from "@/lib/live-media";
import { isSafeLocalHref } from "@/lib/safe-local-href";
import {
  FEED_REFRESH_MIN_SECONDS,
  autoAdvanceDelay,
  feedRefreshDelayMs,
  isDisplayableFeedItem,
  liveFeedItems,
  nextIndex,
  previousIndex,
  slideMediaUrl,
} from "@/lib/team-banner-carousel";
import { getTeamBannerFeed, type TeamBannerFeedItem } from "@/lib/team-banners-api";
import { cn } from "@/lib/utils";

// Same outer frame as the personalized placements below it.
const WRAP = "mx-auto mb-6 w-full max-w-[1440px] px-4 sm:px-6 lg:px-8";
const CARD = "overflow-hidden rounded-2xl border border-border bg-card shadow-sm";
// One composition for every slide: 16:9 media (full-bleed for video), the copy
// beside it from lg and beneath it on phones. Nothing is drawn over the media.
const SLIDE_GRID = "grid min-w-0 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]";
const MEDIA_FRAME = "relative aspect-video w-full overflow-hidden bg-muted";
const COPY = "flex min-w-0 flex-col justify-center gap-2 p-4 sm:p-5 lg:px-7";
const HEADER = "flex min-h-[3.25rem] flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-1 sm:px-4";

function motionAllowedNow(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const connection = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
  return !reduced && !connection?.saveData;
}

/**
 * Team banners on a staff or Agent dashboard home (round 5, items 2 and 3).
 *
 * The feed carries display fields only and 300-second signed media links, so
 * it is fetched again a minute before they expire and whenever the media clock
 * (shared change stream) signals a publication boundary. Any failure hides the
 * carousel quietly; nothing is logged in the browser.
 */
export function TeamBannerCarousel() {
  const [items, setItems] = React.useState<TeamBannerFeedItem[] | null>(null);

  React.useEffect(() => {
    let live = true;
    let timer: number | undefined;
    let sequence = 0;
    let expiresAt = 0;
    const load = async () => {
      window.clearTimeout(timer);
      const request = ++sequence;
      const result = await getTeamBannerFeed();
      if (!live || request !== sequence) return;
      if (result.ok) {
        expiresAt = Date.now() + result.data.media_expires_in * 1000;
        setItems(result.data.items.filter(isDisplayableFeedItem));
      } else if (Date.now() >= expiresAt - 15_000) {
        // The links in hand are dead or about to be: show nothing, not broken media.
        setItems([]);
      }
      timer = window.setTimeout(
        () => void load(),
        result.ok ? feedRefreshDelayMs(result.data.media_expires_in) : FEED_REFRESH_MIN_SECONDS * 1000,
      );
    };
    void load();
    const stop = observePublications(() => void load());
    return () => {
      live = false;
      window.clearTimeout(timer);
      stop();
    };
  }, []);

  const now = useMediaExpiry(items?.map((item) => item.ends_at) ?? []);
  return <TeamBannerFeedState items={items} now={now} />;
}

/** Loading shows the skeleton; an empty or fully expired feed renders nothing. */
export function TeamBannerFeedState({ items, now }: { items: TeamBannerFeedItem[] | null; now: number }) {
  if (items === null) return <TeamBannerCarouselSkeleton />;
  const visible = liveFeedItems(items, now);
  if (!visible.length) return null;
  return <TeamBannerCarouselView items={visible} />;
}

/** Sized like the loaded carousel so its arrival does not move the page. */
export function TeamBannerCarouselSkeleton() {
  return (
    <LoadingRegion label="Loading team updates" className={WRAP}>
      <div className={CARD}>
        <div className={HEADER}>
          <Skeleton className="h-4 w-32" />
        </div>
        <div className={SLIDE_GRID}>
          <Skeleton className="aspect-video w-full rounded-none" />
          <div className={cn(COPY, "gap-3")}>
            <Skeleton className="h-6 w-3/4" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-2/3" />
          </div>
        </div>
      </div>
    </LoadingRegion>
  );
}

function SlideCta({ item }: { item: TeamBannerFeedItem }) {
  const path = item.cta_path?.trim() ?? "";
  const label = item.cta_label?.trim() ?? "";
  // The API only stores in-app paths; re-checked so the browser fails closed.
  if (!path || !label || !isSafeLocalHref(path)) return null;
  return (
    <Button asChild size="sm" className="mt-1 w-fit">
      <Link href={path}>
        {label}
        <ArrowRight aria-hidden="true" />
      </Link>
    </Button>
  );
}

function SlideMedia({
  item,
  url,
  onEnded,
  onStarted,
}: {
  item: TeamBannerFeedItem;
  url: string | null;
  onEnded: () => void;
  onStarted: () => void;
}) {
  if (item.media_kind === "image") {
    if (!url) return null;
    // A short-lived signed link on the asset origin; next/image would cache
    // every re-signed URL as a new image.
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={url} alt="" decoding="async" className="absolute inset-0 h-full w-full object-contain" />;
  }
  return (
    // Click capture marks a YouTube facade as started (the click that loads it),
    // after which the carousel waits for the video to end.
    <div className="absolute inset-0" onClickCapture={item.media_kind === "youtube" ? onStarted : undefined}>
      <BannerVideo
        youtubeId={item.media_kind === "youtube" ? item.youtube_video_id ?? undefined : undefined}
        videoUrl={item.media_kind === "video" ? url ?? undefined : undefined}
        title={item.title}
        active
        onEnded={onEnded}
        className="absolute inset-0"
      />
    </div>
  );
}

/**
 * The rotating view. WAI-ARIA carousel pattern: the rotation control comes
 * first, slides are labelled "n of m", rotation holds while the pointer or
 * keyboard focus is inside, and slide changes are announced politely only
 * when the carousel is not rotating by itself (that is, when the viewer moved
 * it). Reduced motion and Save-Data turn off autoplay and auto-advance.
 */
export function TeamBannerCarouselView({ items }: { items: TeamBannerFeedItem[] }) {
  const regionRef = React.useRef<HTMLElement>(null);
  const activeSlideRef = React.useRef<HTMLDivElement>(null);
  const [activeId, setActiveId] = React.useState(items[0]?.id ?? "");
  const [paused, setPaused] = React.useState(false);
  const [hovering, setHovering] = React.useState(false);
  const [focused, setFocused] = React.useState(false);
  const [motionAllowed, setMotionAllowed] = React.useState(false);
  const [endedId, setEndedId] = React.useState<string | null>(null);
  const [startedId, setStartedId] = React.useState<string | null>(null);
  const [pinned, setPinned] = React.useState<{ id: string; url: string | null } | null>(null);

  const count = items.length;
  const found = items.findIndex((item) => item.id === activeId);
  const index = found >= 0 ? found : 0;
  const active = items[index];
  // Keep the active slide's link for as long as it stays active (see slideMediaUrl).
  if (active && pinned?.id !== active.id) setPinned({ id: active.id, url: active.media_url });

  React.useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setMotionAllowed(motionAllowedNow());
    sync();
    media.addEventListener("change", sync);
    return () => media.removeEventListener("change", sync);
  }, []);

  const show = (target: number) => {
    const next = items[target];
    if (!next || next.id === active?.id) return;
    // The outgoing slide becomes inert; keep keyboard focus in the carousel.
    if (activeSlideRef.current?.contains(document.activeElement)) {
      regionRef.current?.focus({ preventScroll: true });
    }
    setEndedId(null);
    setStartedId(null);
    setActiveId(next.id);
  };
  const showRef = React.useRef(show);
  React.useEffect(() => {
    showRef.current = show;
  });

  const interacting = hovering || focused;
  const delay = autoAdvanceDelay({
    count,
    kind: active?.media_kind,
    paused,
    interacting,
    motionAllowed,
    ended: Boolean(active) && endedId === active?.id,
    started: Boolean(active) && startedId === active?.id,
  });
  React.useEffect(() => {
    if (delay === null) return;
    const timer = window.setTimeout(() => showRef.current(nextIndex(index, count)), delay);
    return () => window.clearTimeout(timer);
  }, [delay, index, count, active?.id]);

  const rotating = count > 1 && motionAllowed && !paused && !interacting;

  function onKeyDown(event: React.KeyboardEvent<HTMLElement>) {
    if (count < 2 || event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.key === "ArrowRight") {
      event.preventDefault();
      show(nextIndex(index, count));
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      show(previousIndex(index, count));
    }
  }

  return (
    <div className={WRAP}>
      <section
        ref={regionRef}
        tabIndex={-1}
        aria-roledescription="carousel"
        aria-label="Team updates"
        data-team-banner-carousel=""
        onKeyDown={onKeyDown}
        onPointerEnter={() => setHovering(true)}
        onPointerLeave={() => setHovering(false)}
        onFocus={() => setFocused(true)}
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setFocused(false);
        }}
        className={cn(CARD, "focus:outline-none")}
      >
        <div className={HEADER}>
          <h2 className="flex min-w-0 items-center gap-2 text-sm font-semibold text-brand-heading">
            <Megaphone className="h-4 w-4 shrink-0 text-brand-link" aria-hidden="true" />
            Team updates
          </h2>
          {count > 1 ? (
            <div className="flex items-center gap-0.5">
              {motionAllowed ? (
                <Button
                  type="button"
                  size="icon"
                  variant="ghost"
                  onClick={() => setPaused((value) => !value)}
                  aria-label={paused ? "Play banners" : "Pause banners"}
                  title={paused ? "Play banners" : "Pause banners"}
                  data-carousel-rotation={paused ? "paused" : "playing"}
                >
                  {paused ? <Play aria-hidden="true" /> : <Pause aria-hidden="true" />}
                </Button>
              ) : null}
              <Button
                type="button"
                size="icon"
                variant="ghost"
                onClick={() => show(previousIndex(index, count))}
                aria-label="Previous banner"
                title="Previous banner"
              >
                <ChevronLeft aria-hidden="true" />
              </Button>
              <span data-slide-counter aria-hidden="true" className="min-w-10 text-center text-xs font-medium tabular-nums text-text-secondary">
                {index + 1}/{count}
              </span>
              <Button
                type="button"
                size="icon"
                variant="ghost"
                onClick={() => show(nextIndex(index, count))}
                aria-label="Next banner"
                title="Next banner"
              >
                <ChevronRight aria-hidden="true" />
              </Button>
            </div>
          ) : null}
        </div>
        {/* All slides share one grid cell so the tallest copy sets the height:
            moving between slides never shifts the page. Only the active slide
            loads media; the others are invisible and inert. */}
        <div className="grid" aria-live={rotating ? "off" : "polite"}>
          {items.map((item, slide) => {
            const current = slide === index;
            return (
              <div
                key={item.id}
                ref={current ? activeSlideRef : undefined}
                role="group"
                aria-roledescription="slide"
                aria-label={`${slide + 1} of ${count}`}
                aria-hidden={current ? undefined : true}
                inert={current ? undefined : true}
                data-banner-media={item.media_kind}
                data-slide-current={current ? "" : undefined}
                className={cn(SLIDE_GRID, "[grid-area:1/1]", !current && "invisible")}
              >
                <div className={MEDIA_FRAME}>
                  {current ? (
                    <SlideMedia
                      item={item}
                      url={slideMediaUrl(item, pinned)}
                      onEnded={() => setEndedId(item.id)}
                      onStarted={() => setStartedId(item.id)}
                    />
                  ) : null}
                </div>
                <div className={COPY}>
                  <h3 className="font-heading text-lg font-semibold leading-snug text-brand-heading [overflow-wrap:anywhere]">
                    {item.title}
                  </h3>
                  {item.body ? (
                    <p className="text-sm leading-6 text-text-secondary [overflow-wrap:anywhere]">{item.body}</p>
                  ) : null}
                  <SlideCta item={item} />
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
