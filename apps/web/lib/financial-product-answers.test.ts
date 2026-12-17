import { describe, expect, it } from "vitest";

import {
  fieldCells,
  integerRangeMessage,
  isOutsideRange,
  productAnswerServerErrors,
} from "./financial-product-answers";

type Field = { key: string; input_type: "text" | "integer" | "textarea" | "multi_select"; beside_previous?: boolean };

const field = (key: string, extra: Partial<Field> = {}): Field => ({ key, input_type: "integer", ...extra });
const keys = (cells: Field[][]) => cells.map((cell) => cell.map((item) => item.key));

describe("fieldCells", () => {
  const years = field("work_experience_years");
  const months = field("work_experience_months", { beside_previous: true });

  it("puts a field set beside the previous one in the same row", () => {
    expect(keys(fieldCells([field("city", { input_type: "text" }), years, months, field("amount")], () => true))).toEqual([
      ["city"],
      ["work_experience_years", "work_experience_months"],
      ["amount"],
    ]);
  });

  it("lets a field stand alone when its partner is hidden", () => {
    expect(keys(fieldCells([years, months], (item) => item.key !== "work_experience_years"))).toEqual([
      ["work_experience_months"],
    ]);
    expect(keys(fieldCells([years, months], (item) => item.key !== "work_experience_months"))).toEqual([
      ["work_experience_years"],
    ]);
  });

  it("keeps rows to two fields and never pairs a full-width field", () => {
    const third = field("third", { beside_previous: true });
    expect(keys(fieldCells([years, months, third], () => true))).toEqual([
      ["work_experience_years", "work_experience_months"],
      ["third"],
    ]);
    const notes = field("notes", { input_type: "textarea" });
    expect(keys(fieldCells([notes, months], () => true))).toEqual([["notes"], ["work_experience_months"]]);
    expect(keys(fieldCells([years, field("notes", { input_type: "multi_select", beside_previous: true })], () => true))).toEqual([
      ["work_experience_years"],
      ["notes"],
    ]);
  });
});

describe("whole-number bounds", () => {
  it("words a range like the server", () => {
    expect(integerRangeMessage({ label: "Months", min_value: 0, max_value: 11 })).toBe("Months must be between 0 and 11.");
    expect(integerRangeMessage({ label: "Count", min_value: 2 })).toBe("Count must be 2 or more.");
    expect(integerRangeMessage({ label: "Count", max_value: 3 })).toBe("Count must be 3 or less.");
    expect(integerRangeMessage({ label: "Count" })).toBeNull();
  });

  it("treats 0 as a real bound", () => {
    const months = { label: "Months", min_value: 0, max_value: 11 };
    expect([0, 11].map((value) => isOutsideRange(months, value))).toEqual([false, false]);
    expect([12, -1].map((value) => isOutsideRange(months, value))).toEqual([true, true]);
    expect(isOutsideRange({ label: "Count", min_value: null, max_value: null }, 5)).toBe(false);
  });
});

describe("productAnswerServerErrors", () => {
  it("places each located issue under its shown input and keeps the rest for a toast", () => {
    const shown = new Set(["date_of_birth", "work_experience_months"]);
    expect(
      productAnswerServerErrors(
        [
          { field: "answers.work_experience_months", message: "Total Work Experience (Months) must be between 0 and 11." },
          { field: "answers.work_experience_months", message: "A second message for the same field." },
          { field: "answers.date_of_birth", message: "Date of Birth must correspond to an age between 18 and 100." },
          { field: "answers", message: "The form contains fields that are no longer available." },
          { field: "answers.hidden_field", message: "Hidden Field is not applicable." },
        ],
        shown,
      ),
    ).toEqual({
      fieldErrors: {
        work_experience_months: "Total Work Experience (Months) must be between 0 and 11.",
        date_of_birth: "Date of Birth must correspond to an age between 18 and 100.",
      },
      unmapped: ["The form contains fields that are no longer available.", "Hidden Field is not applicable."],
    });
  });

  it("returns nothing for a response without issues", () => {
    expect(productAnswerServerErrors(undefined, new Set())).toEqual({ fieldErrors: {}, unmapped: [] });
  });
});
