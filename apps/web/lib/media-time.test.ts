import { describe, expect, it } from "vitest";
import { instantFromIST, timeInputIST } from "./media-time";

describe("media schedule IST inputs", () => {
  it("round trips seconds across UTC midnight", () => {
    const start = instantFromIST("2026-12-09T00:00:01");
    expect(start).toBe("2026-12-08T18:30:01.000Z");
    expect(timeInputIST(start)).toBe("2026-12-09T00:00:01");
  });

  it("preserves unbounded schedules", () => {
    expect(instantFromIST("")).toBeNull();
    expect(timeInputIST(null)).toBe("");
  });
});
