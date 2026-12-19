import { afterEach, describe, expect, it, vi } from "vitest";

import { registerTokenGetter } from "@/lib/api/client";
import {
  CONFIRM_ATTEMPTS,
  decideTeamBanner,
  teamBannerFileError,
  uploadTeamBannerMedia,
  withdrawTeamBanner,
} from "@/lib/team-banners-api";

const MEDIA_ID = "30000000-0000-4000-8000-000000000001";
const MEDIA = {
  id: MEDIA_ID,
  kind: "image",
  content_type: "image/png",
  bytes: 1024,
  duration_seconds: null,
  width: 1600,
  height: 900,
  preview_url: "http://localhost:9000/private/team-banners/a/image.png?X-Amz-Signature=x",
  media_expires_in: 300,
};

function json(status: number, body: unknown): Response {
  return { ok: status >= 200 && status < 300, status, text: async () => JSON.stringify(body) } as unknown as Response;
}

function file(type: string, size = 1024, name = "banner"): File {
  return new File([new Uint8Array(size)], name, { type });
}

afterEach(() => {
  vi.unstubAllGlobals();
  registerTokenGetter(() => null);
});

describe("teamBannerFileError", () => {
  it("rejects the wrong type or an oversized file before uploading", () => {
    expect(teamBannerFileError(file("image/gif"), "image")).toBe("Choose a JPEG, PNG or WebP image.");
    expect(teamBannerFileError(file("image/png", 5 * 1024 * 1024 + 1), "image")).toBe("Images can be at most 5 MB.");
    expect(teamBannerFileError(file("video/quicktime"), "video")).toBe("Choose an MP4 video.");
    expect(teamBannerFileError(file("video/mp4", 20 * 1024 * 1024 + 1), "video")).toBe("Videos can be at most 20 MB.");
    expect(teamBannerFileError(file("image/webp"), "image")).toBeNull();
  });
});

describe("uploadTeamBannerMedia", () => {
  it("presigns, posts the file to storage, then confirms", async () => {
    registerTokenGetter(() => "token");
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        calls.push(`${init?.method ?? "GET"} ${url}`);
        if (url.endsWith("/media/upload-url")) {
          expect(JSON.parse(String(init?.body))).toEqual({ content_type: "image/png", byte_size: 1024 });
          return json(200, {
            media_id: MEDIA_ID,
            upload_url: "http://localhost:9000/bucket",
            fields: { key: "private/team-banners/staging/x", policy: "p" },
            max_bytes: 5 * 1024 * 1024,
            expires_in: 300,
          });
        }
        if (url === "http://localhost:9000/bucket") {
          const form = init?.body as FormData;
          expect([...form.keys()]).toEqual(["key", "policy", "file"]);
          return { ok: true, status: 204 } as Response;
        }
        expect(JSON.parse(String(init?.body))).toEqual({ media_id: MEDIA_ID });
        return json(201, MEDIA);
      }),
    );
    const stages: string[] = [];
    const result = await uploadTeamBannerMedia(file("image/png"), "image", { onStage: (stage) => stages.push(stage) });
    expect(result).toEqual({ ok: true, media: MEDIA });
    expect(stages).toEqual(["uploading", "processing"]);
    expect(calls).toEqual([
      "POST http://localhost:8000/api/v1/team-banners/media/upload-url",
      "POST http://localhost:9000/bucket",
      "POST http://localhost:8000/api/v1/team-banners/media",
    ]);
  });

  it("refuses an MP4 longer than 60 seconds without uploading it", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const stages: string[] = [];
    const result = await uploadTeamBannerMedia(file("video/mp4"), "video", {
      onStage: (stage) => stages.push(stage),
      readDuration: async () => 61,
    });
    expect(result).toEqual({
      ok: false,
      error: "Videos can be up to 60 seconds. Trim it or use a YouTube link instead.",
    });
    expect(stages).toEqual(["checking"]);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("keeps confirming while a long video is still being checked", async () => {
    const responses = [json(200, {
      media_id: MEDIA_ID, upload_url: "http://localhost:9000/bucket", fields: {}, max_bytes: 1, expires_in: 300,
    }), { ok: true, status: 204 } as Response, null, json(409, { detail: "This upload is already being checked." }), json(201, { ...MEDIA, kind: "video" })];
    vi.stubGlobal("fetch", vi.fn(async () => {
      const next = responses.shift();
      if (next === null) throw new TypeError("timed out");
      return next;
    }));
    const wait = vi.fn(async () => {});
    const result = await uploadTeamBannerMedia(file("video/mp4"), "video", { wait, readDuration: async () => 42 });
    expect(result).toMatchObject({ ok: true, media: { kind: "video" } });
    expect(wait).toHaveBeenCalledTimes(2);
  });

  it("reports a rejected upload and gives up after the retry budget", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      url.endsWith("/upload-url")
        ? json(200, { media_id: MEDIA_ID, upload_url: "http://localhost:9000/bucket", fields: {}, max_bytes: 1, expires_in: 300 })
        : url.startsWith("http://localhost:9000")
          ? ({ ok: true, status: 204 } as Response)
          : json(422, { detail: "Upload a JPEG, PNG or WebP image of up to 5 MB." }),
    ));
    expect(await uploadTeamBannerMedia(file("image/jpeg"), "image")).toEqual({
      ok: false,
      error: "Upload a JPEG, PNG or WebP image of up to 5 MB.",
      rejected: true,
    });

    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      url.endsWith("/upload-url")
        ? json(200, { media_id: MEDIA_ID, upload_url: "http://localhost:9000/bucket", fields: {}, max_bytes: 1, expires_in: 300 })
        : url.startsWith("http://localhost:9000")
          ? ({ ok: true, status: 204 } as Response)
          : json(409, { detail: "This upload is already being checked." }),
    ));
    const wait = vi.fn(async () => {});
    const result = await uploadTeamBannerMedia(file("image/jpeg"), "image", { wait });
    expect(result).toMatchObject({ ok: false, error: expect.stringMatching(/still being checked/) });
    expect(wait).toHaveBeenCalledTimes(CONFIRM_ATTEMPTS - 1);
  });
});

describe("decisions", () => {
  it("sends the expected version, and a trimmed note only when there is one", async () => {
    const bodies: unknown[] = [];
    const urls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      urls.push(url);
      bodies.push(JSON.parse(String(init?.body)));
      return json(200, {});
    }));
    await decideTeamBanner("b1", { approve: true, expectedVersion: 4, note: "  " });
    await decideTeamBanner("b1", { approve: false, expectedVersion: 4, note: " Use the new logo. " });
    await withdrawTeamBanner("b1", 5);
    expect(urls.map((url) => url.replace("http://localhost:8000", ""))).toEqual([
      "/api/v1/team-banners/b1/approve",
      "/api/v1/team-banners/b1/reject",
      "/api/v1/team-banners/b1/withdraw",
    ]);
    expect(bodies).toEqual([
      { expected_version: 4, note: null },
      { expected_version: 4, note: "Use the new logo." },
      { expected_version: 5 },
    ]);
  });
});
