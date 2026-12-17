"use client";

import { useMemo } from "react";
import type { ApiResponse } from "@/lib/api/client";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

const mediaLinks = ["preview_url", "playback_url", "download_url"] as const;
type MediaRow = { id: string } & Partial<Record<typeof mediaLinks[number], string | null>>;

// S3 signs a new URL on every list read. Keep the same media element source
// while its object, response parameters and access window still match.
export function stableMediaUrl(previous: string, incoming: string, now = Date.now()): string {
  if (previous === incoming) return incoming;
  try {
    const old = new URL(previous);
    const next = new URL(incoming);
    if (old.origin !== next.origin || old.pathname !== next.pathname) return incoming;
    const signedAt = old.searchParams.get("X-Amz-Date");
    const match = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z$/.exec(signedAt ?? "");
    if (!match || !old.searchParams.has("X-Amz-Signature") || !next.searchParams.has("X-Amz-Signature")) return incoming;
    const start = Date.parse(`${match[1]}-${match[2]}-${match[3]}T${match[4]}:${match[5]}:${match[6]}Z`);
    const expires = start + Number(old.searchParams.get("X-Amz-Expires")) * 1000;
    if (!(expires > now + 15_000)) return incoming;
    for (const url of [old, next]) {
      for (const key of [...url.searchParams.keys()]) {
        if (/^x-amz-/i.test(key)) url.searchParams.delete(key);
      }
    }
    return old.search === next.search ? previous : incoming;
  } catch {
    return incoming;
  }
}

export function useWorkspaceMediaRead<T extends MediaRow>(
  read: (id: string) => Promise<ApiResponse<T[]>>,
  id = "",
  enabled = true,
) {
  const load = useMemo(() => {
    let previous = new Map<string, T>();
    return async () => {
      const result = await read(id);
      if (!result.ok) {
        previous.clear();
        return result;
      }
      const data = result.data.map(item => {
        const old = previous.get(item.id);
        if (!old) return item;
        const next = { ...item };
        for (const key of mediaLinks) {
          const before = old[key];
          const after = item[key];
          if (before && after) next[key] = stableMediaUrl(before, after);
        }
        return next;
      });
      previous = new Map(data.map(item => [item.id, item]));
      return { ...result, data };
    };
  }, [read, id]);
  return useWorkspaceRead(load, [load], { enabled });
}
