import { isSafeLocalHref } from "@/lib/safe-local-href";

/**
 * Where a notification opens, or null when it has no safe destination. The
 * bell, the Notifications page, the role home previews and the service worker
 * (`public/sw.js`, which repeats `isSafeLocalHref`) all follow the stored
 * href, so one notification opens the same record wherever it is clicked.
 */
export function notificationHref(href: string | null | undefined): string | null {
  return typeof href === "string" && href !== "" && isSafeLocalHref(href) ? href : null;
}
