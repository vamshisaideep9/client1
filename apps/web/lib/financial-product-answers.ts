import type { ApiValidationIssue } from "@/lib/api/client";
import { placeApiErrors, type FieldErrors } from "@/lib/form-validation";
import type { FormFieldDefinition } from "@/lib/loan-config-api";

type LayoutField = Pick<FormFieldDefinition, "input_type"> & {
  beside_previous?: boolean | null;
};
type BoundedField = Pick<FormFieldDefinition, "label" | "min_value" | "max_value">;

/** Long text and multiple-choice fields always take a full row. */
export function isFullRowField(field: Pick<FormFieldDefinition, "input_type">): boolean {
  return field.input_type === "textarea" || field.input_type === "multi_select";
}

/**
 * The cells of one form section's grid, in order: a field on its own, or a
 * field with the one set `beside_previous` after it (years and months of work
 * experience side by side). Hidden fields are left out, and a field whose
 * partner is hidden stands alone.
 */
export function fieldCells<T extends LayoutField>(
  fields: readonly T[],
  isVisible: (field: T) => boolean,
): T[][] {
  const cells: T[][] = [];
  let previousShown = false;
  for (const field of fields) {
    if (!isVisible(field)) {
      previousShown = false;
      continue;
    }
    const last = cells.at(-1);
    if (
      field.beside_previous &&
      previousShown &&
      last?.length === 1 &&
      !isFullRowField(last[0]) &&
      !isFullRowField(field)
    ) {
      last.push(field);
    } else {
      cells.push([field]);
    }
    previousShown = true;
  }
  return cells;
}

/** The server's wording for a whole number outside the field's bounds. */
export function integerRangeMessage(field: BoundedField): string | null {
  const min = field.min_value ?? null;
  const max = field.max_value ?? null;
  if (min !== null && max !== null) return `${field.label} must be between ${min} and ${max}.`;
  if (min !== null) return `${field.label} must be ${min} or more.`;
  if (max !== null) return `${field.label} must be ${max} or less.`;
  return null;
}

export function isOutsideRange(field: BoundedField, value: number): boolean {
  return (
    (field.min_value != null && value < field.min_value) ||
    (field.max_value != null && value > field.max_value)
  );
}

/**
 * Place a failed submit: issues at `answers.<field key>` under their inputs.
 * Issues for a field the form does not show, or for the whole answer set, and
 * failures without a field stay in the form message.
 */
export function productAnswerServerErrors(
  response: { error: string; issues?: readonly ApiValidationIssue[] },
  shownKeys: ReadonlySet<string>,
): { fieldErrors: FieldErrors; formError: string } {
  return placeApiErrors(
    response,
    Object.fromEntries([...shownKeys].map((key) => [`answers.${key}`, key])),
  );
}

/**
 * The messages that still stand after an edit: the edited field loses its
 * own, a field the edit hid loses its, and the others are kept, because a
 * message from the API cannot be worked out again in the browser.
 */
export function answerErrorsAfterEdit(
  errors: Readonly<Record<string, string>>,
  before: Readonly<Record<string, string | string[]>>,
  after: Readonly<Record<string, string | string[]>>,
  shownKeys: ReadonlySet<string>,
): Record<string, string> {
  const edited = (key: string) =>
    before[key] !== after[key] ||
    // The return date is checked against the departure date.
    (key === "return_date" && before.departure_date !== after.departure_date);
  return Object.fromEntries(
    Object.entries(errors).filter(([key]) => shownKeys.has(key) && !edited(key)),
  );
}
