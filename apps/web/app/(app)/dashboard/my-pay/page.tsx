"use client";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { DashboardHeader, DashboardPage, DashboardPanel } from "@/features/dashboard/dashboard-ui";
import {
  categories,
  finance,
  message,
  selectClass,
  type Category,
  type FinanceSchema,
  type Line,
} from "@/features/payments/finance-client";
import { formatPaise } from "@/lib/format";

type Doc = FinanceSchema["PayDocument"];
export default function MyPayPage() {
  const [docs, setDocs] = React.useState<Doc[]>([]);
  const [selected, setSelected] = React.useState<Doc>();
  const [line, setLine] = React.useState<Line>("loans");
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
    Promise.all([
      finance<Doc[]>("/me/documents"),
      finance<FinanceSchema["BeneficiaryRead"][]>("/me/destination?line=" + line),
    ])
      .then(([d, b]) => {
        if (active) {
          setDocs(d);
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
  if (selected)
    return (
      <DashboardPage>
        <div className="flex gap-2 print:hidden">
          <Button variant="outline" onClick={() => setSelected(undefined)}>
            Back to my payments
          </Button>
          <Button onClick={() => window.print()}>Print or save PDF</Button>
        </div>
        <article className="pay-document space-y-4 rounded-lg border bg-background p-6">
          <header>
            {selected.demo && <strong>Demo · No real money</strong>}
            <p>Dhanadhara</p>
            <h1 className="text-2xl font-semibold">{selected.title}</h1>
            <p>
              {selected.recipient} · {selected.department === "loans" ? "Loans" : "Real Estate"}
            </p>
          </header>
          <dl className="grid gap-2">
            <div>
              <dt>Payment category</dt>
              <dd>{categories[selected.category as Category]}</dd>
            </div>
            <div>
              <dt>Status</dt>
              <dd>{selected.status.replaceAll("_", " ")}</dd>
            </div>
            <div>
              <dt>Issued</dt>
              <dd>{new Date(selected.issued_at).toLocaleDateString("en-IN")}</dd>
            </div>
          </dl>
          {selected.kind === "payslip" && (
            <>
              <h2 className="font-semibold">Salary for {selected.month?.slice(0, 7)}</h2>
              <p>
                {selected.employment_days} eligible days of {selected.calendar_days} ·{" "}
                {(selected.loss_units ?? 0) / 4} days loss of pay
              </p>
              {(["earnings", "deductions"] as const).map((k) => (
                <section key={k}>
                  <h3 className="font-semibold capitalize">{k}</h3>
                  {Object.entries(selected[k] ?? {}).map(([name, amount]) => (
                    <p key={name}>
                      {name} · {formatPaise(amount)}
                    </p>
                  ))}
                  <p>
                    Total {k}:{" "}
                    {formatPaise(Object.values(selected[k] ?? {}).reduce((a, b) => a + b, 0))}
                  </p>
                </section>
              ))}
              <p>
                Recorded earnings since {selected.ytd_from}:{" "}
                {formatPaise(selected.ytd_earnings ?? 0)} · deductions{" "}
                {formatPaise(selected.ytd_deductions ?? 0)}
              </p>
            </>
          )}
          <p className="text-lg font-semibold">
            {selected.kind === "payslip" ? "Net pay" : "Transfer amount"} ·{" "}
            {formatPaise(selected.amount_paise)}
          </p>
          <p>
            {selected.method?.replaceAll("_", " ")} {selected.destination}
          </p>
          <p className="break-all">Reference {selected.reference}</p>
          {selected.related_payslip && (
            <p className="break-all">Related payslip {selected.related_payslip}</p>
          )}
        </article>
        <style media="print">
          {
            "body * {visibility:hidden} .pay-document,.pay-document * {visibility:visible} .pay-document {position:absolute;inset:0 auto auto 0;width:100%;border:0}"
          }
        </style>
      </DashboardPage>
    );
  return (
    <DashboardPage>
      <DashboardHeader title="My pay and payments" />
      <DashboardPanel title="Payslips and payment receipts">
        {loading ? (
          <p role="status">Loading documents…</p>
        ) : !docs.length ? (
          <p>
            Your payslip appears after payroll approval. Your receipt appears after the transfer
            settles.
          </p>
        ) : (
          <ul className="divide-y">
            {docs.map((d) => (
              <li
                key={d.kind + d.id}
                className="flex flex-wrap items-center justify-between gap-2 py-3"
              >
                <div>
                  <strong>
                    {d.title} · {formatPaise(d.amount_paise)}
                  </strong>
                  <p>
                    {d.month?.slice(0, 7) ?? new Date(d.issued_at).toLocaleDateString("en-IN")} ·{" "}
                    {d.status.replaceAll("_", " ")}
                  </p>
                </div>
                <Button variant="outline" onClick={() => setSelected(d)}>
                  View {d.kind}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </DashboardPanel>
      <DashboardPanel title="My payment destination">
        <form className="grid max-w-lg gap-3" onSubmit={submit}>
          <label className="grid">
            Department
            <select
              className={selectClass}
              value={line}
              onChange={(e) => setLine(e.target.value as Line)}
            >
              <option value="loans">Loans</option>
              <option value="real_estate">Real Estate</option>
            </select>
          </label>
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
      </DashboardPanel>
      {feedback && <p role="status">{feedback}</p>}
    </DashboardPage>
  );
}
