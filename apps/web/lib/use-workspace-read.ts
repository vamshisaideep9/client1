"use client";

import * as React from "react";
import type { ApiResponse } from "@/lib/api/client";
import { observeWorkspaceUpdates } from "@/lib/workspace-updates";

export type ReadState<T> =
  | { status: "loading" }
  | { status: "ready"; data: T }
  | { status: "error"; error: string; code: number | null };

/** Re-read a mounted private view. Stale requests cannot cross a filter, line or record change. */
export function useWorkspaceRead<T>(
  read: () => Promise<ApiResponse<T>>,
  deps: React.DependencyList,
  { live = true, enabled = true } = {},
) {
  // The caller lists the identifiers and filters captured by the read.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = React.useCallback(read, deps);
  const [snapshot, setSnapshot] = React.useState<{ load: typeof load; state: ReadState<T> }>();
  const refresh = React.useRef<() => Promise<void>>(async () => {});
  const retry = React.useCallback(() => refresh.current(), []);

  React.useEffect(() => {
    if (!enabled) {
      setSnapshot(undefined);
      return;
    }
    let active = true;
    let current: Promise<void> | undefined;
    let lastData: string | undefined;
    const run = async () => {
      const result = await load();
      if (!active) return;
      if (result.ok) {
        const serialized = JSON.stringify(result.data);
        if (serialized === lastData && lastData !== undefined) return;
        lastData = serialized;
        setSnapshot({ load, state: { status: "ready", data: result.data } });
      } else {
        if (lastData !== undefined && (result.status === 0 || result.status === 429 || result.status >= 500)) return;
        lastData = undefined;
        setSnapshot({ load, state: { status: "error", error: result.error, code: result.status } });
      }
    };
    const check = () => {
      if (!current) {
        current = run().finally(() => { current = undefined; });
      }
      return current;
    };
    // A write may complete during an older read. Reconcile once after that read.
    refresh.current = () => current ? current.then(() => active ? check() : undefined) : check();
    void check();
    const stop = live ? observeWorkspaceUpdates("leads", check) : undefined;
    return () => { active = false; stop?.(); refresh.current = async () => {}; };
  }, [load, live, enabled]);

  const state: ReadState<T> = enabled && snapshot?.load === load ? snapshot.state : { status: "loading" };
  return {
    state, retry, status: state.status,
    data: state.status === "ready" ? state.data : null,
    error: state.status === "error" ? state.error : null,
    errorStatus: state.status === "error" ? state.code : null,
  };
}
