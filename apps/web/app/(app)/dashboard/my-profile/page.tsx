"use client";

import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field-error";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/components/auth/session-provider";
import { sessionSubject } from "@/lib/auth";
import { DashboardHeader, DashboardPage, DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { JobHierarchyPanel } from "@/features/dashboard/job-hierarchy";
import { finance, message, selectClass, type FinanceSchema } from "@/features/payments/finance-client";
import { todayIST } from "@/lib/analytics-range";
import { apiRequest } from "@/lib/api/client";
import { fieldErrorProps, focusFirstInvalidField, placeApiErrors, type FieldErrors } from "@/lib/form-validation";
import {
  NOMINEE_FIELDS, personalDetailsErrors, personalFields, type NomineeDraft, type PersonalDraft, type PersonalField,
} from "@/lib/staff-personal-details";

type Profile = FinanceSchema["MyStaffProfile"];
type Personal = FinanceSchema["StaffPersonalDetails"];
type Nominee = FinanceSchema["StaffNominee"];
const relationshipOptions: Nominee["relationship"][] = ["spouse", "mother", "father", "brother", "son", "daughter"];
const genders: Nominee["gender"][] = ["female", "male", "non_binary", "prefer_not_to_say"];
const maritalOptions: NonNullable<Personal["marital_status"]>[] = ["single", "married", "divorced", "widowed"];

function label(value: string) {
  return value.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
}

function Details({ rows }: { rows: [string, string | null | undefined][] }) {
  return <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
    {rows.map(([title, value]) => <div key={title}>
      <dt className="text-sm text-muted-foreground">{title}</dt>
      <dd className="break-words font-medium">{value || "Not recorded"}</dd>
    </div>)}
  </dl>;
}

function PersonalForm({ profile, saved }: { profile: Profile; saved: (p: Profile) => void }) {
  const [draft, setDraft] = useState<PersonalDraft>(profile.personal);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<FieldErrors<PersonalField>>({});
  const [formError, setFormError] = useState("");
  const [feedback, setFeedback] = useState("");
  const formRef = useRef<HTMLFormElement>(null);
  const nominee = draft.nominee;
  function edit(changes: Partial<PersonalDraft>, ...fields: PersonalField[]) {
    setDraft({ ...draft, ...changes });
    setErrors(current => ({ ...current, ...Object.fromEntries(fields.map(field => [field, undefined])) }));
  }
  function editNominee<K extends keyof NomineeDraft>(key: K, value: NomineeDraft[K]) {
    if (nominee) edit({ nominee: { ...nominee, [key]: value } }, `nominee.${key}`);
  }
  // Render the messages and the enabled inputs, then move to the first one.
  function showErrors(fieldErrors: FieldErrors<PersonalField>, problem = "") {
    flushSync(() => {
      setErrors(fieldErrors);
      setFormError(problem);
      setBusy(false);
    });
    if (formRef.current) focusFirstInvalidField(formRef.current);
  }
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setFeedback("");
    const invalid = personalDetailsErrors(draft, todayIST(new Date()));
    showErrors(invalid);
    if (Object.keys(invalid).length > 0) return;
    setBusy(true);
    const result = await apiRequest<Profile>("/api/v1/finance/me/profile", { method: "PUT", body: draft });
    if (!result.ok) {
      const placed = placeApiErrors(result, personalFields(draft));
      showErrors(placed.fieldErrors, placed.formError);
      return;
    }
    setBusy(false);
    setDraft(result.data.personal);
    saved(result.data);
    setFeedback("Personal details saved.");
  }
  return <DashboardPanel title="Personal details">
    <form ref={formRef} onSubmit={submit} noValidate>
      <fieldset disabled={busy} className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label className="grid gap-1">Personal email
            <Input type="email" maxLength={254} value={draft.personal_email ?? ""} onChange={e => edit({ personal_email: e.target.value || null }, "personal_email")}
              {...fieldErrorProps("personal-email-error", errors.personal_email)} />
          </label>
          <FieldError id="personal-email-error">{errors.personal_email}</FieldError>
        </div>
        {(["mobile", "alternative_number"] as const).map(key => <div className="space-y-1" key={key}>
          <label className="grid gap-1">
            {key === "mobile" ? "Mobile number" : "Alternative number"}
            <Input type="tel" maxLength={16} value={draft[key] ?? ""} onChange={e => edit({ [key]: e.target.value || null }, key)}
              {...fieldErrorProps(`personal-${key}-error`, errors[key])} />
          </label>
          <FieldError id={`personal-${key}-error`}>{errors[key]}</FieldError>
        </div>)}
        <div className="space-y-1">
          <label className="grid gap-1">Marital status
            <select className={selectClass} value={draft.marital_status ?? ""} onChange={e => {
              const status = (e.target.value || null) as Personal["marital_status"];
              edit({ marital_status: status, marriage_date: status === "married" ? draft.marriage_date : null }, "marital_status", "marriage_date");
            }} {...fieldErrorProps("personal-marital-error", errors.marital_status)}>
              <option value="">Not recorded</option>
              {maritalOptions.map(v => <option key={v} value={v}>{label(v)}</option>)}
            </select>
          </label>
          <FieldError id="personal-marital-error">{errors.marital_status}</FieldError>
        </div>
        {draft.marital_status === "married" && <div className="space-y-1">
          <label className="grid gap-1">Marriage date
            <Input type="date" value={draft.marriage_date ?? ""} onChange={e => edit({ marriage_date: e.target.value || null }, "marriage_date")}
              {...fieldErrorProps("personal-marriage-error", errors.marriage_date)} />
          </label>
          <FieldError id="personal-marriage-error">{errors.marriage_date}</FieldError>
        </div>}
        <p className="sm:col-span-2 text-sm text-muted-foreground">These contact details are for your employee record. Manage sign-in contacts in Settings.</p>
        <fieldset className="sm:col-span-2 grid gap-3 sm:grid-cols-2">
          <legend className="mb-2 font-medium">Nominee details</legend>
          {nominee ? <>
            <div className="space-y-1">
              <label className="grid gap-1">Nominee name
                <Input required maxLength={120} value={nominee.name} onChange={e => editNominee("name", e.target.value)}
                  {...fieldErrorProps("nominee-name-error", errors["nominee.name"])} />
              </label>
              <FieldError id="nominee-name-error">{errors["nominee.name"]}</FieldError>
            </div>
            <div className="space-y-1">
              <label className="grid gap-1">Nominee date of birth
                <Input required type="date" value={nominee.date_of_birth} onChange={e => editNominee("date_of_birth", e.target.value)}
                  {...fieldErrorProps("nominee-birth-error", errors["nominee.date_of_birth"])} />
              </label>
              <FieldError id="nominee-birth-error">{errors["nominee.date_of_birth"]}</FieldError>
            </div>
            <div className="space-y-1">
              <label className="grid gap-1">Relationship
                <select required className={selectClass} value={nominee.relationship} onChange={e => editNominee("relationship", e.target.value as Nominee["relationship"])}
                  {...fieldErrorProps("nominee-relationship-error", errors["nominee.relationship"])}>
                  <option value="">Choose relationship</option>
                  {relationshipOptions.map(v => <option value={v} key={v}>{label(v)}</option>)}
                </select>
              </label>
              <FieldError id="nominee-relationship-error">{errors["nominee.relationship"]}</FieldError>
            </div>
            <div className="space-y-1">
              <label className="grid gap-1">Nominee gender
                <select required className={selectClass} value={nominee.gender} onChange={e => editNominee("gender", e.target.value as Nominee["gender"])}
                  {...fieldErrorProps("nominee-gender-error", errors["nominee.gender"])}>
                  <option value="">Choose gender</option>
                  {genders.map(v => <option value={v} key={v}>{label(v)}</option>)}
                </select>
              </label>
              <FieldError id="nominee-gender-error">{errors["nominee.gender"]}</FieldError>
            </div>
            {profile.nominee_age != null && nominee.date_of_birth === profile.personal.nominee?.date_of_birth && <p>Nominee age: {profile.nominee_age}</p>}
            <div><Button type="button" variant="outline" onClick={() => edit({ nominee: null }, ...NOMINEE_FIELDS)}>Remove nominee</Button></div>
          </> : <div><Button type="button" variant="outline" onClick={() => setDraft({
            ...draft, nominee: { name: "", date_of_birth: "", relationship: "", gender: "" },
          })}>Add nominee</Button></div>}
        </fieldset>
        <div><Button disabled={busy || JSON.stringify(draft) === JSON.stringify(profile.personal)}>{busy ? "Saving…" : "Save personal details"}</Button></div>
        <div className="sm:col-span-2">
          <FieldError id="personal-form-error">{formError || undefined}</FieldError>
          <p role="status">{feedback}</p>
        </div>
      </fieldset>
    </form>
  </DashboardPanel>;
}

