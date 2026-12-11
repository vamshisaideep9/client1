import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { QueueRefreshEnvironment } from "@/features/sub-admin/queue-refresh";
import { ATTENDANCE_SYNC_MS, startAttendanceSync } from "./attendance-sync";

/** A page with fake timers: the real interval and clock functions, faked by Vitest. */
function fakePage() {
  const doc = Object.assign(new EventTarget(), { visibilityState: "visible" as DocumentVisibilityState });
  const win = new EventTarget();
  const env: QueueRefreshEnvironment = {
    doc,
    win,
    setInterval: (handler, ms) => setInterval(handler, ms),
    clearInterval: (id) => clearInterval(id as ReturnType<typeof setInterval>),
    now: () => Date.now(),
  };
  return { env, doc, win };
}

describe("attendance sync across devices", () => {
  beforeEach(() => { vi.useFakeTimers(); });
  afterEach(() => { vi.useRealTimers(); });

  it("re-reads every 30 s while the screen is visible", () => {
    const page = fakePage();
    const refresh = vi.fn();
    startAttendanceSync(refresh, page.env);
    vi.advanceTimersByTime(ATTENDANCE_SYNC_MS - 1);
    expect(refresh).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(refresh).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(ATTENDANCE_SYNC_MS * 2);
    expect(refresh).toHaveBeenCalledTimes(3);
  });

  it("stays quiet while hidden and re-reads once on coming back", () => {
    const page = fakePage();
    const refresh = vi.fn();
    startAttendanceSync(refresh, page.env);
    page.doc.visibilityState = "hidden";
    page.doc.dispatchEvent(new Event("visibilitychange"));
    vi.advanceTimersByTime(ATTENDANCE_SYNC_MS * 3);
    expect(refresh).not.toHaveBeenCalled();

    page.doc.visibilityState = "visible";
    page.doc.dispatchEvent(new Event("visibilitychange"));
    page.win.dispatchEvent(new Event("focus"));
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("re-reads when the window regains focus", () => {
    const page = fakePage();
    const refresh = vi.fn();
    startAttendanceSync(refresh, page.env);
    vi.advanceTimersByTime(5_000);
    page.win.dispatchEvent(new Event("focus"));
    expect(refresh).toHaveBeenCalledTimes(1);
    // A second focus straight after is the same return to the tab.
    page.win.dispatchEvent(new Event("focus"));
    expect(refresh).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(3_000);
    page.win.dispatchEvent(new Event("focus"));
    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("leaves no interval or listener behind after cleanup", () => {
    const page = fakePage();
    const refresh = vi.fn();
    const stop = startAttendanceSync(refresh, page.env);
    expect(vi.getTimerCount()).toBe(1);
    stop();
    expect(vi.getTimerCount()).toBe(0);
    vi.advanceTimersByTime(ATTENDANCE_SYNC_MS * 2);
    page.win.dispatchEvent(new Event("focus"));
    page.doc.dispatchEvent(new Event("visibilitychange"));
    expect(refresh).not.toHaveBeenCalled();
  });

  it("runs one interval per screen even when started and stopped repeatedly", () => {
    const page = fakePage();
    const refresh = vi.fn();
    for (let index = 0; index < 3; index += 1) startAttendanceSync(refresh, page.env)();
    const stop = startAttendanceSync(refresh, page.env);
    expect(vi.getTimerCount()).toBe(1);
    vi.advanceTimersByTime(ATTENDANCE_SYNC_MS);
    expect(refresh).toHaveBeenCalledTimes(1);
    stop();
  });
});
