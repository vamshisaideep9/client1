import type { FinanceSchema } from "./finance-client";
import { BRAND_ASSETS, SITE_NAME } from "@/lib/brand";
import { BUSINESS_FACTS } from "@/lib/site";
import { amountInWords, formatAmount } from "@/lib/payroll";
import { formatPaise } from "@/lib/format";

type Doc = FinanceSchema["PayDocument"];
type Line = FinanceSchema["PayLine"];

const ADDRESS = [BUSINESS_FACTS.officeStreet, BUSINESS_FACTS.officeLocality, BUSINESS_FACTS.region]
  .filter(Boolean)
  .join(", ");

function monthLabel(month: string | null | undefined): string {
  if (!month) return "";
  const [year, value] = month.split("-").map(Number);
  return new Date(Date.UTC(year, value - 1, 1))
    .toLocaleString("en-IN", { month: "short", year: "numeric", timeZone: "UTC" })
    .toUpperCase();
}

function dateLabel(day: string | null | undefined): string {
  if (!day) return "—";
  const [year, month, date] = day.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, date)).toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-b border-border py-2">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 break-words font-medium">{value || "—"}</dd>
    </div>
  );
}

function AmountTable({
  caption,
  lines,
  totalLabel,
  total,
  withActual,
}: {
  caption: string;
  lines: Line[];
  totalLabel: string;
  total: number;
  withActual: boolean;
}) {
  return (
    <table className="w-full table-fixed border-collapse text-sm">
      <caption className="bg-muted px-3 py-2 text-left text-xs font-semibold tracking-wide">
        {caption}
      </caption>
      <colgroup>
        <col />
        <col className="w-[6rem] sm:w-[7rem]" />
        {withActual && <col className="w-[6rem] sm:w-[7rem]" />}
      </colgroup>
      <thead>
        <tr className="border-b border-border text-xs text-muted-foreground">
          <th scope="col" className="px-3 py-2 text-left font-medium">
            Component
          </th>
          <th scope="col" className="px-3 py-2 text-right font-medium">
            {withActual ? "Paid Amount" : "Amount"}
          </th>
          {withActual && (
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Actual Amount
            </th>
          )}
        </tr>
      </thead>
      <tbody>
        {lines.map((line) => (
          <tr key={line.key} className="border-b border-border">
            <th scope="row" className="px-3 py-2 text-left font-normal">
              {line.label}
            </th>
            <td className="px-3 py-2 text-right tabular-nums">{formatAmount(line.paid)}</td>
            {withActual && (
              <td className="px-3 py-2 text-right tabular-nums">
                {line.actual == null ? "—" : formatAmount(line.actual)}
              </td>
            )}
          </tr>
        ))}
        {!lines.length && (
          <tr className="border-b border-border">
            <td colSpan={withActual ? 3 : 2} className="px-3 py-2 text-muted-foreground">
              None
            </td>
          </tr>
        )}
      </tbody>
      <tfoot>
        <tr className="font-semibold">
          <th scope="row" className="px-3 py-2 text-left">
            {totalLabel}
          </th>
          <td className="px-3 py-2 text-right tabular-nums">{formatAmount(total)}</td>
          {withActual && <td />}
        </tr>
      </tfoot>
    </table>
  );
}

