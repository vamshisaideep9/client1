"use client";

import * as React from "react";

import type { ApiResponse } from "@/lib/api/client";

// Radix unmounts an inactive tab, so every Analytics tab switch used to
// refetch its report, charts and filter option lists and flash skeletons.
// This cache keeps what the page has already read, keyed by the request, for
// as long as the Analytics page is open. It lives in the page (not the module)
// so nothing outlives the page or carries over to another sign-in.

/** A report read within this long is shown without asking the API again. */
export const REPORT_FRESH_MS = 60_000;
const MAX_ENTRIES = 100;

type Entry = { value: unknown; at: number };

export class ReportCache {
  private readonly entries = new Map<string, Entry>();

  constructor(private readonly limit = MAX_ENTRIES) {}

  get<T>(key: string): { value: T; at: number } | undefined {
    const entry = this.entries.get(key);
    return entry ? { value: entry.value as T, at: entry.at } : undefined;
  }

  set(key: string, value: unknown, at = Date.now()): void {
    this.entries.delete(key);
    this.entries.set(key, { value, at });
    // Map keeps insertion order, so the first key is the least recently stored.
    while (this.entries.size > this.limit) {
      const oldest = this.entries.keys().next().value;
      if (oldest === undefined) break;
      this.entries.delete(oldest);
    }
  }

  get size(): number {
    return this.entries.size;
  }
}

const ReportCacheContext = React.createContext<ReportCache | null>(null);

export function ReportCacheProvider({ children }: { children: React.ReactNode }) {
  const [cache] = React.useState(() => new ReportCache());
  return <ReportCacheContext.Provider value={cache}>{children}</ReportCacheContext.Provider>;
}

function useReportCache(): ReportCache | null {
  return React.useContext(ReportCacheContext);
}

/**
 * One report read. A response this page already holds is shown at once:
 * within REPORT_FRESH_MS it is not asked for again, and an older one is
 * refreshed in the background without a loading state. `key` must identify
 * the request completely (the request query string does). A request id drops
 * responses a newer key superseded.
 */
export function useReportRequest<T>(key: string, fetcher: () => Promise<ApiResponse<T>>) {
  const cache = useReportCache();
  const [state, setState] = React.useState<{
    data: T | null;
    /** The request `data` answers; while a new key loads, the previous data stays on screen. */
    dataKey: string | null;
    loading: boolean;
    error: string | null;
  }>(() => {
    const hit = cache?.get<T>(key);
    return { data: hit?.value ?? null, dataKey: hit ? key : null, loading: !hit, error: null };
  });
  const requestIdRef = React.useRef(0);

  const load = React.useCallback(
    async (force = false) => {
      const requestId = ++requestIdRef.current;
      const hit = cache?.get<T>(key);
      if (hit && !force) {
        setState({ data: hit.value, dataKey: key, loading: false, error: null });
        if (Date.now() - hit.at < REPORT_FRESH_MS) return;
      } else {
        // Keep the previous data on screen while the new read is in flight.
        setState((current) => ({ ...current, loading: true, error: null }));
      }
      const res = await fetcher();
      if (requestId !== requestIdRef.current) return;
      if (res.ok) {
        cache?.set(key, res.data);
        setState({ data: res.data, dataKey: key, loading: false, error: null });
      } else {
        setState((current) => ({ ...current, loading: false, error: res.error }));
      }
    },
    // `key` encodes everything `fetcher` sends.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [key, cache],
  );

  React.useEffect(() => {
    void load();
  }, [load]);

  const reload = React.useCallback(() => load(true), [load]);
  const { dataKey, ...rest } = state;
  return { ...rest, current: dataKey === key && !state.loading, reload };
}

/**
 * A filter option list (agents, telecallers, products, banks), read once per
 * key while the page is open. A null key loads nothing; a failed read
 * (`load` resolving null) is not cached, so the next mount tries again.
 */
export function useCachedOptions<T>(
  key: string | null,
  load: () => Promise<T | null>,
): { value: T | undefined; loading: boolean } {
  const cache = useReportCache();
  const [loaded, setLoaded] = React.useState<{ key: string; value: T | null } | null>(null);

  React.useEffect(() => {
    if (key === null) return;
    if (cache?.get<T>(key)) return;
    let active = true;
    void load().then((value) => {
      if (!active) return;
      if (value !== null) cache?.set(key, value);
      setLoaded({ key, value });
    });
    return () => {
      active = false;
    };
    // `key` encodes everything `load` reads.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, cache]);

  if (key === null) return { value: undefined, loading: false };
  const cached = cache?.get<T>(key);
  if (cached) return { value: cached.value, loading: false };
  if (loaded?.key === key) return { value: loaded.value ?? undefined, loading: false };
  return { value: undefined, loading: true };
}
