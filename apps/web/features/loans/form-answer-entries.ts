import type { components } from "@contracts/generated/schema";

import { formatINR } from "@/lib/format";

type FormSchema = components["schemas"]["ProductFormDefinition"];
type Field = FormSchema["sections"][number]["fields"][number];
type Answers = Record<string, string | string[]>;

export type AnswerEntry = { key: string; label: string; text: string };

const YEARS_KEY = "work_experience_years";
const MONTHS_KEY = "work_experience_months";

function plural(count: number, unit: string): string {
  return `${count} ${unit}${count === 1 ? "" : "s"}`;
}

function wholeNumber(value: string | string[] | undefined): number | null {
  if (typeof value !== "string" || !/^\d+$/.test(value.trim())) return null;
  return Number(value.trim());
}

/**
 * "5 years 6 months". Applications sent before the months field existed (round
 * 6) have only years and read "5 years"; a value that is not a whole number is
 * shown as it was stored.
 */
export function formatWorkExperience(
  years: string | string[] | undefined,
  months: string | string[] | undefined,
): string {
  const parts: string[] = [];
  const wholeYears = wholeNumber(years);
  const wholeMonths = wholeNumber(months);
  if (wholeYears !== null) parts.push(plural(wholeYears, "year"));
  else if (typeof years === "string" && years.trim()) parts.push(years.trim());
  if (wholeMonths !== null) parts.push(plural(wholeMonths, "month"));
  else if (typeof months === "string" && months.trim()) parts.push(months.trim());
  return parts.join(" ");
}

/** "Total Work Experience (Years)" reads "Total Work Experience". */
function experienceLabel(field: Field): string {
  return field.label.replace(/\s*\((?:years|months)\)\s*$/i, "").trim() || "Total work experience";
}

export function displayAnswer(field: Field, value: string | string[]): string {
  const optionLabels = new Map((field.options ?? []).map((option) => [option.value, option.label]));
  if (Array.isArray(value)) return value.map((item) => optionLabels.get(item) ?? item).join(", ");
  if (field.input_type === "select") return optionLabels.get(value) ?? value;
  if (field.input_type === "currency") return formatINR(Number(value));
  if (field.input_type === "date") {
    const date = new Date(`${value}T00:00:00`);
    if (!Number.isNaN(date.getTime())) {
      return date.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
    }
  }
  return value;
}

/**
 * The answered fields of one section as label and text, in form order. The
 * years and months of work experience read as one entry, under the years.
 * `formKeys` are every field key of the form (default: this section's).
 */
export function answerEntries(
  fields: readonly Field[],
  answers: Answers,
  formKeys: ReadonlySet<string> = new Set(fields.map((field) => field.key)),
): AnswerEntry[] {
  const keys = formKeys;
  const entries: AnswerEntry[] = [];
  for (const field of fields) {
    const value = answers[field.key];
    if (value === undefined) continue;
    if (field.key === YEARS_KEY) {
      const months = keys.has(MONTHS_KEY) ? answers[MONTHS_KEY] : undefined;
      entries.push({ key: field.key, label: experienceLabel(field), text: formatWorkExperience(value, months) });
      continue;
    }
    if (field.key === MONTHS_KEY) {
      // Shown with the years when the form has them.
      if (keys.has(YEARS_KEY) && answers[YEARS_KEY] !== undefined) continue;
      entries.push({ key: field.key, label: experienceLabel(field), text: formatWorkExperience(undefined, value) });
      continue;
    }
    entries.push({ key: field.key, label: field.label, text: displayAnswer(field, value) });
  }
  return entries;
}
