import { describe, expect, it } from "vitest";
import {
  debtTotals,
  disbursedTotal,
  hasReturn,
  loanIssues,
  type Disbursement,
} from "./loan-information";

const mixed: Disbursement = {
  product: "Loan",
  bank: "Bank",
  kind: "bt_fresh",
  rate: "8",
  tenure_months: 36,
  disbursed_on: "2026-01-02",
  bt_amount: "1000.10",
  direct_amount: "0.20",
  bt_cheque: "deposited",
  direct_cheque: "returned",
};
describe("private loan information", () => {
  it("uses paise for each loan and checks each cheque", () => {
    expect(disbursedTotal([mixed, mixed])).toBe("2000.60");
    expect(hasReturn([mixed])).toBe(true);
    expect(hasReturn([{ ...mixed, direct_cheque: "deposited" }])).toBe(false);
  });
  it("counts each credit card once", () => {
    const card = { kind: "cc", bank: "Bank", emi: "80.20", outstanding: "4000" } as const;
    expect(debtTotals([card, card])).toEqual({ emi: "160.40", outstanding: "8000.00" });
  });
  it("matches nested union errors to the account and input", () => {
    expect(
      loanIssues([
        { field: "information.debts.2.cc.emi", message: "Check the EMI" },
        { field: "information.employment.salaried.pin", message: "Enter the PIN" },
      ]),
    ).toEqual({
      "information.debts.2.emi": "Check the EMI",
      "information.employment.pin": "Enter the PIN",
    });
  });
});