/** A4 payslip in the layout of a standard Indian payslip (CS-031). */
export function Payslip({ doc }: { doc: Doc }) {
  const earnings = doc.earning_lines ?? [];
  const deductions = doc.deduction_lines ?? [];
  const gross = doc.gross_paise ?? earnings.reduce((total, line) => total + line.paid, 0);
  const deducted = doc.deductions_paise ?? deductions.reduce((total, line) => total + line.paid, 0);
  const lossDays = (doc.loss_units ?? 0) / 4;
  const payable = doc.payable_days ?? 0;
  return (
    <article
      aria-label={`Payslip for ${monthLabel(doc.month)}`}
      className="pay-document mx-auto w-full max-w-[52rem] space-y-6 rounded-lg border bg-background p-4 text-foreground sm:p-8"
    >
      {doc.demo && (
        <p role="status" className="rounded-md border px-3 py-2 text-sm font-semibold">
          Demo · No real money
        </p>
      )}
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-4">
        <div className="space-y-1">
          <h1 className="text-xl tracking-wide sm:text-2xl">
            <span className="font-bold">PAYSLIP</span>{" "}
            <span className="font-light text-muted-foreground">{monthLabel(doc.month)}</span>
          </h1>
          <p className="font-semibold">{SITE_NAME}</p>
          <p className="text-sm text-muted-foreground">{ADDRESS}</p>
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
      <section aria-labelledby="payslip-employee">
        <h2 id="payslip-employee" className="text-lg font-semibold">
          {doc.recipient}
        </h2>
        <dl className="mt-2 grid grid-cols-2 gap-x-6 sm:grid-cols-4">
          <Field label="Employee Number" value={doc.employee_code ?? ""} />
          <Field label="Date Joined" value={dateLabel(doc.date_joined)} />
          <Field label="Department" value={doc.department === "loans" ? "Loans" : "Real Estate"} />
          <Field label="Designation" value={doc.designation ?? ""} />
          <Field label="Payment Mode" value={doc.payment_mode ?? ""} />
          <Field label="Bank" value={doc.bank ?? ""} />
          <Field label="IFSC" value={doc.ifsc ?? ""} />
          <Field label="Bank Account" value={doc.bank_account ?? ""} />
        </dl>
      </section>
      <section aria-labelledby="payslip-days">
        <h2 id="payslip-days" className="bg-muted px-3 py-2 text-xs font-semibold tracking-wide">
          SALARY DETAILS
        </h2>
        <dl className="grid grid-cols-2 gap-x-6 px-3 sm:grid-cols-4">
          <Field label="Actual Payable Days" value={payable.toFixed(2)} />
          <Field label="Total Working Days" value={(doc.working_days ?? 0).toFixed(2)} />
          <Field label="Loss Of Pay Days" value={lossDays.toFixed(2)} />
          <Field label="Days Payable" value={Math.max(0, payable - lossDays).toFixed(2)} />
        </dl>
      </section>
      <div className="grid items-start gap-6 md:grid-cols-2">
        <AmountTable
          caption="EARNINGS"
          lines={earnings}
          totalLabel="Gross Salary (A)"
          total={gross}
          withActual
        />
        <AmountTable
          caption="TAXES & DEDUCTIONS"
          lines={deductions}
          totalLabel="Total Deductions (B)"
          total={deducted}
          withActual={false}
        />
      </div>
      <section aria-label="Net salary" className="space-y-1 rounded-md bg-muted px-4 py-3">
        <p className="flex flex-wrap items-baseline justify-between gap-2 font-semibold">
          <span>Net Salary Payable (A − B)</span>
          <span className="text-lg tabular-nums">{formatAmount(doc.amount_paise)}</span>
        </p>
        <p className="text-sm">
          <span className="text-muted-foreground">Net Salary in words: </span>
          {amountInWords(doc.amount_paise)}
        </p>
      </section>
      {doc.ytd_earnings != null && (
        <p className="text-sm">
          Recorded earnings since {dateLabel(doc.ytd_from)}: {formatPaise(doc.ytd_earnings)} ·
          deductions {formatPaise(doc.ytd_deductions ?? 0)}
        </p>
      )}
      <p className="break-all text-xs text-muted-foreground">
        Status {doc.status.replaceAll("_", " ")} · Reference {doc.reference}
        {doc.related_payslip ? ` · Corrects payslip ${doc.related_payslip}` : ""}
      </p>
      <footer className="space-y-1 border-t border-border pt-3 text-xs text-muted-foreground">
        <p>Notes: All amounts are in INR.</p>
        <p>Paid Amount is the amount after loss-of-pay adjustments.</p>
        <p>Actual Amount is the amount in the salary structure.</p>
        <p>* This is a computer-generated statement and does not require a signature.</p>
      </footer>
    </article>
  );
}

