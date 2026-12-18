import { describe, expect, it } from "vitest";

import {
  LEAD_PROGRESS_FILTER_VALUES,
  LEAD_PROGRESS_LABEL,
  LEAD_PROGRESS_VALUES,
  NEEDS_REVIEW_FILTER,
  leadProgressFilterLabel,
  leadProgressFilterOptions,
  leadProgressLabel,
  leadProgressTone,
  matchesLeadProgress,
} from "./lead-progress";

describe("lead progress labels (round 6 S10b)", () => {
  it("names every value the API sends with the client's words", () => {
    expect(LEAD_PROGRESS_VALUES.map((value) => LEAD_PROGRESS_LABEL[value])).toEqual([
      "New",
      "Assigned",
      "Re-assigned",
      "Re-submitted",
      "Open",
      "Under Process",
      "Converted",
      "Not Converted",
    ]);
  });

  it("returns null for a missing or unknown value instead of a raw key", () => {
    expect(leadProgressLabel("under_process")).toBe("Under Process");
    expect(leadProgressLabel(null)).toBeNull();
    expect(leadProgressLabel(undefined)).toBeNull();
    expect(leadProgressLabel("closed")).toBeNull();
    expect(leadProgressTone("closed")).toBe("neutral");
  });

  it("colours outcomes: converted success, not converted danger, in process warning", () => {
    expect(leadProgressTone("converted")).toBe("success");
    expect(leadProgressTone("not_converted")).toBe("danger");
    expect(leadProgressTone("under_process")).toBe("warning");
    expect(leadProgressTone("open")).toBe("info");
    expect(leadProgressTone("new")).toBe("neutral");
  });
});

describe("lead progress filter", () => {
  const rows = [
    { id: "a", lead_progress: "open", needs_review: false },
    { id: "b", lead_progress: "under_process", needs_review: true },
    { id: "c", lead_progress: "not_converted", needs_review: false },
    { id: "d", lead_progress: "converted" },
  ];
  const ids = (filter: string) => rows.filter((row) => matchesLeadProgress(row, filter)).map((row) => row.id);

  it("keeps every row while unfiltered", () => {
    expect(ids("all")).toEqual(["a", "b", "c", "d"]);
  });

  it("matches one progress value", () => {
    expect(ids("not_converted")).toEqual(["c"]);
    expect(ids("under_process")).toEqual(["b"]);
  });

  it("matches the needs-review flag, never a missing one", () => {
    expect(ids(NEEDS_REVIEW_FILTER)).toEqual(["b"]);
  });

  it("offers Needs review only where asked (Team Manager and Admin)", () => {
    expect(leadProgressFilterOptions(false).map((option) => option.value)).not.toContain(NEEDS_REVIEW_FILTER);
    expect(leadProgressFilterOptions(true).at(-1)).toEqual({ value: NEEDS_REVIEW_FILTER, label: "Needs review" });
    expect(LEAD_PROGRESS_FILTER_VALUES).toContain("all");
  });

  it("labels the active filter chip", () => {
    expect(leadProgressFilterLabel("open")).toBe("Open");
    expect(leadProgressFilterLabel(NEEDS_REVIEW_FILTER)).toBe("Needs review");
    expect(leadProgressFilterLabel("all")).toBeNull();
  });
});
