"use client";

import { useEffect, useState } from "react";
import { resolveClientApiBaseUrl } from "@/lib/api/base-url";

const base = resolveClientApiBaseUrl(process.env.NEXT_PUBLIC_API_BASE_URL, process.env.NODE_ENV);
const listeners = new Set<() => void>();
let stream: EventSource | undefined;
let clockOffset = 0;

export function mediaNow() {
  return Date.now() + clockOffset;
}

function notify() {
  listeners.forEach((listener) => listener());
}

let focusObserver: MutationObserver | undefined;

function watchFocusedMedia(event: FocusEvent) {
  focusObserver?.disconnect();
  const focused = event.target;
  if (!(focused instanceof HTMLElement)) return;
  const placement = focused.closest("[data-scheduled-media]");
  if (!placement) return;
  const main = focused.closest("main") ?? document.querySelector("main");
  if (!main) return;
  focusObserver = new MutationObserver(() => {
    if (placement.isConnected) return;
    focusObserver?.disconnect();
    if (document.activeElement === document.body && main.isConnected) {
      if (!main.hasAttribute("tabindex")) main.tabIndex = -1;
      main.focus({ preventScroll: true });
    }
  });
  focusObserver.observe(main, { childList: true, subtree: true });
}

function resume() {
  if (!document.hidden) notify();
}

/** All media slots on the page share a single credential-free change stream. */
export function observePublications(listener: () => void) {
  listeners.add(listener);
  if (listeners.size === 1) {
    if (typeof EventSource !== "undefined") {
      stream = new EventSource(base + "/api/v1/public/media-events");
      stream.onmessage = (event) => {
        const serverTime = Date.parse(event.data);
        if (Number.isFinite(serverTime)) clockOffset = serverTime - Date.now();
        notify();
      };
    }
    document.addEventListener("focusin", watchFocusedMedia);
    document.addEventListener("visibilitychange", resume);
    window.addEventListener("online", notify);
    window.addEventListener("pageshow", resume);
  }
  return () => {
    listeners.delete(listener);
    if (!listeners.size) {
      stream?.close();
      stream = undefined;
      focusObserver?.disconnect();
      document.removeEventListener("focusin", watchFocusedMedia);
      document.removeEventListener("visibilitychange", resume);
      window.removeEventListener("online", notify);
      window.removeEventListener("pageshow", resume);
    }
  };
}

export function useMediaExpiry(ends: (string | null | undefined)[]) {
  const deadline = Math.min(...ends.filter((end): end is string => !!end)
    .map(Date.parse).filter((time) => time > mediaNow()));
  const offset = clockOffset;
  const [, tick] = useState(0);
  useEffect(() => {
    const redraw = () => tick((count) => count + 1);
    const stop = observePublications(redraw);
    let timer: number | undefined;
    const wake = () => {
      const remaining = deadline - mediaNow();
      if (remaining <= 0) redraw();
      else timer = window.setTimeout(wake, Math.min(2_147_000_000, remaining + 1));
    };
    if (Number.isFinite(deadline)) wake();
    return () => { stop(); window.clearTimeout(timer); };
  }, [deadline, offset]);
  return mediaNow();
}

export async function fetchPublicMedia<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(base + path, { cache: "no-store", credentials: "omit", signal });
  if (!response.ok) {
    // Release the error body. Left unread, the request never finishes: it
    // holds a connection open and the page never reaches network idle.
    await response.body?.cancel().catch(() => undefined);
    throw new Error("Media unavailable");
  }
  return response.json() as Promise<T>;
}
