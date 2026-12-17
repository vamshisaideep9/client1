import { describe, expect, it, vi } from "vitest";

import {
  decimalError,
  emailError,
  apiIssuesToFieldErrors,
  boundedNumberFilter,
  fieldErrorProps,
  focusFirstInvalidField,
  integerError,
  piiFreeOperationalTextError,
  placeApiErrors,
  requiredTextError,
} from "./form-validation";

describe("shared form validation", () => {
  it("validates required text after trimming", () => {
    expect(requiredTextError("   ", "Name")).toBe("Name is required.");
    expect(requiredTextError("  Charan  ", "Name")).toBeUndefined();
  });

  it("validates optional email and maximum length", () => {
    expect(emailError("")).toBeUndefined();
    expect(emailError("person@example.com")).toBeUndefined();
    expect(emailError("not-an-email")).toBe("Enter a valid email address.");
    expect(emailError(`${"a".repeat(245)}@example.com`)).toBe(
      "Email address must be 254 characters or fewer.",
    );
  });

  it("rejects contact details in PII-free operational notes", () => {
    const options = { required: true, minLength: 3, maxLength: 300 };
    expect(
      piiFreeOperationalTextError("branch-visit-case-84", "Reference", options),
    ).toBeUndefined();
    expect(
      piiFreeOperationalTextError("call person@example.com", "Reference", options),
    ).toBe("Reference must not include contact or KYC details.");
    expect(
      piiFreeOperationalTextError("Aadhaar 1234 5678 9012", "Reference", options),
    ).toBe("Reference must not include contact or KYC details.");
  });

  it("validates bounded whole numbers and decimal precision", () => {
    expect(integerError("12", "Count", { min: 1, max: 20 })).toBeUndefined();
    expect(integerError("1.2", "Count", { min: 1, max: 20 })).toBe(
      "Count must be a whole number.",
    );
    expect(integerError("21", "Count", { min: 1, max: 20 })).toBe(
      "Count must be 20 or less.",
    );
    expect(decimalError("10.25", "Amount", { minExclusive: 0, max: 100 })).toBeUndefined();
    expect(decimalError("10.257", "Amount", { minExclusive: 0, max: 100 })).toBe(
      "Amount must use no more than 2 decimal places.",
    );
  });

  it("focuses the first invalid enabled field", () => {
    const focus = vi.fn();
    const form = {
      querySelector: vi.fn(() => ({ focus })),
    } as unknown as HTMLFormElement;

    focusFirstInvalidField(form);

    expect(focus).toHaveBeenCalledOnce();
  });

  it("builds accessible descriptions and allowlists API issue locations", () => {
    expect(fieldErrorProps("email-error", "Invalid", "email-help")).toEqual({
      "aria-invalid": true,
      "aria-describedby": "email-help email-error",
    });
    expect(
      apiIssuesToFieldErrors(
        [
          { field: "destination.ifsc", message: "Field required" },
          { field: "unknown", message: "Do not map this" },
        ],
        { "destination.ifsc": "ifsc" },
      ),
    ).toEqual({ ifsc: "Field required" });
  });

  it("places every API message once: under its input, or in the form message", () => {
    const fields = { "destination.ifsc": "ifsc", grants: "grants" } as const;
    expect(
      placeApiErrors(
        {
          error: "Enter an 11-character IFSC, like HDFC0001234.",
          issues: [
            { field: "destination.ifsc", message: "Enter an 11-character IFSC, like HDFC0001234." },
            { field: "grants.0.actions", message: "Choose at least one action." },
            { field: "grants.1.actions", message: "Choose at least one action." },
            { field: "grants.1.agent_profile_ids", message: "Choose existing Agents." },
            { field: "destination", message: "Field required" },
            { field: "unknown", message: "Not shown here." },
          ],
        },
        fields,
      ),
    ).toEqual({
      fieldErrors: {
        ifsc: "Enter an 11-character IFSC, like HDFC0001234.",
        grants: "Choose at least one action. Choose existing Agents.",
      },
      formError: "Field required Not shown here.",
    });
  });

  it("keeps a failure without a located issue as the form message", () => {
    const fields = { name: "name" } as const;
    expect(placeApiErrors({ error: "This team is archived." }, fields)).toEqual({
      fieldErrors: {},
      formError: "This team is archived.",
    });
    // A rule about the whole body has no location, so only its message arrives.
    expect(
      placeApiErrors(
        { error: "Choose one payment method.", issues: [{ field: "name", message: "Name is required." }] },
        fields,
      ),
    ).toEqual({ fieldErrors: { name: "Name is required." }, formError: "Choose one payment method." });
    // A location can never reach a field through the prototype.
    expect(
      placeApiErrors({ error: "Bad.", issues: [{ field: "constructor", message: "Bad." }] }, fields),
    ).toEqual({ fieldErrors: {}, formError: "Bad." });
  });

  it("drops malformed or out-of-range optional numeric filters", () => {
    expect(boundedNumberFilter("12.5", { min: 0, max: 100 })).toBe("12.5");
    expect(boundedNumberFilter("NaN", { min: 0, max: 100 })).toBeUndefined();
    expect(boundedNumberFilter("101", { min: 0, max: 100 })).toBeUndefined();
    expect(boundedNumberFilter("1.5", { min: 1, max: 600, integer: true })).toBeUndefined();
  });
});
