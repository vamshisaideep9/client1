"use client";

import * as React from "react";

import { useAuth } from "@/components/auth/session-provider";
import { sessionSubject } from "@/lib/auth";
import { observeWorkspaceUpdates } from "@/lib/workspace-updates";
import {
  getNotifications,
  getUnreadCount,
  markAllNotificationsRead,
  markNotificationRead,
} from "@/lib/notifications";
import {
  markAllNotificationsReadInSnapshot,
  markNotificationReadInSnapshot,
  replaceNotificationItems,
  type NotificationSnapshot,
} from "@/lib/notification-state";

type FeedStatus = "idle" | "loading" | "ready" | "error";

type NotificationsContextValue = NotificationSnapshot & {
  feedStatus: FeedStatus;
  feedError: string | null;
  feedErrorStatus: number | null;
  observeFeed: () => () => void;
  refreshNotifications: () => Promise<void>;
  markRead: (id: string) => Promise<boolean>;
  markAllRead: () => Promise<boolean>;
};

const NotificationsContext = React.createContext<NotificationsContextValue | null>(null);

const EMPTY_SNAPSHOT: NotificationSnapshot = { items: [], unreadCount: 0 };

export function NotificationsProvider({ children }: { children: React.ReactNode }) {
  const { session } = useAuth();
  const subject = session && sessionSubject(session.accessToken);
  return <RecipientNotifications key={subject}>{children}</RecipientNotifications>;
}

function RecipientNotifications({ children }: { children: React.ReactNode }) {
  const [snapshot, setSnapshot] = React.useState<NotificationSnapshot>(EMPTY_SNAPSHOT);
  // Keep confirmed server state separate from outstanding read actions. A failed
  // request removes only its own optimistic change, even when "read all" overlaps it.
  const confirmed = React.useRef(EMPTY_SNAPSHOT);
  const pending = React.useRef(new Map<string, string>());
  const pendingAll = React.useRef<string | null>(null);
  const [feedStatus, setFeedStatus] = React.useState<FeedStatus>("idle");
  const [feedError, setFeedError] = React.useState<string | null>(null);
  const [feedErrorStatus, setFeedErrorStatus] = React.useState<number | null>(null);
  const hasFeed = React.useRef(false);
  const observers = React.useRef(0);
  const generation = React.useRef(0);
  const fetching = React.useRef(false);
  const startedFeed = React.useRef(false);
  const active = React.useRef(true);

  const publish = React.useCallback(() => {
    let visible = confirmed.current;
    if (pendingAll.current) {
      visible = markAllNotificationsReadInSnapshot(visible, pendingAll.current);
    } else {
      for (const [id, at] of pending.current) {
        visible = markNotificationReadInSnapshot(visible, id, at);
      }
    }
    setSnapshot(visible);
  }, []);

  const refreshNotifications = React.useCallback(async function refresh() {
    if (!active.current || fetching.current || pending.current.size || pendingAll.current) return;
    const needsFeed = observers.current > 0;
    const version = generation.current;
    fetching.current = true;
    if (needsFeed && !startedFeed.current) {
      startedFeed.current = true;
      setFeedStatus("loading");
    }
    try {
      const [count, feed] = await Promise.all([
        getUnreadCount(),
        needsFeed ? getNotifications() : null,
      ]);
      if (version !== generation.current || !active.current) return;
      const denied = [count, feed].find(result => result && !result.ok &&
        (result.status === 401 || result.status === 403));
      if (denied && !denied.ok) {
        confirmed.current = EMPTY_SNAPSHOT;
        hasFeed.current = false;
        setFeedStatus("error");
        setFeedError(denied.error);
        setFeedErrorStatus(denied.status);
        publish();
        return;
      }
      let next = confirmed.current;
      if (count.ok && count.data !== next.unreadCount) next = { ...next, unreadCount: count.data };
      if (feed?.ok) {
        next = replaceNotificationItems(next, feed.data);
        hasFeed.current = true;
        setFeedStatus("ready");
        setFeedError(null);
        setFeedErrorStatus(null);
      } else if (feed && !hasFeed.current) {
        setFeedStatus("error");
        setFeedError(feed.error);
        setFeedErrorStatus(feed.status);
      }
      if (next !== confirmed.current) {
        confirmed.current = next;
        publish();
      }
    } finally {
      fetching.current = false;
      // A preview may have opened during a count-only check, or a pending
      // write may have invalidated the response while this request was running.
      if ((!needsFeed && observers.current > 0) || version !== generation.current) void refresh();
    }
  }, [publish]);

  React.useEffect(() => {
    active.current = true;
    void refreshNotifications();
    const stop = observeWorkspaceUpdates("notifications", refreshNotifications);
    return () => {
      active.current = false;
      stop();
    };
  }, [refreshNotifications]);

  const observeFeed = React.useCallback(() => {
    observers.current++;
    void refreshNotifications();
    return () => { observers.current--; };
  }, [refreshNotifications]);

  const markRead = React.useCallback(async (id: string) => {
    if (pending.current.has(id) || pendingAll.current ||
        confirmed.current.items.find(item => item.id === id)?.readAt) return true;
    generation.current++;
    pending.current.set(id, new Date().toISOString());
    publish();
    const result = await markNotificationRead(id);
    pending.current.delete(id);
    if (!active.current) return result.ok;
    if (result.ok) {
      const next = markNotificationReadInSnapshot(confirmed.current, id, result.data.readAt ?? new Date().toISOString());
      confirmed.current = { ...next, items: next.items.map(item => item.id === id ? result.data : item) };
    }
    publish();
    void refreshNotifications();
    return result.ok;
  }, [publish, refreshNotifications]);

  const markAllRead = React.useCallback(async () => {
    if (pendingAll.current) return true;
    generation.current++;
    const at = new Date().toISOString();
    pendingAll.current = at;
    publish();
    const result = await markAllNotificationsRead();
    pendingAll.current = null;
    if (!active.current) return result.ok;
    if (result.ok) confirmed.current = markAllNotificationsReadInSnapshot(confirmed.current, at);
    publish();
    void refreshNotifications();
    return result.ok;
  }, [publish, refreshNotifications]);

  const value = React.useMemo<NotificationsContextValue>(
    () => ({
      ...snapshot,
      feedStatus,
      feedError,
      feedErrorStatus,
      observeFeed,
      refreshNotifications,
      markRead,
      markAllRead,
    }),
    [
      feedError,
      feedErrorStatus,
      feedStatus,
      observeFeed,
      markAllRead,
      markRead,
      refreshNotifications,
      snapshot,
    ],
  );

  return <NotificationsContext.Provider value={value}>{children}</NotificationsContext.Provider>;
}

export function useNotifications(): NotificationsContextValue {
  const value = React.useContext(NotificationsContext);
  if (!value) throw new Error("useNotifications must be used within NotificationsProvider.");
  return value;
}

/** The provider when one is mounted (the dashboard shell), else null. */
export function useOptionalNotifications(): NotificationsContextValue | null {
  return React.useContext(NotificationsContext);
}
