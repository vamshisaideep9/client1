import { describe, expect, it } from "vitest";

import { placeApiErrors } from "./form-validation";
import { personalDetailsErrors, personalFields, type PersonalDraft } from "./staff-personal-details";

const TODAY = "2026-12-17";
const NOMINEE = {
  name: "Demo Nominee",
  date_of_birth: "1997-02-01",
  relationship: "spouse",
  gender: "female",
} as const;

describe("personalDetailsErrors", () => {
  it("accepts an empty record and a complete one", () => {
    expect(personalDetailsErrors({ version: 0 }, TODAY)).toEqual({});
    const complete: PersonalDraft = {
      version: 1,
      personal_email: "demo@example.org",
      mobile: "+919800000000",
      alternative_number: "9800000000",
      marital_status: "married",
      marriage_date: TODAY,
      nominee: NOMINEE,
    };
    expect(personalDetailsErrors(complete, TODAY)).toEqual({});
  });

  it("reports each problem at its own field", () => {
    const draft: PersonalDraft = {
      version: 1,
      personal_email: "demo",
      mobile: "12345",
      alternative_number: "98000 00000",
      marital_status: "married",
      marriage_date: "2026-12-18",
      nominee: { name: " ", date_of_birth: "", relationship: "", gender: "" },
    };
    expect(Object.keys(personalDetailsErrors(draft, TODAY)).sort()).toEqual([
      "alternative_number",
      "marriage_date",
      "mobile",
      "nominee.date_of_birth",
      "nominee.gender",
      "nominee.name",
      "nominee.relationship",
      "personal_email",
    ]);
  });

  it("refuses a birth date in the future or before 1900", () => {
    for (const date_of_birth of ["2026-12-18", "1899-12-31"]) {
      const draft: PersonalDraft = { version: 1, nominee: { ...NOMINEE, date_of_birth } };
      expect(personalDetailsErrors(draft, TODAY)).toEqual({
        "nominee.date_of_birth": "Enter a valid nominee date of birth.",
      });
    }
  });

  it("ignores a marriage date the form does not show", () => {
    const draft: PersonalDraft = { version: 1, marital_status: "single", marriage_date: "2027-01-01" };
    expect(personalDetailsErrors(draft, TODAY)).toEqual({});
  });
});

describe("personalFields", () => {
  const response = {
    error: "Enter a valid nominee date of birth.",
    issues: [
      { field: "nominee.date_of_birth", message: "Enter a valid nominee date of birth." },
      { field: "marriage_date", message: "Marriage date must be today or earlier." },
    ],
  };

  it("places an API refusal under the inputs on screen", () => {
    const shown = personalFields({ version: 1, marital_status: "married", nominee: NOMINEE });
    expect(placeApiErrors(response, shown)).toEqual({
      fieldErrors: {
        "nominee.date_of_birth": "Enter a valid nominee date of birth.",
        marriage_date: "Marriage date must be today or earlier.",
      },
      formError: "",
    });
  });

  it("keeps a refusal of a hidden field in the form message", () => {
    expect(placeApiErrors(response, personalFields({ version: 1 }))).toEqual({
      fieldErrors: {},
      formError: "Enter a valid nominee date of birth. Marriage date must be today or earlier.",
    });
  });
});
