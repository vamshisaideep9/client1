"use client";

import { issuedTime, receiptNumber } from "@/lib/receipt";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { PaymentDestination } from "@/features/settings/payment-destination";
import { useMe } from "@/features/dashboard/me-provider";
import { useAuth } from "@/components/auth/session-provider";
import { ContextHelp } from "@/components/ui/context-help";
import { DashboardHeader, DashboardPage, DashboardPanel } from "@/features/dashboard/dashboard-ui";
import {
  categories,
  finance,
  message,
  type Category,
  type FinanceSchema,
} from "@/features/payments/finance-client";
import { IncomeReceipt, PAY_DOCUMENT_PRINT_CSS, Payslip } from "@/features/payments/payslip";
import { MyAdvanceRequests } from "@/features/payments/my-advance-requests";
import { formatPaise } from "@/lib/format";

type Doc = FinanceSchema["PayDocument"];
// Staff on payroll can ask for a salary advance (round 5, item 1).
const PAYROLL_ROLES = new Set(["employee", "telecaller", "sub_admin"]);
export default function MyPayPage() {
  const { session } = useAuth();
  const { me, status } = useMe();
  const [docs, setDocs] = React.useState<Doc[]>([]);
  const [selected, setSelected] = React.useState<Doc>();
  const [loading, setLoading] = React.useState(true);
  const [feedback, setFeedback] = React.useState("");
  React.useEffect(() => {
    let active = true;
    finance<Doc[]>("/me/documents")
      .then((rows) => {
        if (active) {
          setDocs(rows);
          const id = new URLSearchParams(window.location.search).get("payslip");
          setSelected(rows.find(d => d.kind === "payslip" && d.id === id));
        }
      })
      .catch((error) => {
        if (active) setFeedback(message(error));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);
  if (selected)
    return (
      <DashboardPage>
        <div className="flex gap-2 print:hidden">
          <Button variant="outline" onClick={() => setSelected(undefined)}>
            Back to Payroll
          </Button>
          <Button onClick={() => window.print()}>Print or save PDF</Button>
        </div>
        {selected.kind === "payslip" ? (
          <Payslip doc={selected} />
        ) : selected.category !== "salary" ? (
          <IncomeReceipt doc={selected} />
        ) : (
          <article className="pay-document space-y-4 rounded-lg border bg-background p-6">
            <header>
              <p>Dhanadhara</p>
              <h1 className="text-2xl font-semibold">{selected.title}</h1>
              <p>
                {selected.recipient} · {selected.department === "loans" ? "Loans" : "Real Estate"}
              </p>
            </header>
            <dl className="grid gap-2">
              <div>
                <dt>Receipt number</dt>
                <dd className="break-all">{receiptNumber(selected)}</dd>
              </div>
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
                <dd>{issuedTime(selected.issued_at)}</dd>
              </div>
            </dl>
            <p className="text-lg font-semibold">
              Transfer amount · {formatPaise(selected.amount_paise)}
            </p>
            <p>
              {selected.method?.replaceAll("_", " ")} {selected.destination}
            </p>
            <p className="break-all">Reference {selected.reference}</p>
            {selected.related_payslip && (
              <p className="break-all">Related payslip {selected.related_payslip}</p>
            )}
          </article>
        )}
        <style media="print">{PAY_DOCUMENT_PRINT_CSS}</style>
      </DashboardPage>
    );
  return (
    <DashboardPage>
      <DashboardHeader title="Payroll" />
      <DashboardPanel
        title="Payslips and payment receipts"
        action={
          <ContextHelp label="payslips and receipts">
            Your payslip explains earnings, deductions and net salary after approval. Your receipt
            confirms a settled transfer and shows its reference.
          </ContextHelp>
        }
      >
        {loading ? (
          <p role="status">Loading documents…</p>
        ) : feedback ? (
          <p role="alert">{feedback}</p>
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
                    {d.title} ·{" "}
                    {d.kind === "payslip"
                      ? "Net Salary "
                      : d.category !== "salary"
                        ? "Net Income "
                        : ""}
                    {formatPaise(d.amount_paise)}
                  </strong>
                  <p>
                    {d.month && <>{d.month.slice(0, 7)} / </>}
                    {d.status.replaceAll("_", " ")}
                  </p>
                  <p className="break-all text-xs text-muted-foreground">
                    {receiptNumber(d)} · Issued {issuedTime(d.issued_at)}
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
      {session && PAYROLL_ROLES.has(session.role) && <MyAdvanceRequests />}
      {status === "ready" && me && session && session.role !== "admin" && (
        <PaymentDestination
          lines={
            session.role === "client"
              ? me.profiles.map((profile) => profile.businessLine)
              : session.businessLine === "loans" || session.businessLine === "real_estate"
                ? [session.businessLine]
                : ["loans", "real_estate"]
          }
        />
      )}
    </DashboardPage>
  );
}
