"use client";
import * as React from "react";
import { ContextHelp } from "@/components/ui/context-help";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import {
  finance,
  message,
  selectClass,
  type FinanceSchema,
  type Line,
} from "@/features/payments/finance-client";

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
        if (active) setFeedback(message(e));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [line, refresh]);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setFeedback("");
    try {
      await finance("/me/destination?line=" + line, {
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
      setAccount("");
      setIfsc("");
      setVpa("");
      setFeedback("Payment details submitted for verification.");
      setRefresh((x) => x + 1);
    } catch (err) {
      setFeedback(message(err));
    } finally {
      setBusy(false);
    }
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
      <form className="grid max-w-lg gap-3" autoComplete="off" onSubmit={submit}>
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
            onChange={(e) => setMethod(e.target.value)}
          >
            <option value="bank_account">Bank transfer</option>
            <option value="vpa">UPI</option>
            <option value="cheque">Manual cheque</option>
          </select>
        </label>
        {method === "bank_account" && (
          <>
            <label>
              Account number
              <Input
                required
                minLength={6}
                maxLength={40}
                autoComplete="off"
                value={account}
                onChange={(e) => setAccount(e.target.value)}
              />
            </label>
            <label>
              IFSC
              <Input
                required
                autoComplete="off"
                value={ifsc}
                onChange={(e) => setIfsc(e.target.value)}
              />
            </label>
          </>
        )}
        {method === "vpa" && (
          <label>
            UPI ID
            <Input required value={vpa} onChange={(e) => setVpa(e.target.value)} />
          </label>
        )}
        <Button disabled={busy}>Submit for verification</Button>
      </form>
      {feedback && <p role="status">{feedback}</p>}
    </DashboardPanel>
  );
}