export const PAY_DOCUMENT_PRINT_CSS =
  "@page{size:A4;margin:12mm} body *{visibility:hidden} .pay-document,.pay-document *{visibility:visible} .pay-document{position:absolute;inset:0 auto auto 0;width:100%;max-width:none;border:0;padding:0;-webkit-print-color-adjust:exact;print-color-adjust:exact}";

const CATEGORY_LABELS: Record<string, string> = {
  commission: "Agent commission",
  cashback: "Fee cashback",
  referral_bonus: "Referral bonus",
  contest_reward: "Agent contest prize",
};

/** Agent or Client receipt: Gross Income (A), TDS (B), Net Income (A − B) (CS-034). */
export function IncomeReceipt({ doc }: { doc: Doc }) {
  const issued = doc.issued_at.slice(0, 10);
  const gross = doc.gross_paise ?? doc.amount_paise;
  const deducted = doc.deductions_paise ?? 0;
  return (
    <article
      aria-label={`Payment receipt ${dateLabel(issued)}`}
      className="pay-document mx-auto w-full max-w-[52rem] space-y-6 rounded-lg border bg-background p-4 text-foreground sm:p-8"
    >
      {doc.demo && (
        <p role="status" className="rounded-md border px-3 py-2 text-sm font-semibold">
          Demo · No real money
        </p>
      )}
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-4">
        <div className="space-y-1">
          <h1 className="text-xl tracking-wide sm:text-2xl">
            <span className="font-bold">RECEIPT</span>{" "}
            <span className="font-light text-muted-foreground">
              {dateLabel(issued).toUpperCase()}
            </span>
          </h1>
          <p className="font-semibold">{SITE_NAME}</p>
          <p className="text-sm text-muted-foreground">{ADDRESS}</p>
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
      <section aria-labelledby="receipt-recipient">
        <h2 id="receipt-recipient" className="text-lg font-semibold">
          {doc.recipient}
        </h2>
        <dl className="mt-2 grid grid-cols-2 gap-x-6 sm:grid-cols-4">
          <Field label="Payment For" value={CATEGORY_LABELS[doc.category] ?? doc.category} />
          <Field label="Department" value={doc.department === "loans" ? "Loans" : "Real Estate"} />
          <Field label="Status" value={doc.status.replaceAll("_", " ")} />
          <Field label="Payment Mode" value={doc.payment_mode ?? ""} />
          <Field label="Bank" value={doc.bank ?? ""} />
          <Field label="Account / UPI" value={doc.bank_account ?? ""} />
          <Field label="Reference" value={doc.reference} />
        </dl>
      </section>
      <div className="grid items-start gap-6 md:grid-cols-2">
        <AmountTable
          caption="INCOME"
          lines={doc.earning_lines ?? []}
          totalLabel="Gross Income (A)"
          total={gross}
          withActual={false}
        />
        <AmountTable
          caption="TAXES & DEDUCTIONS"
          lines={doc.deduction_lines ?? []}
          totalLabel="Total Deductions (B)"
          total={deducted}
          withActual={false}
        />
      </div>
      <section aria-label="Net income" className="space-y-1 rounded-md bg-muted px-4 py-3">
        <p className="flex flex-wrap items-baseline justify-between gap-2 font-semibold">
          <span>Net Income (A − B)</span>
          <span className="text-lg tabular-nums">{formatAmount(doc.amount_paise)}</span>
        </p>
        <p className="text-sm">
          <span className="text-muted-foreground">Net Income in words: </span>
          {amountInWords(doc.amount_paise)}
        </p>
      </section>
      <footer className="space-y-1 border-t border-border pt-3 text-xs text-muted-foreground">
        <p>Notes: All amounts are in INR.</p>
        <p>TDS is withheld at the rate recorded when the payment was authorized.</p>
        <p>* This is a computer-generated statement and does not require a signature.</p>
      </footer>
    </article>
  );
}
