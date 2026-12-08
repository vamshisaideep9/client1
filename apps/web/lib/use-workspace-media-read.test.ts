import { describe, expect, it } from "vitest";
import { stableMediaUrl } from "./use-workspace-media-read";

const media = "https://storage.example.test/bucket/photo.jpg";
const now = Date.UTC(2026, 11, 9, 9);
function signed(path: string, time: string, signature: string, disposition = "inline") {
  const url = new URL(path);
  url.searchParams.set("X-Amz-Date", time);
  url.searchParams.set("X-Amz-Signature", signature);
  url.searchParams.set("X-Amz-Expires", "300");
  url.searchParams.set("response-content-disposition", disposition);
  return url.toString();
}

describe("live attachment links", () => {
  const first = signed(media, "20261209T090000Z", "old");
  const next = signed(media, "20261209T090001Z", "new");

  it("keeps a playing object's URL across signature-only refreshes", () => {
    expect(stableMediaUrl(first, next, now + 1000)).toBe(first);
  });
  it("renews an expiring link and honors changed objects and response parameters", () => {
    expect(stableMediaUrl(first, next, now + 290_000)).toBe(next);
    for (const changed of [
      signed(media + ".webp", "20261209T090001Z", "new"),
      signed(media, "20261209T090001Z", "new", "attachment"),
      media,
    ]) expect(stableMediaUrl(first, changed, now)).toBe(changed);
  });
});
