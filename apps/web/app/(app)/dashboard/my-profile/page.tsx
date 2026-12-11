"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/components/auth/session-provider";
import { sessionSubject } from "@/lib/auth";
import { DashboardHeader, DashboardPage, DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { finance, message, selectClass, type FinanceSchema } from "@/features/payments/finance-client";

type Profile = FinanceSchema["MyStaffProfile"];
type Personal = FinanceSchema["StaffPersonalDetails"];
type Nominee = FinanceSchema["StaffNominee"];
type NomineeDraft = Omit<Nominee, "gender" | "relationship"> & {
  gender: Nominee["gender"] | "";
  relationship: Nominee["relationship"] | "";
};
type PersonalDraft = Omit<Personal, "nominee"> & { nominee?: NomineeDraft | null };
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
  const [feedback, setFeedback] = useState("");
  const nominee = draft.nominee;
  function editNominee(changes: Partial<NomineeDraft>) {
    if (nominee) setDraft({ ...draft, nominee: { ...nominee, ...changes } });
  }
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (nominee && (!nominee.relationship || !nominee.gender)) {
      setFeedback("Choose the nominee’s relationship and gender.");
      return;
    }
    setBusy(true);
    setFeedback("");
    try {
      const updated = await finance<Profile>("/me/profile", { method: "PUT", body: draft });
      setDraft(updated.personal);
      saved(updated);
      setFeedback("Personal details saved.");
    } catch (error) {
      setFeedback(message(error));
    } finally {
      setBusy(false);
    }
  }
  return <DashboardPanel title="Personal details">
    <form onSubmit={submit}>
      <fieldset disabled={busy} className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-1">Personal email
          <Input type="email" maxLength={254} value={draft.personal_email ?? ""} onChange={e => setDraft({ ...draft, personal_email: e.target.value || null })} />
        </label>
        {(["mobile", "alternative_number"] as const).map(key => <label className="grid gap-1" key={key}>
          {key === "mobile" ? "Mobile number" : "Alternative number"}
          <Input type="tel" pattern="\+?[0-9]{10,15}" maxLength={16} value={draft[key] ?? ""} onChange={e => setDraft({ ...draft, [key]: e.target.value || null })} />
        </label>)}
        <label className="grid gap-1">Marital status
          <select className={selectClass} value={draft.marital_status ?? ""} onChange={e => {
            const status = (e.target.value || null) as Personal["marital_status"];
            setDraft({ ...draft, marital_status: status, marriage_date: status === "married" ? draft.marriage_date : null });
          }}>
            <option value="">Not recorded</option>
            {maritalOptions.map(v => <option key={v} value={v}>{label(v)}</option>)}
          </select>
        </label>
        {draft.marital_status === "married" && <label className="grid gap-1">Marriage date
          <Input type="date" value={draft.marriage_date ?? ""} onChange={e => setDraft({ ...draft, marriage_date: e.target.value || null })} />
        </label>}
        <p className="sm:col-span-2 text-sm text-muted-foreground">These contact details are for your employee record. Manage sign-in contacts in Settings.</p>
        <fieldset className="sm:col-span-2 grid gap-3 sm:grid-cols-2">
          <legend className="mb-2 font-medium">Nominee details</legend>
          {nominee ? <>
            <label className="grid gap-1">Nominee name
              <Input required maxLength={120} value={nominee.name} onChange={e => editNominee({ name: e.target.value })} />
            </label>
            <label className="grid gap-1">Nominee date of birth
              <Input required type="date" value={nominee.date_of_birth} onChange={e => editNominee({ date_of_birth: e.target.value })} />
            </label>
            <label className="grid gap-1">Relationship
              <select required className={selectClass} value={nominee.relationship} onChange={e => editNominee({ relationship: e.target.value as Nominee["relationship"] })}>
                <option value="">Choose relationship</option>
                {relationshipOptions.map(v => <option value={v} key={v}>{label(v)}</option>)}
              </select>
            </label>
            <label className="grid gap-1">Nominee gender
              <select required className={selectClass} value={nominee.gender} onChange={e => editNominee({ gender: e.target.value as Nominee["gender"] })}>
                <option value="">Choose gender</option>
                {genders.map(v => <option value={v} key={v}>{label(v)}</option>)}
              </select>
            </label>
            {profile.nominee_age != null && nominee.date_of_birth === profile.personal.nominee?.date_of_birth && <p>Nominee age: {profile.nominee_age}</p>}
            <div><Button type="button" variant="outline" onClick={() => setDraft({ ...draft, nominee: null })}>Remove nominee</Button></div>
          </> : <div><Button type="button" variant="outline" onClick={() => setDraft({
            ...draft, nominee: { name: "", date_of_birth: "", relationship: "", gender: "" },
          })}>Add nominee</Button></div>}
        </fieldset>
        <div><Button disabled={busy || JSON.stringify(draft) === JSON.stringify(profile.personal)}>{busy ? "Saving…" : "Save personal details"}</Button></div>
        <p role="status">{feedback}</p>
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
      <DashboardPanel title="Job hierarchy">
        {profile.departments.length ? profile.departments.map(d => <div className="mb-3 last:mb-0" key={d.department}>
          <h3 className="mb-1 font-medium">{label(d.department)}</h3>
          <Details rows={[["Team", d.team || "Unassigned"], ["Reporting manager", d.manager || "Unassigned"]]} />
        </div>) : <p>Unassigned</p>}
      </DashboardPanel>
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
