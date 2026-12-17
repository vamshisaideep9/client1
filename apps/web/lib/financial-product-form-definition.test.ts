import { describe, expect, it } from "vitest";

import type { ProductFormDefinition } from "@/lib/loan-config-api";

import { validateProductFormDefinition } from "./financial-product-form-definition";

const valid: ProductFormDefinition = {
  sections: [{
    key: "details",
    title: "Details",
    fields: [{
      key: "requested_amount",
      label: "Requested amount",
      input_type: "currency",
      required: true,
      beside_previous: false,
      options: [],
    }],
  }],
};

describe("validateProductFormDefinition", () => {
  it("accepts a bounded canonical loan form", () => {
    expect(validateProductFormDefinition("loan", valid)).toEqual({});
  });

  it("rejects duplicate keys and malformed choice options", () => {
    const definition: ProductFormDefinition = {
      sections: [{
        ...valid.sections[0],
        fields: [
          valid.sections[0].fields[0],
          { ...valid.sections[0].fields[0] },
          {
            key: "choice",
            label: "Choice",
            input_type: "select",
            required: false,
            beside_previous: false,
            options: [
              { value: "same", label: "One" },
              { value: "same", label: "Two" },
            ],
          },
        ],
      }],
    };
    const errors = validateProductFormDefinition("loan", definition);
    expect(errors["field.0.1.key"]).toBe("Field keys must be unique across the form.");
    expect(errors["field.0.2.options"]).toContain("unique option keys");
  });

  it("places bound and side-by-side layout problems at their field", () => {
    const amount = valid.sections[0].fields[0];
    const definition: ProductFormDefinition = {
      sections: [{
        ...valid.sections[0],
        fields: [
          { key: "months", label: "Months", input_type: "integer", required: true, beside_previous: true, min_value: 5, max_value: 4 },
          { key: "city", label: "City", input_type: "text", required: true, beside_previous: false, min_value: 1 },
          { key: "notes", label: "Notes", input_type: "textarea", required: false, beside_previous: false },
          { key: "count", label: "Count", input_type: "integer", required: true, beside_previous: true },
          { key: "a", label: "A", input_type: "integer", required: true, beside_previous: false },
          { key: "b", label: "B", input_type: "integer", required: true, beside_previous: true },
          { key: "c", label: "C", input_type: "integer", required: true, beside_previous: true },
          amount,
        ],
      }],
    };
    const errors = validateProductFormDefinition("loan", definition);
    expect(errors["field.0.0.layout"]).toBe("The first field in a section cannot sit beside a previous field.");
    expect(errors["field.0.0.bounds"]).toBe("The minimum must not be greater than the maximum.");
    expect(errors["field.0.1.bounds"]).toBe("Only whole-number fields may set a minimum or maximum.");
    expect(errors["field.0.3.layout"]).toBe("A field cannot sit beside a long text or multiple-choice field.");
    expect(errors["field.0.5.layout"]).toBeUndefined();
    expect(errors["field.0.6.layout"]).toBe("Only two fields can share a row.");
  });

  it("accepts years with months 0 to 11 beside them", () => {
    const definition: ProductFormDefinition = {
      sections: [{
        ...valid.sections[0],
        fields: [
          { key: "work_experience_years", label: "Years", input_type: "integer", required: true, beside_previous: false },
          { key: "work_experience_months", label: "Months", input_type: "integer", required: true, beside_previous: true, min_value: 0, max_value: 11 },
          valid.sections[0].fields[0],
        ],
      }],
    };
    expect(validateProductFormDefinition("loan", definition)).toEqual({});
  });
});
