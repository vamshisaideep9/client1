"use client";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ContextHelp } from "@/components/ui/context-help";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { finance, message, selectClass, type FinanceSchema, type Line } from "./finance-client";

type Profile = FinanceSchema["StatutoryProfileRead"];
type Update = FinanceSchema["StatutoryProfileInput"];
type Person = FinanceSchema["PayrollEmployee"];

const GENDERS: [NonNullable<Update["gender"]>, string][] = [
  ["female", "Female"],
  ["male", "Male"],
  ["non_binary", "Non-binary"],
  ["prefer_not_to_say", "Prefer not to say"],
];

type Draft = {
  pan: string;
  aadhaar_last_four: string;
  uan: string;
  pf_number: string;
  date_of_birth: string;
  gender: string;
  work_location: string;
};

function draftOf(profile?: Profile): Draft {
  return {
    pan: "",
    aadhaar_last_four: profile?.aadhaar_last_four ?? "",
    uan: profile?.uan ?? "",
    pf_number: profile?.pf_number ?? "",
    date_of_birth: profile?.date_of_birth ?? "",
    gender: GENDERS.some(([value]) => value === profile?.gender) ? (profile?.gender ?? "") : "",
    work_location: profile?.work_location ?? "",
  };
}

/**
 * The changed fields only. PAN is write-only: blank keeps the saved value, and
 * the saved value is only ever shown masked.
 */
export function statutoryChanges(profile: Profile | undefined, draft: Draft): Update {
  const before = draftOf(profile);
  const body: Record<string, string | null> = {};
  if (draft.pan.trim()) body.pan = draft.pan.trim().toUpperCase();
  for (const key of ["aadhaar_last_four", "uan", "pf_number", "date_of_birth", "gender", "work_location"] as const) {
    const value = draft[key].trim();
    if (value !== before[key]) body[key] = value || null;
  }
  return body as Update;
}

/** Account Manager editor for payslip statutory details (PAN, UAN, PF number…). */
export function StatutoryDetailsPanel({ line, people }: { line: Line; people: Person[] }) {
  const [staff, setStaff] = React.useState("");
  const [profile, setProfile] = React.useState<Profile>();
  const [draft, setDraft] = React.useState<Draft>(draftOf());
  const [busy, setBusy] = React.useState(false);
  const [feedback, setFeedback] = React.useState("");
  React.useEffect(() => {
    setProfile(undefined);
    setDraft(draftOf());
    if (!staff) return;
    let live = true;
    finance<Profile>("/employees/" + staff + "/statutory?line=" + line)
      .then((data) => {
        if (!live) return;
        setProfile(data);
        setDraft(draftOf(data));
      })
      .catch((e) => {
        if (live) setFeedback(message(e));
      });
    return () => {
      live = false;
    };
  }, [line, staff]);
  const changes = statutoryChanges(profile, draft);
  const field = (key: keyof Draft) => ({
    value: draft[key],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setDraft({ ...draft, [key]: e.target.value }),
  });
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const saved = await finance<Profile>("/employees/" + staff + "/statutory?line=" + line, {
        method: "PUT",
        body: changes,
      });
      setProfile(saved);
      setDraft(draftOf(saved));
      setFeedback("Statutory details saved for payslips.");
    } catch (err) {
      setFeedback(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <DashboardPanel
      title="Statutory details"
      action={
        <ContextHelp label="statutory details">
          Choose the employee whose payslip needs updating. Enter the identifiers and employment
          details on file. A saved PAN appears masked.
        </ContextHelp>
      }
      description="Shown on payslips. The PAN is stored encrypted and only ever shown masked."
    >
      <form onSubmit={save} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label className="grid gap-1 sm:col-span-2 lg:col-span-3">
          Employee
          <select className={selectClass} value={staff} onChange={(e) => setStaff(e.target.value)}>
            <option value="">Choose an enrolled employee</option>
            {people.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} · {p.staff_code}
              </option>
            ))}
          </select>
        </label>
        {staff && !profile ? (
          <p role="status">Loading statutory details…</p>
        ) : profile ? (
          <>
            <label className="grid gap-1">
              PAN
              <Input
                autoComplete="off"
                maxLength={10}
                placeholder={profile.pan_masked ?? "ABCDE1234F"}
                disabled={!profile.pan_encryption_available}
                aria-describedby="statutory-pan-hint"
                {...field("pan")}
              />
              <span id="statutory-pan-hint" className="text-xs text-muted-foreground">
                {profile.pan_encryption_available
                  ? profile.pan_masked
                    ? `Saved as ${profile.pan_masked}. Enter a new PAN to replace it.`
                    : "Not set."
                  : "PAN storage is unavailable in this environment."}
              </span>
            </label>
            <label className="grid gap-1">
              Aadhaar last four digits
              <Input inputMode="numeric" pattern="[0-9]{4}" maxLength={4} {...field("aadhaar_last_four")} />
            </label>
            <label className="grid gap-1">
              UAN
              <Input inputMode="numeric" maxLength={12} {...field("uan")} />
            </label>
            <label className="grid gap-1">
              PF number
              <Input maxLength={30} {...field("pf_number")} />
            </label>
            <label className="grid gap-1">
              Date of birth
              <Input type="date" {...field("date_of_birth")} />
            </label>
            <label className="grid gap-1">
              Gender
              <select className={selectClass} {...field("gender")}>
                <option value="">
                  {/* A self-description stays with the person's own profile. */}
                  {profile.gender && !GENDERS.some(([value]) => value === profile.gender)
                    ? profile.gender_label || "Self-described"
                    : "Not set"}
                </option>
                {GENDERS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="grid gap-1">
              Work location
              <Input maxLength={120} {...field("work_location")} />
            </label>
            <div className="sm:col-span-2 lg:col-span-3">
              <Button disabled={busy || !Object.keys(changes).length}>Save statutory details</Button>
            </div>
          </>
        ) : null}
      </form>
      {feedback && <p role="status">{feedback}</p>}
    </DashboardPanel>
  );
}
