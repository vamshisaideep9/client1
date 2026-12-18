"use client";
import * as React from "react";
import { flushSync } from "react-dom";
import { ContextHelp } from "@/components/ui/context-help";
import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field-error";
import { Input } from "@/components/ui/input";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import {
  finance,
  message,
  selectClass,
  type FinanceSchema,
  type Line,
} from "@/features/payments/finance-client";
import { accountNumberError, ifscError, upiIdError } from "@/lib/agent-payout-details";
import { apiRequest } from "@/lib/api/client";
import { fieldErrorProps, focusFirstInvalidField, placeApiErrors } from "@/lib/form-validation";

type Errors = { account?: string; ifsc?: string; vpa?: string; form?: string };
// Where the API can refuse each method's details; a cheque has none.
const API_FIELDS: Record<string, Record<string, "account" | "ifsc" | "vpa">> = {
  bank_account: { "destination.account_number": "account", "destination.ifsc": "ifsc" },
  vpa: { "destination.vpa": "vpa" },
};

export function PaymentDestination({ lines }: { lines: Line[] }) {
  const [chosen, setLine] = React.useState<Line>();
  const line = chosen && lines.includes(chosen) ? chosen : lines[0];
  if (!line) return null;
  return <DestinationForm key={line} line={line} lines={lines} onLine={setLine} />;
}

function DestinationForm({
  line,
  lines,
  onLine,
}: {
  line: Line;
  lines: Line[];
  onLine: (line: Line) => void;
}) {
  const [method, setMethod] = React.useState("bank_account");
  const [account, setAccount] = React.useState("");
  const [ifsc, setIfsc] = React.useState("");
  const [vpa, setVpa] = React.useState("");
  const [destination, setDest] = React.useState<FinanceSchema["BeneficiaryRead"]>();
  const [refresh, setRefresh] = React.useState(0);
  const [loading, setLoading] = React.useState(true);
  const [busy, setBusy] = React.useState(false);
  const [feedback, setFeedback] = React.useState("");
  const [errors, setErrors] = React.useState<Errors>({});
  const formRef = React.useRef<HTMLFormElement>(null);
  React.useEffect(() => {
    let active = true;
    setLoading(true);
    setDest(undefined);
    finance<FinanceSchema["BeneficiaryRead"][]>("/me/destination?line=" + line)
      .then((b) => {
        if (active) {
          setDest(b[0]);
        }
      })
      .catch((e) => {
        if (active) setErrors({ form: message(e) });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [line, refresh]);
  // Render the messages first, then move to the first input that has one.
  function showErrors(next: Errors) {
    flushSync(() => {
      setErrors(next);
      setBusy(false);
    });
    if (formRef.current) focusFirstInvalidField(formRef.current);
  }
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setFeedback("");
    const invalid: Errors =
      method === "vpa"
        ? { vpa: upiIdError(vpa) }
        : method === "bank_account"
          ? { account: accountNumberError(account), ifsc: ifscError(ifsc) }
          : {};
    showErrors(invalid);
    if (Object.values(invalid).some(Boolean)) return;
    setBusy(true);
    const res = await apiRequest("/api/v1/finance/me/destination?line=" + line, {
      method: "PUT",
      body: {
        method,
        destination:
          method === "vpa"
            ? { vpa }
            : method === "bank_account"
              ? { account_number: account, ifsc }
              : {},
      },
    });
    if (!res.ok) {
      const { fieldErrors, formError } = placeApiErrors(res, API_FIELDS[method] ?? {});
      showErrors({ ...fieldErrors, form: formError || undefined });
      return;
    }
    setBusy(false);
    setAccount("");
    setIfsc("");
    setVpa("");
    setFeedback("Payment details submitted for verification.");
    setRefresh((x) => x + 1);
  }
  return (
    <DashboardPanel
      id="payment-destination"
      title="Payment destination"
      description="Choose where Finance should send payments for this department. New or changed details require verification."
      action={
        <ContextHelp label="payment destinations">
          Choose bank transfer, UPI or cheque. Only a masked hint is shown after saving. Finance
          verifies the destination before releasing payments.
        </ContextHelp>
      }
    >
      <form
        ref={formRef}
        className="grid max-w-lg gap-3"
        autoComplete="off"
        noValidate
        onSubmit={submit}
      >
        <label className="grid">
          Department
          <select
            className={selectClass}
            value={line}
            disabled={busy}
            onChange={(e) => onLine(e.target.value as Line)}
          >
            {lines.map((value) => (
              <option key={value} value={value}>
                {value === "loans" ? "Loans" : "Real Estate"}
              </option>
            ))}
          </select>
        </label>
        {loading && <p role="status">Loading saved destination…</p>}
        {destination && (
          <p>
            {destination.hint} ·{" "}
            {destination.verified ? "Verified" : "Awaiting Finance verification"}
          </p>
        )}
        <label className="grid">
          Payment method
          <select
            className={selectClass}
            value={method}
            onChange={(e) => {
              setMethod(e.target.value);
              setErrors({});
            }}
          >
            <option value="bank_account">Bank transfer</option>
            <option value="vpa">UPI</option>
            <option value="cheque">Manual cheque</option>
          </select>
        </label>
        {method === "bank_account" && (
          <>
            <div className="space-y-1">
              <label>
                Account number
                <Input
                  required
                  maxLength={40}
                  autoComplete="off"
                  value={account}
                  onChange={(e) => {
                    setAccount(e.target.value);
                    setErrors((current) => ({ ...current, account: undefined }));
                  }}
                  {...fieldErrorProps("destination-account-error", errors.account)}
                />
              </label>
              <FieldError id="destination-account-error">{errors.account}</FieldError>
            </div>
            <div className="space-y-1">
              <label>
                IFSC
                <Input
                  required
                  autoComplete="off"
                  value={ifsc}
                  onChange={(e) => {
                    setIfsc(e.target.value);
                    setErrors((current) => ({ ...current, ifsc: undefined }));
                  }}
                  {...fieldErrorProps("destination-ifsc-error", errors.ifsc)}
                />
              </label>
              <FieldError id="destination-ifsc-error">{errors.ifsc}</FieldError>
            </div>
          </>
        )}
        {method === "vpa" && (
          <div className="space-y-1">
            <label>
              UPI ID
              <Input
                required
                value={vpa}
                onChange={(e) => {
                  setVpa(e.target.value);
                  setErrors((current) => ({ ...current, vpa: undefined }));
                }}
                {...fieldErrorProps("destination-vpa-error", errors.vpa)}
              />
            </label>
            <FieldError id="destination-vpa-error">{errors.vpa}</FieldError>
          </div>
        )}
        <FieldError id="destination-form-error">{errors.form}</FieldError>
        <Button disabled={busy}>Submit for verification</Button>
      </form>
      {feedback && <p role="status">{feedback}</p>}
    </DashboardPanel>
  );
}
