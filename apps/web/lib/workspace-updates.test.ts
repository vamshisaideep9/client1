import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { notifyWorkspaceWrite, observeWorkspaceUpdates } from "./workspace-updates";

let stop: (() => void) | undefined;
let doc: EventTarget & { hidden: boolean };
let network: { onLine: boolean };
beforeEach(() => {
  vi.useFakeTimers();
  doc = Object.assign(new EventTarget(), { hidden: false });
  network = { onLine: true };
  vi.stubGlobal("document", doc);
  vi.stubGlobal("navigator", network);
  vi.stubGlobal("window", Object.assign(new EventTarget(), { setInterval, clearInterval }));
});
afterEach(() => {
  stop?.();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("skips hidden and offline intervals and refreshes immediately on return", () => {
  vi.stubGlobal("BroadcastChannel", undefined);
  const refresh = vi.fn();
  stop = observeWorkspaceUpdates("leads", refresh);
  doc.hidden = true;
  vi.advanceTimersByTime(2000);
  doc.hidden = false;
  network.onLine = false;
  vi.advanceTimersByTime(1000);
  expect(refresh).not.toHaveBeenCalled();
  network.onLine = true;
  window.dispatchEvent(new Event("online"));
  vi.advanceTimersByTime(1000);
  expect(refresh).toHaveBeenCalledTimes(2);
  stop();
  vi.advanceTimersByTime(1000);
  expect(refresh).toHaveBeenCalledTimes(2);
});

it("sends only topic names, and browser messaging restrictions never fail a saved edit", () => {
  const postMessage = vi.fn();
  vi.stubGlobal("BroadcastChannel", class { postMessage = postMessage; close() {} });
  notifyWorkspaceWrite("/api/v1/agent/leads/private-record-id");
  expect(postMessage.mock.calls).toEqual([["leads"], ["notifications"]]);
  vi.stubGlobal("BroadcastChannel", class { constructor() { throw new Error("Disabled"); } });
  const refresh = vi.fn();
  stop = observeWorkspaceUpdates("leads", refresh);
  expect(() => notifyWorkspaceWrite("/api/v1/agent/leads/private-record-id")).not.toThrow();
  expect(refresh).toHaveBeenCalledOnce();
});
