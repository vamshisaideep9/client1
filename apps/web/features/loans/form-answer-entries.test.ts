import { describe, expect, it } from "vitest";

import type { components } from "@contracts/generated/schema";

import { answerEntries, formatWorkExperience } from "./form-answer-entries";

type Field = components["schemas"]["FormFieldDefinition"];

const field = (key: string, label: string, extra: Partial<Field> = {}): Field => ({
  key,
  label,
  input_type: "integer",
  required: true,
  beside_previous: false,
  ...extra,
});

const years = field("work_experience_years", "Total Work Experience (Years)");
const months = field("work_experience_months", "Total Work Experience (Months)", {
  min_value: 0,
  max_value: 11,
  beside_previous: true,
});

describe("formatWorkExperience", () => {
  it("reads years and months", () => {
    expect(formatWorkExperience("5", "6")).toBe("5 years 6 months");
    expect(formatWorkExperience("1", "1")).toBe("1 year 1 month");
    expect(formatWorkExperience("0", "11")).toBe("0 years 11 months");
    expect(formatWorkExperience("8", "0")).toBe("8 years 0 months");
  });

  it("tolerates applications sent before months were asked", () => {
    expect(formatWorkExperience("8", undefined)).toBe("8 years");
    expect(formatWorkExperience(undefined, "4")).toBe("4 months");
  });

  it("shows a stored value that is not a whole number as it is", () => {
    expect(formatWorkExperience(" 5 ", "about 3")).toBe("5 years about 3");
  });
});

describe("answerEntries", () => {
  const city = field("current_location", "Current Location", { input_type: "text" });
  const constitution = field("business_constitution", "Type of Ownership", {
    input_type: "select",
    options: [{ value: "llp", label: "Limited Liability Partnership" }],
  });

  it("shows years and months as one entry", () => {
    expect(
      answerEntries([city, years, months], {
        current_location: "Pune",
        work_experience_years: "5",
        work_experience_months: "6",
      }),
    ).toEqual([
      { key: "current_location", label: "Current Location", text: "Pune" },
      { key: "work_experience_years", label: "Total Work Experience", text: "5 years 6 months" },
    ]);
  });

  it("reads an older application that has only years", () => {
    expect(answerEntries([city, years], { work_experience_years: "8" })).toEqual([
      { key: "work_experience_years", label: "Total Work Experience", text: "8 years" },
    ]);
  });

  it("merges across sections when the form's keys are given", () => {
    const formKeys = new Set(["work_experience_years", "work_experience_months"]);
    const answers = { work_experience_years: "2", work_experience_months: "3" };
    expect(answerEntries([years], answers, formKeys)).toEqual([
      { key: "work_experience_years", label: "Total Work Experience", text: "2 years 3 months" },
    ]);
    expect(answerEntries([months], answers, formKeys)).toEqual([]);
  });

  it("shows months alone when no years were answered", () => {
    expect(answerEntries([years, months], { work_experience_months: "7" })).toEqual([
      { key: "work_experience_months", label: "Total Work Experience", text: "7 months" },
    ]);
  });

  it("labels other answers from the snapshot, such as Type of Ownership", () => {
    expect(answerEntries([constitution], { business_constitution: "llp" })).toEqual([
      { key: "business_constitution", label: "Type of Ownership", text: "Limited Liability Partnership" },
    ]);
  });
});
