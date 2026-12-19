"use client";

import * as React from "react";
import { flushSync } from "react-dom";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { setStaffLoanSpecialty } from "@/lib/admin-users-api";
import { focusFirstInvalidField, placeApiErrors } from "@/lib/form-validation";
import type { RoleProfile } from "@/features/dashboard/role-badge";
import { ProductSpecialtySelect } from "./product-specialty-select";

/** The account dialog's specialty editor for a Loans or dual-line Telecaller or Officer. */
export function StaffSpecialtyEditor({ userId, profile, onSaved }: {
  userId: string; profile: RoleProfile; onSaved: (profiles: RoleProfile[]) => void;
}) {
  const [value, setValue] = React.useState(profile.loan_specialty_id ?? "");
  const [saved, setSaved] = React.useState(profile.loan_specialty_id ?? "");
  const [saving, setSaving] = React.useState(false);
  const [fieldError, setFieldError] = React.useState<string | undefined>();
  const [error, setError] = React.useState("");
  const formRef = React.useRef<HTMLFormElement>(null);
  const roleLabel = profile.role === "employee" ? "Officer" : "Telecaller";
  async function save(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true); setFieldError(undefined); setError("");
    const response = await setStaffLoanSpecialty(userId, { loan_specialty_id: value || null });
    if (!response.ok) {
      const { fieldErrors, formError } = placeApiErrors(response, { loan_specialty_id: "specialty" });
      flushSync(() => { setFieldError(fieldErrors.specialty); setError(formError); setSaving(false); });
      if (formRef.current) focusFirstInvalidField(formRef.current);
      return;
    }
    setSaving(false);
    const stored = response.data.find((item) => item.profile_uuid === profile.profile_uuid)?.loan_specialty_id ?? "";
    setValue(stored);
    setSaved(stored);
    onSaved(response.data);
    toast.success("Product specialty saved");
  }
  return <section className="space-y-4 rounded-xl border border-border bg-card p-5" aria-label={`${roleLabel} routing`}>
    <h2 className="font-semibold text-text-primary">{roleLabel} routing</h2>
    <form ref={formRef} noValidate className="space-y-4" onSubmit={(event) => void save(event)}>
      <ProductSpecialtySelect id="account-product-specialty" value={value}
        onChange={(next) => { setValue(next); setFieldError(undefined); }}
        currentLabel={profile.loan_specialty_label} disabled={saving} fieldError={fieldError} />
      {error && <p role="alert" className="text-sm text-error">{error}</p>}
      <Button type="submit" disabled={saving || value === saved}>
        {saving ? "Saving specialty…" : "Save specialty"}
      </Button>
    </form>
  </section>;
}
