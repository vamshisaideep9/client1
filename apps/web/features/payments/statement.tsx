"use client";

import * as React from "react";
import { Button } from "@/components/ui/button";
import { apiDownload } from "@/lib/api/client";
import { BRAND_ASSETS, SITE_NAME, brandedFilename } from "@/lib/brand";
import { amountInWords, formatAmount } from "@/lib/payroll";
import { ACCESS_LINES } from "@/lib/sub-admin-access";
import {
  STATEMENT_PERIODS,
  isAvailablePeriod,
  periodLabel,
  periodStart,
  shiftPeriod,
  todayIst,
  type StatementPeriod,
} from "@/lib/statement-period";
import { finance, message, selectClass, type FinanceSchema, type Line } from "./finance-client";
import { PAY_DOCUMENT_PRINT_CSS, PAYSLIP_ADDRESS } from "./payslip";

/**
 * The pay-document print view, plus: everything that neither holds nor sits in
 * the statement leaves the printed layout, so a statement shown inside a longer
 * page prints without blank pages after it.
 */
export const STATEMENT_PRINT_CSS = `${PAY_DOCUMENT_PRINT_CSS} body *:not(:has(.pay-document)):not(.pay-document):not(.pay-document *){display:none!important}`;

export type EarningsStatement = FinanceSchema["EarningsStatement"];
type Group = FinanceSchema["StatementGroup"];

/** Your own statement, or an Agent's or Client's for their department's Finance. */
export type StatementSource = { kind: "me" } | { kind: "person"; userId: string; line: Line };

const ROLE_LABELS: Record<EarningsStatement["role"], string> = {
  agent: "Agent",
  client: "Client",
};
const SHORT_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "03 Nov 2026" for "2026-11-03". */
export function statementDay(day: string): string {
  const [year, month, date] = day.split("-").map(Number);
  return `${String(date).padStart(2, "0")} ${SHORT_MONTHS[month - 1]} ${year}`;
}

/** The API path of a statement (``export`` for its CSV). */
export function statementPath(
  source: StatementSource,
  period: StatementPeriod,
  start: string,
  line: Line | undefined,
  exportCsv = false,
): string {
  const params = new URLSearchParams({ period, start });
  const chosen = source.kind === "person" ? source.line : line;
  if (chosen) params.set("line", chosen);
  const base =
    source.kind === "person"
      ? `/statements/${encodeURIComponent(source.userId)}`
      : "/me/statement";
  return `${base}${exportCsv ? "/export" : ""}?${params}`;
}

/** The CSV file name the API also sends. */
export function statementFilename(doc: EarningsStatement): string {
  const code = doc.code.replace(/[^A-Za-z0-9-]/g, "").slice(0, 24);
  const parts = ["earnings-statement", code, doc.business_line.replace("_", "-"), doc.period];
  return brandedFilename(`${parts.filter(Boolean).join("-")}-${doc.start}.csv`);
}

function rowReference(row: Group["rows"][number]): string {
  return row.references?.length ? row.references.join("; ") : row.description;
}

function EarningsGroup({ group }: { group: Group }) {
  return (
    <table className="w-full table-fixed border-collapse text-sm">
      <caption className="bg-muted px-3 py-2 text-left text-xs font-semibold tracking-wide">
        {group.label.toUpperCase()}
      </caption>
      <colgroup>
        <col className="w-[6.5rem]" />
        <col />
        <col className="w-[6.5rem] sm:w-[7rem]" />
      </colgroup>
      <thead>
        <tr className="border-b border-border text-xs text-muted-foreground">
          <th scope="col" className="px-3 py-2 text-left font-medium">
            Date
          </th>
          <th scope="col" className="px-3 py-2 text-left font-medium">
            Reference
          </th>
          <th scope="col" className="px-3 py-2 text-right font-medium">
            Amount
          </th>
        </tr>
      </thead>
      <tbody>
        {group.rows.map((row) => (
          <tr key={row.payout_id} className="border-b border-border align-top">
            <td className="px-3 py-2 tabular-nums">{statementDay(row.paid_on)}</td>
            <th scope="row" className="break-words px-3 py-2 text-left font-normal">
              {rowReference(row)}
            </th>
            <td className="px-3 py-2 text-right tabular-nums">{formatAmount(row.gross_paise)}</td>
          </tr>
        ))}
        {!group.rows.length && (
          <tr className="border-b border-border">
            <td colSpan={3} className="px-3 py-2 text-muted-foreground">
              None
            </td>
          </tr>
        )}
      </tbody>
      <tfoot>
        <tr className="font-semibold">
          <th scope="row" colSpan={2} className="px-3 py-2 text-left">
            Subtotal
          </th>
          <td className="px-3 py-2 text-right tabular-nums">
            {formatAmount(group.subtotal_paise)}
          </td>
        </tr>
      </tfoot>
    </table>
  );
}

