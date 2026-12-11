"use client";

import * as React from "react";
import { Bell, ChevronRight } from "lucide-react";

import type { AppNotification } from "@/lib/notifications";

import { NotificationLink } from "./notification-link";
import { useOptionalNotifications } from "./notifications-provider";

/**
 * The short notification list on the Telecaller and Officer homes. Each row
 * opens the record it is about, exactly like the bell (round 4), and marks
 * the notification read on the way.
 */
export function NotificationPreviewList({ notifications }: { notifications: readonly AppNotification[] }) {
  const feed = useOptionalNotifications();
  return (
    <ul className="space-y-1" aria-label="Recent notifications">
      {notifications.map((n) => {
        const content = (
          <>
            <Bell className="mt-0.5 h-4 w-4 shrink-0 text-text-secondary" aria-hidden="true" />
            <span className="min-w-0 flex-1">
              <span className="block font-medium text-text-primary">{n.title}</span>
              <span className="block text-text-secondary">{n.body}</span>
            </span>
          </>
        );
        return (
          <li key={n.id}>
            <NotificationLink
              href={n.href}
              onOpen={() => {
                if (!n.readAt) void feed?.markRead(n.id);
              }}
              className="-mx-2 flex min-h-11 items-start gap-2 rounded-lg px-2 py-1.5 text-sm transition-colors hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              fallback={<div className="flex items-start gap-2 py-1.5 text-sm">{content}</div>}
            >
              {content}
              <ChevronRight className="mt-0.5 h-4 w-4 shrink-0 text-text-secondary" aria-hidden="true" />
            </NotificationLink>
          </li>
        );
      })}
    </ul>
  );
}
