import { describe, expect, it } from "vitest";
import {
  amountInWords,
  deductionLabel,
  formatAmount,
  incentiveKindsFor,
  indianWords,
  payrollTotals,
  percentToBps,
  rupeesToPaise,
  tdsAmount,
} from "./payroll";

describe("amountInWords", () => {
  it("uses Indian numbering with and before the final tens", () => {
    expect(amountInWords(12_089_600)).toBe(
      "One Lakh Twenty Thousand Eight Hundred and Ninety Six Rupees only",
    );
  });

  it("adds paise when present", () => {
    expect(amountInWords(12_089_650)).toBe(
      "One Lakh Twenty Thousand Eight Hundred and Ninety Six Rupees and Fifty Paise only",
    );
    expect(amountInWords(5)).toBe("Zero Rupees and Five Paise only");
  });

  it("handles crores, round figures, singular and zero", () => {
    expect(indianWords(123_456_789)).toBe(
      "Twelve Crore Thirty Four Lakh Fifty Six Thousand Seven Hundred and Eighty Nine",
    );
    expect(indianWords(1_000_000_000)).toBe("One Hundred Crore");
    expect(indianWords(100_000)).toBe("One Lakh");
    expect(indianWords(1_005)).toBe("One Thousand and Five");
    expect(amountInWords(100)).toBe("One Rupee only");
    expect(amountInWords(0)).toBe("Zero Rupees only");
  });
});

describe("payroll totals", () => {
  it("computes gross, statutory deductions, half-up TDS and net", () => {
    const totals = payrollTotals({
      fixed: { Basic: 2_000_000 },
      awards: { prize: 50_000 },
      incentives: { performance_bonus: 100_000, petrol_allowance: 25_000 },
      deductions: { provident_fund: 180_000, gratuity: 0, tds: 1 },
      tdsBps: 1_000,
    });
    expect(totals.gross).toBe(2_175_000);
    expect(totals.deductions).toEqual({ provident_fund: 180_000, tds: 217_500 });
    expect(totals.net).toBe(2_175_000 - 397_500);
    expect(tdsAmount(12_345, 250)).toBe(309);
  });

  it("formats Indian grouping and validates inputs", () => {
    expect(formatAmount(13_000_000)).toBe("1,30,000.00");
    expect(rupeesToPaise("1800.5")).toBe(180_050);
    expect(rupeesToPaise("-1")).toBeNull();
    expect(percentToBps("10")).toBe(1_000);
    expect(percentToBps("101")).toBeNull();
    expect(deductionLabel("tds", 1_050)).toBe("TDS (10.5%)");
  });

  it("offers petrol allowance to Officers only", () => {
    expect(incentiveKindsFor("employee")).toContain("petrol_allowance");
    expect(incentiveKindsFor("telecaller")).not.toContain("petrol_allowance");
    expect(incentiveKindsFor("sub_admin")).not.toContain("petrol_allowance");
  });
});

describe("rebaseRequested", () => {
  it("adds newly accepted requests and keeps manager changes", async () => {
    const { rebaseRequested } = await import("./payroll");
    expect(
      rebaseRequested(
        { performance_bonus: 45_000, Arrears: 1_000 },
        { performance_bonus: 40_000 },
        { performance_bonus: 40_000, allowance: 5_000 },
      ),
    ).toEqual({ performance_bonus: 45_000, Arrears: 1_000, allowance: 5_000 });
    expect(rebaseRequested({ allowance: 5_000 }, { allowance: 5_000 }, {})).toEqual({});
  });
});
