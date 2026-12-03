import { describe, expect, it } from "vitest";

import { matchesAnyRecordRef, matchesRecordRef, parseRecordRef, recordRefLabel } from "./record-ref";

describe("parseRecordRef", () => {
  it.each(["LN-00000123", "ln-123", "Ln-0123", "LN 123", "LN123", " 00000123 "])(
    "reads %j as number 123",
    (value) => {
      expect(parseRecordRef(value)?.digits).toBe("123");
    },
  );

  it("names the prefix when one is given", () => {
    expect(parseRecordRef("re-9")).toEqual({ prefix: "RE", digits: "9" });
    expect(parseRecordRef("CC 00000012")).toEqual({ prefix: "CC", digits: "12" });
    expect(parseRecordRef("in12")).toEqual({ prefix: "IN", digits: "12" });
    expect(parseRecordRef("12")).toEqual({ prefix: null, digits: "12" });
  });

  it("keeps numbers past 2^53 exact", () => {
    expect(parseRecordRef("LN-900719925474099312")?.digits).toBe("900719925474099312");
  });

  it.each(["", "  ", "LN-", "LN-0", "0", "-5", "LN--12", "LD-123", "AB-123", "LN-12a", "1".repeat(19), null, undefined])(
    "rejects %j",
    (value) => {
      expect(parseRecordRef(value)).toBeNull();
    },
  );
});

describe("matchesRecordRef", () => {
  it("matches the same record in any tolerant form", () => {
    expect(matchesRecordRef("ln-123", "LN-00000123")).toBe(true);
    expect(matchesRecordRef("LN 123", "LN-00000123")).toBe(true);
    expect(matchesRecordRef("123", "LN-00000123")).toBe(true);
    expect(matchesRecordRef("cc-7", "CC-00000007")).toBe(true);
  });

  it("never matches another prefix, a partial number or a missing reference", () => {
    expect(matchesRecordRef("RE-123", "LN-00000123")).toBe(false);
    expect(matchesRecordRef("IN-7", "CC-00000007")).toBe(false);
    expect(matchesRecordRef("LD-123", "LN-00000123")).toBe(false);
    expect(matchesRecordRef("12", "LN-00000123")).toBe(false);
    expect(matchesRecordRef("personal", "LN-00000123")).toBe(false);
    expect(matchesRecordRef("123", null)).toBe(false);
  });

  it("matches one reference of a grouped payout", () => {
    expect(matchesAnyRecordRef("re-2", ["LN-00000004", "RE-00000002"])).toBe(true);
    expect(matchesAnyRecordRef("LN-00000002", ["LN-00000004", "RE-00000002"])).toBe(false);
    expect(matchesAnyRecordRef("LN-1", undefined)).toBe(false);
  });
});

describe("recordRefLabel", () => {
  it("names the kind of record", () => {
    expect(recordRefLabel("LN-00000001")).toBe("Loan ref");
    expect(recordRefLabel("RE-00000001")).toBe("Deal ref");
    expect(recordRefLabel("CC-00000001")).toBe("Card ref");
    expect(recordRefLabel("IN-00000001")).toBe("Insurance ref");
    expect(recordRefLabel(null)).toBe("Ref");
  });
});
