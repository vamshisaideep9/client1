import { describe, expect, it } from "vitest";

import {
  financialYearLabel,
  isAvailablePeriod,
  isoWeek,
  periodEnd,
  periodLabel,
  periodStart,
  shiftPeriod,
  todayIst,
} from "@/lib/statement-period";

describe("statement periods", () => {
  it("reads today in India, not in the browser's time zone", () => {
    // 18:30 UTC is midnight in India.
    expect(todayIst(new Date("2026-11-30T18:29:59Z"))).toBe("2026-11-30");
    expect(todayIst(new Date("2026-11-30T18:30:00Z"))).toBe("2026-12-01");
  });

  it("starts weeks on Monday, months on the 1st and years on 1 April", () => {
    expect(periodStart("week", "2026-12-06")).toBe("2026-11-30"); // a Sunday
    expect(periodStart("week", "2026-11-30")).toBe("2026-11-30"); // a Monday
    expect(periodStart("month", "2026-11-17")).toBe("2026-11-01");
    expect(periodStart("year", "2027-03-31")).toBe("2026-04-01");
    expect(periodStart("year", "2027-04-01")).toBe("2027-04-01");
  });

  it("moves between periods across month and year boundaries", () => {
    expect(shiftPeriod("week", "2026-12-28", 1)).toBe("2027-01-04");
    expect(shiftPeriod("week", "2026-11-30", -1)).toBe("2026-11-23");
    expect(shiftPeriod("month", "2026-12-01", 1)).toBe("2027-01-01");
    expect(shiftPeriod("month", "2026-01-01", -1)).toBe("2025-12-01");
    expect(shiftPeriod("year", "2026-04-01", -1)).toBe("2025-04-01");
    expect(periodEnd("month", "2028-02-01")).toBe("2028-02-29");
    expect(periodEnd("year", "2026-04-01")).toBe("2027-03-31");
    expect(periodEnd("week", "2026-11-30")).toBe("2026-12-06");
  });

  it("labels ISO weeks, months and financial years like the API", () => {
    expect(isoWeek("2025-12-29")).toEqual({ week: 1, year: 2026 });
    expect(isoWeek("2027-01-01")).toEqual({ week: 53, year: 2026 });
    expect(periodLabel("week", "2026-11-30")).toBe("Week 49, 2026 (30 Nov 2026 – 6 Dec 2026)");
    expect(periodLabel("week", "2025-12-29")).toBe("Week 1, 2026 (29 Dec 2025 – 4 Jan 2026)");
    expect(periodLabel("month", "2026-11-01")).toBe("November 2026");
    expect(periodLabel("year", "2026-04-01")).toBe("FY 2026-27");
    expect(financialYearLabel("2100-01-15")).toBe("FY 2099-00");
  });

  it("offers only periods the API accepts", () => {
    expect(isAvailablePeriod("2026-12-01", "2026-12-04")).toBe(true);
    expect(isAvailablePeriod("2027-01-01", "2026-12-04")).toBe(false);
    expect(isAvailablePeriod("1999-04-01", "2026-12-04")).toBe(false);
  });
});
