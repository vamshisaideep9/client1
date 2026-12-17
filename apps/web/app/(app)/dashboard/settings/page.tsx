"use client";

import * as React from "react";
import { flushSync } from "react-dom";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";

import { EmailVerifyBanner } from "@/components/auth/email-verify-banner";
import { useAuth } from "@/components/auth/session-provider";
import {
  OptionalProfileFields,
  optionalProfilePayload,
  validateOptionalProfile,
  type OptionalProfileDraft,
} from "@/components/profile/optional-profile-fields";
import { DeleteAccountDialog } from "@/components/settings/delete-account-dialog";
import { FieldError, RequiredIndicator } from "@/components/ui/field-error";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { FetchError } from "@/features/dashboard/fetch-error";
import { useMe } from "@/features/dashboard/me-provider";
import { OwnRoleBadge } from "@/features/dashboard/role-badge";
import { PushSubscriptionCard } from "@/features/push-notifications/push-subscription-card";
import { JourneyDetailsCard } from "@/features/settings/journey-details-card";
import { PayoutDetailsCard } from "@/features/settings/payout-details-card";
import { PersonalizationSettingsCard } from "@/features/settings/personalization-settings-card";
import { settingsForRole } from "@/features/settings/settings-by-role";
import { AppearanceSettingsCard } from "@/features/settings/appearance-settings-card";
import { ContactDetailsCard } from "@/features/settings/contact-details-card";
import { updateProfile, type Me } from "@/lib/auth";
import {
  fieldErrorProps,
  focusFirstInvalidField,
  placeApiErrors,
  requiredTextError,
  type FieldErrors,
} from "@/lib/form-validation";

type ProfileField = "firstName" | "lastName" | "birth" | "marital" | keyof OptionalProfileDraft;
const NAME_FIELDS: Record<string, ProfileField> = { first_name: "firstName", last_name: "lastName" };
const PERSONAL_FIELDS: Record<string, ProfileField> = {
  date_of_birth: "birth",
  marital_status: "marital",
  gender: "gender",
  income_source: "incomeSource",
  income_amount_minor: "incomeAmountRupees",
  income_period: "incomePeriod",
  occupation: "occupation",
  location: "location",
  pincode: "pincode",
};

export default function SettingsPage() {
  const { session } = useAuth();
  const { me, status, error, errorStatus, retry, setMe } = useMe();
  const [emailJustVerified, setEmailJustVerified] = React.useState(false);
  const emailVerified = me?.emailVerified ?? session?.emailVerified ?? false;
  const showEmailBanner = Boolean(me?.email) && !emailVerified && !emailJustVerified;
  const includePersonalDetails = session?.role === "client";
  // Unknown until the session loads, so nothing role-specific flashes first.
  const sections = session ? settingsForRole(session.role) : null;

  return (
    <div className="mx-auto w-full max-w-5xl space-y-6 px-4 sm:px-6 lg:px-10">
      <div>
        <h1 className="text-2xl font-semibold text-text-primary">
          {includePersonalDetails ? "Profile" : "Account settings"}
        </h1>
        <p className="text-sm text-text-secondary">
          {includePersonalDetails
            ? "Your account details and personal profile."
            : "Your account details and notification preferences."}
        </p>
      </div>

      <OwnRoleBadge />
      {showEmailBanner && <EmailVerifyBanner onVerified={() => setEmailJustVerified(true)} />}

      {status === "loading" ? (
        <Skeleton className="h-72 rounded-xl" />
      ) : status === "error" ? (
        <FetchError status={errorStatus} message={error} onRetry={retry} />
      ) : me && sections && !sections.profileEditable ? (
        <ReadOnlyProfile firstName={me.firstName} lastName={me.lastName} />
      ) : me && sections ? (
        <ProfileForm
          key={`${me.firstName}|${me.lastName}|${me.gender}|${me.incomeAmountMinor}|${me.occupation}|${me.location}|${me.pincode}`}
          firstName={me.firstName}
          lastName={me.lastName}
          gender={me.gender}
          genderSelfDescription={me.genderSelfDescription}
          incomeSource={me.incomeSource}
          incomeAmountMinor={me.incomeAmountMinor}
          incomePeriod={me.incomePeriod}
          occupation={me.occupation}
          location={me.location}
          pincode={me.pincode}
          place={me.place}
          initialBirth={me.dateOfBirth ?? ""}
          initialMarital={me.maritalStatus ?? ""}
          includePersonalDetails={includePersonalDetails}
          onSaved={setMe}
        />
      ) : null}

      {status === "ready" && me && sections ? (
        <ContactDetailsCard
          me={me}
          mode={sections.contactChange}
          onMeChange={(next) => {
            setMe(next);
            setEmailJustVerified(next.emailVerified);
          }}
        />
      ) : null}

      {session?.role === "client" ? <JourneyDetailsCard /> : null}

      {session?.role === "agent" ? <PayoutDetailsCard /> : null}

      <AppearanceSettingsCard />
      <PushSubscriptionCard />

      {sections?.personalization ? <PersonalizationSettingsCard /> : null}

      {sections?.deleteAccount ? (
        <div className="space-y-3 rounded-xl border border-destructive/30 bg-destructive/5 p-6">
          <div>
            <h2 className="text-sm font-semibold text-text-primary">Danger zone</h2>
            <p className="text-sm text-text-secondary">
              Permanently delete your account and personal details.
            </p>
          </div>
          <DeleteAccountDialog />
        </div>
      ) : null}
    </div>
  );
}

