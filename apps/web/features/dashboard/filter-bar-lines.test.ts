import { describe, expect, it } from "vitest";

import { DEFAULT_LINE_OPTIONS, SHARED_LINE_OPTIONS } from "./filter-bar";

describe("department filter options", () => {
  it("offers only the two departments by default; the select adds All itself", () => {
    expect(DEFAULT_LINE_OPTIONS.map((option) => option.value)).toEqual(["loans", "real_estate"]);
  });

  it("keeps Both departments only for records that can target both", () => {
    expect(SHARED_LINE_OPTIONS.map((option) => option.value)).toEqual(["loans", "real_estate", "both"]);
  });
});
