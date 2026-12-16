import { describe, expect, it } from "vitest";
import {
  amountInWords,
  deductionLabel,
  formatAmount,
  REQUEST_KINDS,
  indianWords,
  payrollTotals,
  orderedDeductions,
  payslipDeductions,
  payslipEarnings,
  percentToBps,
  rateAmount,
  rupeesToPaise,
  tdsAmount,
} from "./payroll";

describe("amountInWords", () => {
  it("uses Indian numbering with and before the final tens", () => {
    expect(amountInWords(12_089_600)).toBe(
      "Rupees One Lakh Twenty Thousand Eight Hundred and Ninety Six Only",
    );
  });

  it("adds paise when present", () => {
    expect(amountInWords(12_089_650)).toBe(
      "Rupees One Lakh Twenty Thousand Eight Hundred and Ninety Six and Fifty Paise Only",
    );
    expect(amountInWords(1_234_567_89)).toBe(
      "Rupees Twelve Lakh Thirty Four Thousand Five Hundred and Sixty Seven and Eighty Nine Paise Only",
    );
  });

  it("names amounts under one rupee in paise alone", () => {
    expect(amountInWords(0)).toBe("Rupees Zero Only");
    expect(amountInWords(1)).toBe("One Paisa Only");
    expect(amountInWords(5)).toBe("Five Paise Only");
    expect(amountInWords(99)).toBe("Ninety Nine Paise Only");
    expect(amountInWords(100)).toBe("Rupees One Only");
    expect(amountInWords(101)).toBe("Rupees One and One Paisa Only");
  });

  it("handles lakhs, crores and large values", () => {
    expect(amountInWords(100_000_00)).toBe("Rupees One Lakh Only");
    expect(amountInWords(1_00_00_000_00)).toBe("Rupees One Crore Only");
    expect(amountInWords(99_99_99_999_99)).toBe(
      "Rupees Ninety Nine Crore Ninety Nine Lakh Ninety Nine Thousand Nine Hundred and Ninety Nine and Ninety Nine Paise Only",
    );
    // 1,23,45,67,89,012.50: crores above a hundred recurse in the same system.
    expect(amountInWords(1_23_45_67_89_012_50)).toBe(
      "Rupees Twelve Thousand Three Hundred and Forty Five Crore Sixty Seven Lakh Eighty Nine Thousand and Twelve and Fifty Paise Only",
    );
    expect(amountInWords(-150)).toBe("Minus Rupees One and Fifty Paise Only");
    expect(amountInWords(12.6)).toBe("Thirteen Paise Only");
  });

  it("handles crores, round figures and zero in whole words", () => {
    expect(indianWords(123_456_789)).toBe(
      "Twelve Crore Thirty Four Lakh Fifty Six Thousand Seven Hundred and Eighty Nine",
    );
    expect(indianWords(1_000_000_000)).toBe("One Hundred Crore");
    expect(indianWords(100_000)).toBe("One Lakh");
    expect(indianWords(1_005)).toBe("One Thousand and Five");
    expect(indianWords(0)).toBe("Zero");
  });
});

describe("payslip line order", () => {
  it("orders earnings as the client's payslip and keeps a zero base salary", () => {
    const lines = [
      { key: "salary:Basic", paid: 0 },
      { key: "salary:Conveyance", paid: 10 },
      { key: "contest_prize", paid: 3 },
      { key: "other:Festival bonus", paid: 4 },
      { key: "performance_bonus", paid: 2 },
      { key: "allowance", paid: 5 },
      { key: "mobile_allowance", paid: 6, group: "special_allowance" },
      { key: "house_rent_allowance", paid: 7, group: "special_allowance" },
      { key: "petrol_allowance", paid: 0, group: "special_allowance" },
      { key: "advance", paid: 8 },
    ];
    expect(payslipEarnings(lines).map((line) => line.key)).toEqual([
      "salary:Basic",
      "salary:Conveyance",
      "mobile_allowance",
      "house_rent_allowance",
      "allowance",
      "other:Festival bonus",
      "performance_bonus",
      "contest_prize",
      "advance",
    ]);
  });

  it("orders deductions as the client's payslip and drops zero lines", () => {
    const keys = [
      "provident_fund",
      "gratuity",
      "professional_tax",
      "esi",
      "tds",
      "gst",
      "income_tax",
      "advance_recovery",
      "other:Canteen",
    ];
    const lines = [...keys.map((key) => ({ key, paid: 1 })), { key: "other:Zero", paid: 0 }];
    expect(payslipDeductions(lines).map((line) => line.key)).toEqual([
      "professional_tax",
      "provident_fund",
      "gratuity",
      "esi",
      "tds",
      "gst",
      "advance_recovery",
      "income_tax",
      "other:Canteen",
    ]);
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

  it("lets Team Managers request petrol allowance for every payroll role", () => {
    expect(REQUEST_KINDS).toEqual(["performance_bonus", "allowance", "petrol_allowance"]);
  });

  it("adds ESI, GST, income tax, the advance and its recovery like the API", () => {
    const totals = payrollTotals({
      fixed: { Basic: 2_000_000, house_rent_allowance: 500_000 },
      awards: { award: 100_000 },
      incentives: { performance_bonus: 33_333 },
      deductions: {
        provident_fund: 180_000,
        professional_tax: 20_000,
        income_tax: 150_000,
        tds: 1,
        gst: 2,
        advance_recovery: 3,
      },
      advances: { "adv-1": 1_000_000 },
      recoveries: { "adv-0": 250_000 },
      tdsBps: 1_000,
      esiBps: 75,
      gstBps: 1_800,
    });
    // Same figures as test_payroll_components_calculation.py.
    expect(totals.rateBase).toBe(2_633_333);
    expect(totals.gross).toBe(3_633_333);
    expect(totals.deductions).toEqual({
      provident_fund: 180_000,
      professional_tax: 20_000,
      income_tax: 150_000,
      esi: 19_750,
      tds: 263_333,
      gst: 474_000,
      advance_recovery: 250_000,
    });
    expect(totals.net).toBe(totals.gross - totals.totalDeductions);
    expect(rateAmount(12_345, 250)).toBe(309);
  });

  it("keeps a fixed ESI amount unless a rate applies and labels rates", () => {
    expect(
      payrollTotals({ fixed: { Basic: 1_000_000 }, deductions: { esi: 7_500 } }).deductions,
    ).toEqual({
      esi: 7_500,
    });
    expect(
      payrollTotals({ fixed: { Basic: 1_000_000 }, deductions: { esi: 7_500 }, esiBps: 100 })
        .deductions,
    ).toEqual({ esi: 10_000 });
    expect(deductionLabel("esi")).toBe("ESI");
    expect(deductionLabel("esi", { esiBps: 75 })).toBe("ESI (0.75%)");
    expect(deductionLabel("gst", { gstBps: 1_800 })).toBe("GST (18%)");
    expect(deductionLabel("income_tax")).toBe("Income Tax");
    expect(deductionLabel("advance_recovery")).toBe("Advance Recovery");
    expect(
      orderedDeductions({ Canteen: 1, advance_recovery: 2, tds: 3, provident_fund: 4, esi: 5 }).map(
        ([key]) => key,
      ),
    ).toEqual(["provident_fund", "esi", "tds", "advance_recovery", "Canteen"]);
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