/** The printable statement: earnings beside deductions, totals and net in words. */
export function StatementDocument({ doc }: { doc: EarningsStatement }) {
  const paid = doc.earnings.some((group) => group.rows.length);
  return (
    <article
      aria-label={`Earnings statement ${doc.label}`}
      className="pay-document mx-auto w-full max-w-[56rem] space-y-6 rounded-lg border bg-background p-4 text-foreground sm:p-8"
    >
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-4">
        <div className="space-y-1">
          <h2 className="text-xl tracking-wide sm:text-2xl">
            <span className="font-bold">EARNINGS STATEMENT</span>{" "}
            <span className="font-light text-muted-foreground">{doc.label.toUpperCase()}</span>
          </h2>
          <p className="font-semibold">{SITE_NAME}</p>
          <p className="text-sm text-muted-foreground">{PAYSLIP_ADDRESS}</p>
        </div>
        {/* eslint-disable-next-line @next/next/no-img-element -- print-safe static brand asset */}
        <img
          src={BRAND_ASSETS.horizontal.src}
          width={BRAND_ASSETS.horizontal.width}
          height={BRAND_ASSETS.horizontal.height}
          alt={SITE_NAME}
          className="h-10 w-auto sm:h-12"
        />
      </header>
      <section aria-label="Statement details">
        <p className="text-lg font-semibold">{doc.recipient}</p>
        <dl className="mt-2 grid grid-cols-2 gap-x-6 sm:grid-cols-4">
          <Detail label="Role" value={ROLE_LABELS[doc.role]} />
          <Detail label={doc.role === "agent" ? "Agent Code" : "Customer Code"} value={doc.code} />
          <Detail label="Department" value={ACCESS_LINES[doc.business_line]} />
          <Detail
            label="Period"
            value={`${statementDay(doc.start)} – ${statementDay(doc.end)}`}
          />
        </dl>
      </section>
      {!paid && (
        <p className="rounded-md border px-3 py-2 text-sm">
          No payments were settled in this period.
        </p>
      )}
      <div className="grid items-start gap-6 md:grid-cols-2">
        <section aria-label="Earnings" className="space-y-4">
          {doc.earnings.map((group) => (
            <EarningsGroup key={group.category} group={group} />
          ))}
          <p className="flex justify-between gap-2 border-t border-border px-3 pt-2 font-semibold">
            <span>Total Earnings (A)</span>
            <span className="tabular-nums">{formatAmount(doc.total_earnings_paise)}</span>
          </p>
        </section>
        <section aria-label="Deductions">
          <table className="w-full table-fixed border-collapse text-sm">
            <caption className="bg-muted px-3 py-2 text-left text-xs font-semibold tracking-wide">
              TAXES &amp; DEDUCTIONS
            </caption>
            <colgroup>
              <col />
              <col className="w-[6.5rem] sm:w-[7rem]" />
            </colgroup>
            <thead>
              <tr className="border-b border-border text-xs text-muted-foreground">
                <th scope="col" className="px-3 py-2 text-left font-medium">
                  Component
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Amount
                </th>
              </tr>
            </thead>
            <tbody>
              {doc.deductions.map((line) => (
                <tr key={line.key + (line.bps ?? "")} className="border-b border-border">
                  <th scope="row" className="px-3 py-2 text-left font-normal">
                    {line.label}
                  </th>
                  <td className="px-3 py-2 text-right tabular-nums">{formatAmount(line.paise)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="font-semibold">
                <th scope="row" className="px-3 py-2 text-left">
                  Total Deductions (B)
                </th>
                <td className="px-3 py-2 text-right tabular-nums">
                  {formatAmount(doc.total_deductions_paise)}
                </td>
              </tr>
            </tfoot>
          </table>
        </section>
      </div>
      <section aria-label="Net paid" className="space-y-1 rounded-md bg-muted px-4 py-3">
        <p className="flex flex-wrap items-baseline justify-between gap-2 font-semibold">
          <span>Net Paid (A − B)</span>
          <span className="text-lg tabular-nums">{formatAmount(doc.net_paid_paise)}</span>
        </p>
        <p className="text-sm">
          <span className="text-muted-foreground">Net Paid in words: </span>
          {amountInWords(doc.net_paid_paise)}
        </p>
      </section>
      <footer className="space-y-1 border-t border-border pt-3 text-xs text-muted-foreground">
        <p>Notes: All amounts are in INR. Payments are listed by the date they were settled.</p>
        <p>TDS and GST are shown at the rates recorded when each payment was authorized.</p>
        <p>* This is a computer-generated statement and does not require a signature.</p>
      </footer>
    </article>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-b border-border py-2">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="break-words font-medium">{value || "—"}</dd>
    </div>
  );
}

/**
 * Weekly, monthly or financial-year earnings statement with print and CSV
 * download (round 4 slice 10). The API decides who may read it.
 */
export function Statement({ source }: { source: StatementSource }) {
  const today = todayIst();
  const [period, setPeriod] = React.useState<StatementPeriod>("month");
  const [start, setStart] = React.useState(() => periodStart("month", today));
  const [line, setLine] = React.useState<Line>();
  const [doc, setDoc] = React.useState<EarningsStatement>();
  const [error, setError] = React.useState("");
  const [loading, setLoading] = React.useState(true);
  const [revision, setRevision] = React.useState(0);
  const [downloading, setDownloading] = React.useState(false);
  const [feedback, setFeedback] = React.useState("");
  const path = statementPath(source, period, start, line);
  React.useEffect(() => {
    let live = true;
    setLoading(true);
    setError("");
    finance<EarningsStatement>(path)
      .then((value) => {
        if (live) setDoc(value);
      })
      .catch((reason) => {
        if (live) {
          setDoc(undefined);
          setError(message(reason));
        }
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, [path, revision]);

  const previous = shiftPeriod(period, start, -1);
  const next = shiftPeriod(period, start, 1);
  function choosePeriod(value: StatementPeriod) {
    const anchor = start > today ? today : start;
    setPeriod(value);
    setStart(periodStart(value, anchor));
  }
  async function download() {
    if (!doc) return;
    setDownloading(true);
    setFeedback("");
    const result = await apiDownload(
      "/api/v1/finance" + statementPath(source, period, start, line, true),
      statementFilename(doc),
    );
    setDownloading(false);
    setFeedback(result.ok ? "Statement CSV downloaded." : result.error);
  }
  // A statement still on screen from another period or department is never
  // printed or downloaded under the new choice.
  const current =
    doc && doc.period === period && doc.start === start && (!line || doc.business_line === line)
      ? doc
      : undefined;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3 print:hidden">
        <div role="group" aria-label="Statement period" className="inline-flex rounded-md border">
          {(Object.keys(STATEMENT_PERIODS) as StatementPeriod[]).map((value) => (
            <Button
              key={value}
              type="button"
              size="sm"
              variant={period === value ? "default" : "ghost"}
              aria-pressed={period === value}
              onClick={() => choosePeriod(value)}
            >
              {STATEMENT_PERIODS[value]}
            </Button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant="outline"
            aria-label={`Previous ${period}`}
            disabled={!isAvailablePeriod(previous, today)}
            onClick={() => setStart(previous)}
          >
            ‹ Previous
          </Button>
          <p aria-live="polite" className="min-w-[10rem] text-center text-sm font-semibold">
            {periodLabel(period, start)}
          </p>
          <Button
            type="button"
            size="sm"
            variant="outline"
            aria-label={`Next ${period}`}
            disabled={!isAvailablePeriod(next, today)}
            onClick={() => setStart(next)}
          >
            Next ›
          </Button>
        </div>
        {source.kind === "me" && doc && doc.lines.length > 1 && (
          <label className="grid gap-1 text-sm">
            Department
            <select
              className={selectClass}
              value={line ?? doc.business_line}
              onChange={(e) => setLine(e.target.value as Line)}
            >
              {doc.lines.map((value) => (
                <option key={value} value={value}>
                  {ACCESS_LINES[value]}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="flex flex-wrap gap-2 sm:ml-auto">
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={!current}
            onClick={() => window.print()}
          >
            Print or save PDF
          </Button>
          <Button
            type="button"
            size="sm"
            disabled={!current || downloading}
            onClick={() => void download()}
          >
            {downloading ? "Downloading…" : "Download CSV"}
          </Button>
        </div>
      </div>
      {feedback && (
        <p role="status" className="text-sm print:hidden">
          {feedback}
        </p>
      )}
      {loading && !current ? (
        <p role="status">Loading statement…</p>
      ) : error ? (
        <div role="alert" className="flex flex-wrap items-center gap-3 text-sm">
          {error}
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => setRevision((x) => x + 1)}
          >
            Try again
          </Button>
        </div>
      ) : current ? (
        <>
          <StatementDocument doc={current} />
          <style media="print">{STATEMENT_PRINT_CSS}</style>
        </>
      ) : null}
    </div>
  );
}

/** Finance picks an Agent or Client of the department and reads their statement. */
export function StatementWorkspace({ line }: { line: Line }) {
  const [people, setPeople] = React.useState<FinanceSchema["StatementPerson"][]>();
  const [person, setPerson] = React.useState("");
  const [error, setError] = React.useState("");
  React.useEffect(() => {
    let live = true;
    setPeople(undefined);
    setPerson("");
    setError("");
    finance<FinanceSchema["StatementPerson"][]>(`/statements/people?line=${line}`)
      .then((value) => {
        if (live) setPeople(value);
      })
      .catch((reason) => {
        if (live) setError(message(reason));
      });
    return () => {
      live = false;
    };
  }, [line]);
  return (
    <div className="space-y-4">
      {error ? (
        <p role="alert">{error}</p>
      ) : !people ? (
        <p role="status">Loading Agents and Clients…</p>
      ) : !people.length ? (
        <p>No Agent or Client has been paid in this department yet.</p>
      ) : (
        <label className="grid max-w-sm gap-1 text-sm print:hidden">
          Agent or Client
          <select
            className={selectClass}
            value={person}
            onChange={(e) => setPerson(e.target.value)}
          >
            <option value="">Choose a person</option>
            {people.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name} · {ROLE_LABELS[item.role]}
                {item.code ? ` · ${item.code}` : ""}
              </option>
            ))}
          </select>
        </label>
      )}
      {person && <Statement key={person + line} source={{ kind: "person", userId: person, line }} />}
    </div>
  );
}
