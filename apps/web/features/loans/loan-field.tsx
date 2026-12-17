import * as React from "react";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { FieldError } from "@/components/ui/field-error";

export function loanFieldIssue(control: HTMLInputElement | HTMLSelectElement) {
  if (!control.validity.valid)
    return control.validity.valueMissing ? "Complete this field." : control.validationMessage;
  if (
    control instanceof HTMLInputElement &&
    control.type === "number" &&
    control.step === "0.01" &&
    !/^\d{1,12}(?:\.\d{0,2})?$/.test(control.value)
  ) {
    return "Enter an amount with up to 12 digits and two decimal places.";
  }
}

export type FieldValue = string | number | null | undefined;

export function LoanField({
  name,
  label,
  value,
  onChange,
  options,
  type = "text",
  error,
  disabled,
  step,
  min,
  max,
}: {
  name: string;
  label: string;
  value: FieldValue;
  onChange: (value: string) => void;
  options?: Record<string, string>;
  type?: "text" | "date" | "number";
  error?: string;
  disabled?: boolean;
  step?: string;
  min?: number;
  max?: number;
}) {
  const id = React.useId();
  const props = {
    id,
    name,
    disabled,
    value: value ?? "",
    required: true,
    "aria-invalid": Boolean(error),
    "aria-describedby": error ? id + "-error" : undefined,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      onChange(e.target.value),
  };
  return (
    <div className="min-w-0 space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {options ? (
        <select
          {...props}
          className="min-h-11 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-2 focus-visible:outline-ring"
        >
          <option value="">Choose</option>
          {Object.entries(options).map(([key, text]) => (
            <option key={key} value={key}>
              {text}
            </option>
          ))}
        </select>
      ) : (
        <Input
          {...props}
          type={type}
          autoComplete="off"
          min={type === "number" ? (min ?? 0) : undefined}
          max={max}
          step={type === "number" ? (step ?? "0.01") : undefined}
          className="min-h-11 min-w-0"
        />
      )}
      <FieldError id={id + "-error"}>{error}</FieldError>
    </div>
  );
}
