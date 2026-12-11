import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { AppNotification } from "@/lib/notifications";
import { notificationHref } from "@/lib/notification-href";

import { linkedRecordId } from "./linked-record";
import { NotificationLink } from "./notification-link";
import { NotificationPreviewList } from "./notification-preview-list";

const LEAD = "11111111-2222-4333-8444-555555555555";

describe("notificationHref", () => {
  it.each([
    `/dashboard/leads/${LEAD}`,
    `/dashboard/admin-leads?lead=${LEAD}`,
    `/dashboard/team?team=${LEAD}&section=work&lead=${LEAD}`,
    "/dashboard/support?ticket=abc",
  ])("keeps a same-origin destination: %s", (href) => {
    expect(notificationHref(href)).toBe(href);
  });

  it.each([null, undefined, "", "https://attacker.example", "//attacker.example", "/\\attacker.example", "javascript:alert(1)"])(
    "drops an unsafe or missing destination: %s",
    (href) => {
      expect(notificationHref(href)).toBeNull();
    },
  );
});

describe("linkedRecordId", () => {
  it("accepts a canonical UUID, in lower case", () => {
    expect(linkedRecordId(LEAD)).toBe(LEAD);
    expect(linkedRecordId(LEAD.toUpperCase())).toBe(LEAD);
  });

  it.each([null, undefined, "", "1", "../admin", `${LEAD}/x`, `${LEAD} `, "11111111-2222-4333-8444-55555555555g"])(
    "ignores anything else: %s",
    (raw) => {
      expect(linkedRecordId(raw)).toBeNull();
    },
  );
});

describe("NotificationLink", () => {
  it("links a safe destination", () => {
    const html = renderToStaticMarkup(
      <NotificationLink href={`/dashboard/leads/${LEAD}`}>Open lead</NotificationLink>,
    );
    expect(html).toContain(`href="/dashboard/leads/${LEAD}"`);
    expect(html).toContain("Open lead");
  });

  it("renders the fallback, not a link, for an unsafe destination", () => {
    const html = renderToStaticMarkup(
      <NotificationLink href="//attacker.example" fallback={<span>Plain</span>}>
        Open
      </NotificationLink>,
    );
    expect(html).not.toContain("<a");
    expect(html).toContain("Plain");
  });
});

function notification(id: string, href: string | null): AppNotification {
  return {
    id,
    type: "lead_assigned",
    title: `Title ${id}`,
    body: `Body ${id}`,
    href,
    readAt: null,
    createdAt: "2026-12-03T10:00:00Z",
  };
}

describe("NotificationPreviewList", () => {
  it("makes rows with a destination clickable and leaves the rest as text", () => {
    const html = renderToStaticMarkup(
      <NotificationPreviewList
        notifications={[notification("a", `/dashboard/leads/${LEAD}`), notification("b", null)]}
      />,
    );
    expect(html.match(/<a /g)?.length).toBe(1);
    expect(html).toContain(`href="/dashboard/leads/${LEAD}"`);
    expect(html).toContain("Title b");
  });
});
