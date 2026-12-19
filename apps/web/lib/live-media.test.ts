import { afterEach, describe, expect, it, vi } from "vitest";

import { fetchPublicMedia } from "@/lib/live-media";

describe("fetchPublicMedia", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  // An unread error body keeps the request open, so public pages with a media
  // slot never reached network idle when the media document was missing.
  it("releases the body of an unavailable response before rejecting", async () => {
    const response = new Response("<html>Not found</html>", { status: 404 });
    const cancel = vi.spyOn(response.body!, "cancel");
    vi.stubGlobal("fetch", vi.fn(async () => response));

    await expect(fetchPublicMedia("/api/v1/public/website-content/media/page/calculators/emi"))
      .rejects.toThrow("Media unavailable");
    expect(cancel).toHaveBeenCalledTimes(1);
  });

  it("returns the published media without cancelling a successful body", async () => {
    const response = new Response(JSON.stringify([{ position: 0 }]), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
    const cancel = vi.spyOn(response.body!, "cancel");
    const fetchMock = vi.fn(async () => response);
    vi.stubGlobal("fetch", fetchMock);

    await expect(fetchPublicMedia("/api/v1/public/website-content/media/page/home")).resolves.toEqual([{ position: 0 }]);
    expect(cancel).not.toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringMatching(/\/api\/v1\/public\/website-content\/media\/page\/home$/),
      expect.objectContaining({ cache: "no-store", credentials: "omit" }),
    );
  });
});
