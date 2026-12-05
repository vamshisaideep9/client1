import { startQueueRefresh, type QueueRefreshEnvironment } from "@/features/sub-admin/queue-refresh";

/**
 * Keeps a person's attendance in step across their devices: a login or
 * logout on the phone shows on the laptop (and the other way round) within
 * 30 s while the screen is visible, and at once when the tab regains focus
 * or becomes visible again. The timing rules are `startQueueRefresh`'s (one
 * read per return to the tab, nothing while hidden).
 */
export const ATTENDANCE_SYNC_MS = 30_000;

function browserEnvironment(): QueueRefreshEnvironment {
  return {
    doc: document,
    win: window,
    setInterval: (handler, ms) => window.setInterval(handler, ms),
    clearInterval: (id) => window.clearInterval(id as number),
    // Monotonic, so a device clock change cannot stall or double the reads.
    now: () => performance.now(),
  };
}

/** Starts the background sync; returns the cleanup. */
export function startAttendanceSync(
  refresh: () => void,
  env: QueueRefreshEnvironment = browserEnvironment(),
): () => void {
  return startQueueRefresh(refresh, ATTENDANCE_SYNC_MS, env);
}
