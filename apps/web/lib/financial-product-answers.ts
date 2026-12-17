import type { ApiValidationIssue } from "@/lib/api/client";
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
 * Place a 422's located issues (`answers.<field key>`) under their inputs.
 * Issues for a field the form does not show, or for the whole answer set,
 * come back as `unmapped` for a toast.
 */
export function productAnswerServerErrors(
  issues: readonly ApiValidationIssue[] | undefined,
  shownKeys: ReadonlySet<string>,
): { fieldErrors: Record<string, string>; unmapped: string[] } {
  const fieldErrors: Record<string, string> = {};
  const unmapped: string[] = [];
  for (const issue of issues ?? []) {
    const match = /^answers\.([a-z][a-z0-9_]*)$/.exec(issue.field);
    if (match && shownKeys.has(match[1])) {
      fieldErrors[match[1]] ??= issue.message;
    } else if (!unmapped.includes(issue.message)) {
      unmapped.push(issue.message);
    }
  }
  return { fieldErrors, unmapped };
}
