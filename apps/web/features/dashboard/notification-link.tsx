"use client";

import * as React from "react";
import Link from "next/link";

import { notificationHref } from "@/lib/notification-href";

/**
 * One notification row's link: the record it is about when its href is a safe
 * same-origin path, otherwise `fallback` (plain content, or a button that
 * only marks it read). `onOpen` runs on a click (`"click"`) or a middle click
 * (`"middle"`, a new tab), which is where callers mark the notification read.
 */
export function NotificationLink({
  href,
  onOpen,
  className,
  fallback,
  children,
}: {
  href: string | null | undefined;
  onOpen?: (how: "click" | "middle") => void;
  className?: string;
  fallback?: React.ReactNode;
  children: React.ReactNode;
}) {
  const target = notificationHref(href);
  if (!target) return <>{fallback ?? children}</>;
  return (
    <Link
      href={target}
      className={className}
      onClick={() => onOpen?.("click")}
      onAuxClick={(event) => {
        if (event.button === 1) onOpen?.("middle");
      }}
    >
      {children}
    </Link>
  );
}