export default function MyProfilePage() {
  const { session } = useAuth();
  const subject = session && sessionSubject(session.accessToken);
  return subject ? <EmployeeProfile key={subject} /> : null;
}

function EmployeeProfile() {
  const [profile, setProfile] = useState<Profile>();
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let current = true;
    finance<Profile>("/me/profile")
      .then(data => { if (current) setProfile(data); })
      .catch(err => { if (current) setError(message(err)); });
    return () => { current = false; };
  }, [attempt]);
  const stat = profile?.statutory;
  return <DashboardPage>
    <DashboardHeader title="My Profile" />
    {error ? <div role="alert">{error} <Button onClick={() => { setError(""); setAttempt(attempt + 1); }}>Retry</Button></div>
      : !profile || !stat ? <p role="status">Loading profile…</p> : <>
      <DashboardPanel title="Employee details">
        <Details rows={[
          ["Employee ID", stat.staff_code], ["Name", stat.name], ["Department", profile.departments.map(d => label(d.department)).join(", ")],
          ["Designation", profile.designation], ["Gender", stat.gender_label], ["Date of birth", stat.date_of_birth],
          ["Date of joining", profile.date_of_joining], ["Job location", stat.work_location],
        ]} />
      </DashboardPanel>
      <JobHierarchyPanel title="Job hierarchy" description="Your reporting line, with each person’s ID." />
      <PersonalForm profile={profile} saved={setProfile} />
      <DashboardPanel title="Bank and statutory details">
        <Details rows={[
          ["PAN", stat.pan_masked], ["Aadhaar", stat.aadhaar_last_four && `•••• •••• ${stat.aadhaar_last_four}`], ["UAN", stat.uan], ["PF number", stat.pf_number],
          ...profile.departments.map((d): [string, string] => [`Payment destination · ${label(d.department)}`, d.payment_hint || "Not recorded"]),
        ]} />
        <Link className="mt-4 inline-block text-brand-link underline" href="/dashboard/my-pay#payment-destination">Manage payment destination in Payroll</Link>
      </DashboardPanel>
    </>}
  </DashboardPage>;
}
