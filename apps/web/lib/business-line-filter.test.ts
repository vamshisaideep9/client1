import { describe, expect, it } from "vitest";

import { businessLineFilter } from "./business-line-filter";

describe("businessLineFilter()", () => {
  it("passes a single department through", () => {
    expect(businessLineFilter("loans")).toBe("loans");
    expect(businessLineFilter("real_estate")).toBe("real_estate");
  });

  it("treats all, both, empty and unknown values as no filter", () => {
    for (const value of ["all", "both", "", "LOANS", "anything", null, undefined]) {
      expect(businessLineFilter(value)).toBeUndefined();
    }
  });
});
