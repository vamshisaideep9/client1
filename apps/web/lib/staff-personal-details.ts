import type { components } from "@contracts/generated/schema";

import { emailError, requiredTextError, type FieldErrors } from "@/lib/form-validation";

type Schemas = components["schemas"];
type Personal = Schemas["StaffPersonalDetails"];
type Nominee = Schemas["StaffNominee"];
export type NomineeDraft = Omit<Nominee, "gender" | "relationship"> & {
  gender: Nominee["gender"] | "";
  relationship: Nominee["relationship"] | "";
};
export type PersonalDraft = Omit<Personal, "nominee"> & { nominee?: NomineeDraft | null };

const CONTACT_FIELDS = ["personal_email", "mobile", "alternative_number", "marital_status"] as const;
export const NOMINEE_FIELDS = [
  "nominee.name",
  "nominee.date_of_birth",
  "nominee.relationship",
  "nominee.gender",
] as const;

/** A field of the form, named by its location in the API's request. */
export type PersonalField =
  | (typeof CONTACT_FIELDS)[number]
  | "marriage_date"
  | (typeof NOMINEE_FIELDS)[number];

const PHONE = /^\+?[0-9]{10,15}$/;
const EARLIEST_BIRTH = "1900-01-01";

/** The fields on screen: a marriage date needs a marriage, and a nominee is optional. */
export function personalFields(draft: PersonalDraft): Record<string, PersonalField> {
  const shown: PersonalField[] = [
    ...CONTACT_FIELDS,
    ...(draft.marital_status === "married" ? (["marriage_date"] as const) : []),
    ...(draft.nominee ? NOMINEE_FIELDS : []),
  ];
  return Object.fromEntries(shown.map((field) => [field, field]));
}

/** Field errors before saving; the API re-checks every rule. `today` is the IST date. */
export function personalDetailsErrors(
  draft: PersonalDraft,
  today: string,
): FieldErrors<PersonalField> {
  const errors: FieldErrors<PersonalField> = {};
  const email = emailError(draft.personal_email ?? "");
  if (email) errors.personal_email = email;
  for (const field of ["mobile", "alternative_number"] as const) {
    const value = draft[field]?.trim();
    if (value && !PHONE.test(value)) {
      errors[field] = "Enter 10 to 15 digits, with + in front for a country code.";
    }
  }
  if (draft.marital_status === "married" && draft.marriage_date && draft.marriage_date > today) {
    errors.marriage_date = "Marriage date must be today or earlier.";
  }
  const { nominee } = draft;
  if (nominee) {
    const name = requiredTextError(nominee.name, "Nominee name", 120);
    if (name) errors["nominee.name"] = name;
    if (!nominee.date_of_birth) {
      errors["nominee.date_of_birth"] = "Enter the nominee’s date of birth.";
    } else if (nominee.date_of_birth < EARLIEST_BIRTH || nominee.date_of_birth > today) {
      errors["nominee.date_of_birth"] = "Enter a valid nominee date of birth.";
    }
    if (!nominee.relationship) {
      errors["nominee.relationship"] = "Choose the nominee’s relationship.";
    }
    if (!nominee.gender) errors["nominee.gender"] = "Choose the nominee’s gender.";
  }
  return errors;
}