/**
 * Telecaller, Employee and Sub Admin accounts are managed by an Admin
 * (CS-021): their details are shown, not edited, and the API refuses changes.
 */
function ReadOnlyProfile({ firstName, lastName }: { firstName: string; lastName: string }) {
  const rows: { label: string; value: React.ReactNode }[] = [
    { label: "First name", value: firstName },
    { label: "Last name", value: lastName },
  ];
  return (
    <section aria-labelledby="profile-details-heading" className="space-y-4 rounded-xl border border-border bg-card p-6">
      <div>
        <h2 id="profile-details-heading" className="text-base font-semibold text-text-primary">
          Your details
        </h2>
        <p className="text-sm text-text-secondary">
          Your Admin manages these details. To change your name, ask an Admin; to change your
          phone number or email, send a request below.
        </p>
      </div>
      <dl className="grid gap-4 sm:grid-cols-2">
        {rows.map((row) => (
          <div key={row.label} className="min-w-0 space-y-1">
            <dt className="text-xs font-medium text-text-secondary">{row.label}</dt>
            <dd className="break-words text-sm text-text-primary">{row.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function ProfileForm({
  firstName: initialFirst,
  lastName: initialLast,
  gender: initialGender,
  genderSelfDescription: initialGenderSelfDescription,
  incomeSource: initialIncomeSource,
  incomeAmountMinor: initialIncomeAmountMinor,
  incomePeriod: initialIncomePeriod,
  occupation: initialOccupation,
  location: initialLocation,
  pincode: initialPincode,
  place,
  initialBirth,
  initialMarital,
  includePersonalDetails,
  onSaved,
}: {
  firstName: string;
  lastName: string;
  gender: Me["gender"];
  genderSelfDescription: Me["genderSelfDescription"];
  incomeSource: Me["incomeSource"];
  incomeAmountMinor: Me["incomeAmountMinor"];
  incomePeriod: Me["incomePeriod"];
  occupation: Me["occupation"];
  location: Me["location"];
  pincode: Me["pincode"];
  place: Me["place"];
  initialBirth: string;
  initialMarital: NonNullable<Me["maritalStatus"]> | "";
  includePersonalDetails: boolean;
  onSaved: (next: Me) => void;
}) {
  const [birth, setBirth] = React.useState(initialBirth);
  const [marital, setMarital] = React.useState(initialMarital);
  const [firstName, setFirstName] = React.useState(initialFirst);
  const [lastName, setLastName] = React.useState(initialLast);
  const [optionalProfile, setOptionalProfile] = React.useState<OptionalProfileDraft>({
    gender: initialGender ?? "",
    genderSelfDescription: initialGenderSelfDescription ?? "",
    incomeSource: initialIncomeSource ?? "",
    incomeAmountRupees:
      initialIncomeAmountMinor === null ? "" : String(initialIncomeAmountMinor / 100),
    incomePeriod: initialIncomePeriod ?? "",
    occupation: initialOccupation ?? "",
    location: initialLocation ?? "",
    pincode: initialPincode ?? "",
  });
  const [saving, setSaving] = React.useState(false);
  const [fieldErrors, setFieldErrors] = React.useState<FieldErrors<ProfileField>>({});
  const formRef = React.useRef<HTMLFormElement>(null);

  const optionalChanged = includePersonalDetails && (
    birth !== initialBirth || marital !== initialMarital ||
    optionalProfile.gender !== (initialGender ?? "") ||
    optionalProfile.genderSelfDescription.trim() !== (initialGenderSelfDescription ?? "") ||
    optionalProfile.incomeSource !== (initialIncomeSource ?? "") ||
    optionalProfile.incomeAmountRupees !==
      (initialIncomeAmountMinor === null ? "" : String(initialIncomeAmountMinor / 100)) ||
    optionalProfile.incomePeriod !== (initialIncomePeriod ?? "") ||
    optionalProfile.occupation.trim() !== (initialOccupation ?? "") ||
    optionalProfile.location.trim() !== (initialLocation ?? "") ||
    optionalProfile.pincode.trim() !== (initialPincode ?? ""));
  const dirty =
    firstName.trim() !== initialFirst || lastName.trim() !== initialLast || optionalChanged;
  const canSave = dirty && !saving;

  // Render the messages and the enabled inputs, then move to the first one.
  function showErrors(next: FieldErrors<ProfileField>) {
    flushSync(() => {
      setFieldErrors(next);
      setSaving(false);
    });
    if (formRef.current) focusFirstInvalidField(formRef.current);
  }

  function validate() {
    const next: FieldErrors<ProfileField> = {};
    const firstNameError = requiredTextError(firstName, "First name", 100);
    const lastNameError = requiredTextError(lastName, "Last name", 100);
    if (firstNameError) next.firstName = firstNameError;
    if (lastNameError) next.lastName = lastNameError;
    if (includePersonalDetails) Object.assign(next, validateOptionalProfile(optionalProfile));
    showErrors(next);
    return Object.keys(next).length === 0;
  }

  function clearError(...fields: ProfileField[]) {
    setFieldErrors((current) => ({
      ...current,
      ...Object.fromEntries(fields.map((field) => [field, undefined])),
    }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSave || !validate()) return;
    setSaving(true);
    const basePayload = {
      firstName: firstName.trim(),
      lastName: lastName.trim(),
    };
    let res;
    if (includePersonalDetails) {
      const parsed = optionalProfilePayload(optionalProfile);
      if (!parsed.ok) {
        showErrors({ [parsed.field]: parsed.error });
        return;
      }
      res = await updateProfile({
        ...basePayload, ...parsed.data,
        ...(birth !== initialBirth ? { dateOfBirth: birth || null } : {}),
        ...(marital !== initialMarital ? { maritalStatus: marital || null } : {}),
      });
    } else {
      res = await updateProfile(basePayload);
    }
    if (res.ok) {
      setSaving(false);
      onSaved(res.data);
      toast.success("Profile updated.", { description: "Your details have been saved." });
    } else {
      const placed = placeApiErrors<ProfileField>(res, {
        ...NAME_FIELDS,
        ...(includePersonalDetails ? PERSONAL_FIELDS : {}),
        ...(includePersonalDetails && optionalProfile.gender === "self_described"
          ? { gender_self_description: "genderSelfDescription" }
          : {}),
      });
      showErrors(placed.fieldErrors);
      if (placed.formError) {
        toast.error("Couldn't save your changes.", { description: placed.formError });
      }
    }
  }

  // Clients' names must match their PAN card; staff and Agent names do not.
  const panHintId = includePersonalDetails ? "name-pan-hint" : undefined;
  const describedBy = (errorId: string, hasError: boolean) =>
    [panHintId, hasError ? errorId : undefined].filter(Boolean).join(" ") || undefined;

  return (
    <form ref={formRef} onSubmit={handleSubmit} noValidate className="space-y-6 rounded-xl border border-border bg-card p-6">
      <div className="grid gap-5 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="first-name">
            {includePersonalDetails ? "First name (as per PAN card)" : "First name"}
            <RequiredIndicator />
          </Label>
          <Input
            id="first-name"
            value={firstName}
            onChange={(e) => { setFirstName(e.target.value); clearError("firstName"); }}
            maxLength={100}
            autoComplete="given-name"
            aria-invalid={Boolean(fieldErrors.firstName)}
            aria-describedby={describedBy("first-name-error", Boolean(fieldErrors.firstName))}
          />
          <FieldError id="first-name-error">{fieldErrors.firstName}</FieldError>
        </div>
        <div className="space-y-2">
          <Label htmlFor="last-name">
            {includePersonalDetails ? "Last name (as per PAN card)" : "Last name"}
            <RequiredIndicator />
          </Label>
          <Input
            id="last-name"
            value={lastName}
            onChange={(e) => { setLastName(e.target.value); clearError("lastName"); }}
            maxLength={100}
            autoComplete="family-name"
            aria-invalid={Boolean(fieldErrors.lastName)}
            aria-describedby={describedBy("last-name-error", Boolean(fieldErrors.lastName))}
          />
          <FieldError id="last-name-error">{fieldErrors.lastName}</FieldError>
        </div>
        {panHintId ? (
          <p id={panHintId} className="-mt-2 text-sm text-text-secondary sm:col-span-2">
            Enter your name exactly as it appears on your PAN card.
          </p>
        ) : null}
        <p className="text-xs text-text-secondary sm:col-span-2">
          Your phone number and email are changed in “Phone and email” below.
        </p>

        {includePersonalDetails ? (
          <div className="border-t border-border pt-5 sm:col-span-2">
            <div className="mb-4">
              <h2 className="text-sm font-semibold text-text-primary">Additional details</h2>
              <p className="text-xs text-text-secondary">
                These details are optional and can be removed at any time.
              </p>
            </div>
            <div className="mb-5 grid gap-5 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="profile-birth">Date of birth</Label>
                <Input id="profile-birth" type="date" autoComplete="bday" value={birth} disabled={saving}
                  onChange={event => { setBirth(event.target.value); clearError("birth"); }}
                  {...fieldErrorProps("profile-birth-error", fieldErrors.birth)} />
                <FieldError id="profile-birth-error">{fieldErrors.birth}</FieldError>
              </div>
              <div className="space-y-2">
                <Label htmlFor="profile-marital">Marital status</Label>
                <select id="profile-marital" className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm aria-invalid:border-destructive"
                  value={marital} disabled={saving}
                  onChange={event => { setMarital(event.target.value as typeof marital); clearError("marital"); }}
                  {...fieldErrorProps("profile-marital-error", fieldErrors.marital)}>
                  <option value="">Not supplied</option>
                  <option value="single">Single</option><option value="married">Married</option>
                  <option value="divorced">Divorced</option><option value="widowed">Widowed</option>
                </select>
                <FieldError id="profile-marital-error">{fieldErrors.marital}</FieldError>
              </div>
            </div>
            <OptionalProfileFields
              idPrefix="settings-profile"
              value={optionalProfile}
              onChange={(next) => {
                setOptionalProfile(next);
                // One choice can change another (income source and amount).
                clearError(
                  ...(Object.keys(next) as (keyof OptionalProfileDraft)[]).filter(
                    (key) => next[key] !== optionalProfile[key],
                  ),
                );
              }}
              disabled={saving}
              errors={fieldErrors}
              initialPlace={place}
            />
          </div>
        ) : null}
      </div>

      <div className="flex justify-end">
        <button
          type="submit"
          disabled={!canSave}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-loans-accent px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-loans-accent/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {saving && <Loader2 className="h-4 w-4 animate-spin" />}
          {saving ? "Saving..." : "Save changes"}
        </button>
      </div>
    </form>
  );
}
