import { issuedTime, receiptNumber } from "@/lib/receipt";
import * as React from "react";
import type { FinanceSchema, Line as BusinessLine } from "./finance-client";
import { AttendanceBreakdownDialog } from "./attendance-breakdown";
import { BRAND_ASSETS, SITE_NAME } from "@/lib/brand";
import { BUSINESS_FACTS } from "@/lib/site";
import {
  amountInWords,
  formatAmount,
  isSpecialAllowanceLine,
  payslipDeductions,
  payslipEarnings,
} from "@/lib/payroll";

type Doc = FinanceSchema["PayDocument"];
type Line = FinanceSchema["PayLine"];

const ADDRESS = [BUSINESS_FACTS.officeStreet, BUSINESS_FACTS.officeLocality, BUSINESS_FACTS.region]
  .filter(Boolean)
  .join(", ");

/** The payslip letterhead address as the client gave it (client feedback round 4). */
export const PAYSLIP_ADDRESS = "Dhanadhara Sole Proprietorship, APHB Colony, Vikarabad, 501101";
const DASH = "—";

/** "November 2026" for "2026-11-01". */
export function payslipMonth(month: string | null | undefined): string {
  if (!month) return "";
  const [year, value] = month.split("-").map(Number);
  return new Date(Date.UTC(year, value - 1, 1)).toLocaleDateString("en-IN", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

function dateLabel(day: string | null | undefined): string {
  if (!day) return DASH;
  const [year, month, date] = day.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, date)).toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

function text(value: string | null | undefined): string {
  return value?.trim() ? value : DASH;
}

function dayCount(value: number | null | undefined): string {
  return value == null ? DASH : String(Number(value.toFixed(2)));
}

function departmentLabel(department: string): string {
  if (department === "loans") return "Loans";
  if (department === "real_estate") return "Real Estate";
  return text(department);
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="grid grid-cols-[minmax(0,8rem)_minmax(0,1fr)] gap-x-3 border-b border-border px-3 py-1.5 last:border-b-0 print:py-1">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="break-words font-medium">{value || DASH}</dd>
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

const CELL = "border border-border px-3 py-1.5 print:py-1";
const AMOUNT = `${CELL} text-right tabular-nums`;

/** One amount row; the label cell can hold the attendance calculation trigger. */
function PayRow({
  label,
  paid,
  indent,
}: {
  label: React.ReactNode;
  paid: number;
  indent?: boolean;
}) {
  return (
    <tr>
      <th scope="row" className={`${CELL} text-left font-normal ${indent ? "pl-7" : ""}`}>
        {label}
      </th>
      <td className={AMOUNT}>{formatAmount(paid)}</td>
    </tr>
  );
}

/** Empty rows that line both tables' totals up when they sit side by side. */
function Filler({ count }: { count: number }) {
  return (
    <>
      {Array.from({ length: count }, (_, index) => (
        <tr key={index} aria-hidden="true" className="hidden md:table-row print:table-row">
          <td className={CELL}>&nbsp;</td>
          <td className={CELL} />
        </tr>
      ))}
    </>
  );
}

function PayTable({
  id,
  caption,
  totalLabel,
  total,
  filler,
  children,
}: {
  id: string;
  caption: string;
  totalLabel: string;
  total: number;
  filler: number;
  children: React.ReactNode;
}) {
  return (
    <table className="w-full table-fixed border-collapse text-sm">
      <caption
        id={id}
        className="border border-b-0 border-border bg-muted px-3 py-2 text-left font-semibold"
      >
        {caption}
      </caption>
      <colgroup>
        <col />
        <col className="w-[7.5rem]" />
      </colgroup>
      <thead>
        <tr className="text-xs text-muted-foreground">
          <th scope="col" className={`${CELL} text-left font-medium`}>
            Component
          </th>
          <th scope="col" className={`${CELL} text-right font-medium`}>
            Amount (₹)
          </th>
        </tr>
      </thead>
      {children}
      <tbody>
        <Filler count={filler} />
      </tbody>
      <tfoot>
        <tr className="font-semibold">
          <th scope="row" className={`${CELL} text-left`}>
            {totalLabel}
          </th>
          <td className={AMOUNT}>{formatAmount(total)}</td>
        </tr>
      </tfoot>
    </table>
  );
}

/**
 * Monthly payslip in the client's layout (CS-031, client feedback round 4):
 * letterhead, employee details in two columns, earnings beside deductions,
 * totals and the net salary in figures and words. Printed on one A4 page.
 */
export function Payslip({ doc }: { doc: Doc }) {
  const earnings = payslipEarnings(doc.earning_lines ?? []);
  const deductions = payslipDeductions(doc.deduction_lines ?? []);
  const gross = doc.gross_paise ?? earnings.reduce((total, line) => total + line.paid, 0);
  const deducted = doc.deductions_paise ?? deductions.reduce((total, line) => total + line.paid, 0);
  const lopDays = doc.lop_days ?? (doc.loss_units ?? 0) / 4;
  const knownDays = Boolean(doc.working_days);
  const period = payslipMonth(doc.month);
  const basic = earnings.find((line) => line.key.startsWith("salary:"));
  const special = earnings.filter(isSpecialAllowanceLine);
  const before = earnings.filter((line) => line.key.startsWith("salary:"));
  const after = earnings.filter(
    (line) => !line.key.startsWith("salary:") && !isSpecialAllowanceLine(line),
  );
  const earningRows = earnings.length + (special.length ? 1 : 0) || 1;
  const deductionRows = deductions.length || 1;
  const rows = Math.max(earningRows, deductionRows);
  const left: [string, string][] = [
    ["Emp ID", text(doc.employee_code)],
    ["Emp name", text(doc.recipient)],
    ["Department", departmentLabel(doc.department)],
    ["Designation", text(doc.designation)],
    ["Gender", text(doc.gender)],
    ["DOB", dateLabel(doc.date_of_birth)],
    ["Date of joining", dateLabel(doc.date_joined)],
    ["Payable days", knownDays ? dayCount(doc.payable_days) : DASH],
    ["LOP", dayCount(lopDays)],
    ["No. of working days in the month", knownDays ? dayCount(doc.working_days) : DASH],
  ];
  const right: [string, string][] = [
    ["Location", text(doc.work_location)],
    ["Bank name", text(doc.bank)],
    ["Bank A/c no", text(doc.bank_account)],
    ["IFSC code", text(doc.ifsc)],
    ["PAN number", text(doc.pan_masked)],
    ["UAN number", text(doc.uan)],
    ["PF number", text(doc.pf_number)],
  ];
  const basicLabel = (line: Line) =>
    line === basic && doc.month ? (
      <>
        <AttendanceBreakdownDialog
          line={doc.department as BusinessLine}
          month={doc.month}
          payslipId={doc.id}
          triggerLabel={`${line.label}, view attendance calculation`}
          triggerClassName="h-auto min-h-0 justify-start whitespace-normal p-0 text-left text-sm font-normal underline print:hidden"
        >
          {line.label}
        </AttendanceBreakdownDialog>
        <span className="hidden print:inline">{line.label}</span>
      </>
    ) : (
      line.label
    );
  return (
    <article
      aria-label={`Payslip for ${period}`}
      className="pay-document payslip mx-auto w-full max-w-[52rem] space-y-5 rounded-lg border bg-background p-4 text-foreground sm:p-8 print:space-y-3 print:text-[12px]"
    >
      <header className="space-y-3 border-b border-border pb-4 print:pb-3">
        <div className="grid items-center gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)_minmax(0,1fr)] print:grid-cols-[minmax(0,1fr)_minmax(0,2fr)_minmax(0,1fr)]">
          {/* eslint-disable-next-line @next/next/no-img-element -- print-safe static brand asset */}
          <img
            src={BRAND_ASSETS.horizontal.src}
            width={BRAND_ASSETS.horizontal.width}
            height={BRAND_ASSETS.horizontal.height}
            alt={SITE_NAME}
            className="h-11 w-auto justify-self-start sm:h-12"
          />
          <p className="text-sm sm:text-center">{PAYSLIP_ADDRESS}</p>
        </div>
        <h1 className="text-lg font-semibold sm:text-center sm:text-xl print:text-center">
          Payslip for the month of {period}
        </h1>
      </header>
      <section aria-labelledby="payslip-employee">
        <h2 id="payslip-employee" className="sr-only">
          Employee details
        </h2>
        <div className="grid gap-3 md:grid-cols-2 md:gap-0 print:grid-cols-2 print:gap-0">
          <dl className="rounded-md border border-border text-sm md:rounded-r-none print:rounded-none">
            {left.map(([label, value]) => (
              <Field key={label} label={label} value={value} />
            ))}
          </dl>
          <dl className="rounded-md border border-border text-sm md:-ml-px md:rounded-l-none print:-ml-px print:rounded-none">
            {right.map(([label, value]) => (
              <Field key={label} label={label} value={value} />
            ))}
          </dl>
        </div>
      </section>
      <div className="grid items-start gap-5 md:grid-cols-2 md:gap-0 print:grid-cols-2 print:gap-0">
        <PayTable
          id="payslip-earnings"
          caption="Earnings"
          totalLabel="Total earnings"
          total={gross}
          filler={rows - earningRows}
        >
          <tbody>
            {before.map((line) => (
              <PayRow key={line.key} label={basicLabel(line)} paid={line.paid} />
            ))}
          </tbody>
          {special.length > 0 && (
            <tbody>
              <tr>
                <th scope="rowgroup" colSpan={2} className={`${CELL} text-left font-medium`}>
                  Special allowance
                </th>
              </tr>
              {special.map((line) => (
                <PayRow key={line.key} label={line.label} paid={line.paid} indent />
              ))}
            </tbody>
          )}
          <tbody>
            {after.map((line) => (
              <PayRow key={line.key} label={line.label} paid={line.paid} />
            ))}
            {!earnings.length && (
              <tr>
                <td colSpan={2} className={`${CELL} text-muted-foreground`}>
                  None
                </td>
              </tr>
            )}
          </tbody>
        </PayTable>
        <div className="md:-ml-px print:-ml-px">
          <PayTable
            id="payslip-deductions"
            caption="Deductions"
            totalLabel="Total deductions"
            total={deducted}
            filler={rows - deductionRows}
          >
            <tbody>
              {deductions.map((line) => (
                <PayRow key={line.key} label={line.label} paid={line.paid} />
              ))}
              {!deductions.length && (
                <tr>
                  <td colSpan={2} className={`${CELL} text-muted-foreground`}>
                    None
                  </td>
                </tr>
              )}
            </tbody>
          </PayTable>
        </div>
      </div>
      <section
        aria-labelledby="payslip-net"
        className="space-y-1 rounded-md border border-border bg-muted px-4 py-3 print:rounded-none print:py-2"
      >
        <p className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-base font-semibold print:text-sm">
          <span id="payslip-net">Net salary (Gross income − deductions)</span>
          <span className="text-lg tabular-nums print:text-base">
            ₹{formatAmount(doc.amount_paise)}
          </span>
        </p>
        <p className="text-sm">
          <span className="text-muted-foreground">Net salary in words: </span>
          <span className="font-medium">{amountInWords(doc.amount_paise)}</span>
        </p>
      </section>
      <p className="break-all text-xs text-muted-foreground">
        Receipt number {receiptNumber(doc)} · Issued {issuedTime(doc.issued_at)}
        {doc.related_payslip ? ` · Corrects payslip PAY-${doc.related_payslip}` : ""}
      </p>
      {!basic && doc.month && <AttendanceBreakdownDialog
        line={doc.department as BusinessLine} month={doc.month} payslipId={doc.id}
        triggerClassName="h-auto p-0 print:hidden"
      />}
      <footer className="space-y-1 border-t border-border pt-3 text-center text-xs">
        <p className="text-sm font-semibold">{SITE_NAME}</p>
        <p className="text-muted-foreground">
          This is a computer-generated payslip and does not require a signature.
        </p>
      </footer>
    </article>
  );
}

/**
 * Print view for payslips and receipts (no PDF library): A4 portrait, only the
 * document, black text on white with table borders.
 */
export const PAY_DOCUMENT_PRINT_CSS =
  "@page{size:A4 portrait;margin:12mm} body *{visibility:hidden} .pay-document,.pay-document *{visibility:visible} .pay-document{position:absolute;inset:0 auto auto 0;width:100%;max-width:none;margin:0;border:0;padding:0;border-radius:0;background:#fff;color:#000;-webkit-print-color-adjust:exact;print-color-adjust:exact} .pay-document header,.pay-document footer{display:block!important} .pay-document header.flex{display:flex!important} .pay-document *{color:#000!important} .pay-document .border,.pay-document .border-b,.pay-document .border-t,.pay-document th,.pay-document td{border-color:#000} .pay-document .bg-muted{background:#f1f3f5} .pay-document tr,.pay-document section,.pay-document dl{break-inside:avoid}";

const CATEGORY_LABELS: Record<string, string> = {
  commission: "Agent commission",
  cashback: "Fee cashback",
  referral_bonus: "Referral bonus",
  contest_reward: "Agent contest prize",
};

/** Agent or Client receipt: Gross Income (A), TDS and GST (B), Net Income (A − B) (CS-034, round 4). */
export function IncomeReceipt({ doc }: { doc: Doc }) {
  const issued = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" }).format(new Date(doc.issued_at));
  const gross = doc.gross_paise ?? doc.amount_paise;
  const deducted = doc.deductions_paise ?? 0;
  return (
    <article
      aria-label={`Payment receipt ${issued}`}
      className="pay-document mx-auto w-full max-w-[52rem] space-y-6 rounded-lg border bg-background p-4 text-foreground sm:p-8"
    >
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-4">
        <div className="space-y-1">
          <h1 className="text-xl tracking-wide sm:text-2xl">
            <span className="font-bold">RECEIPT</span>{" "}
            <span className="font-light text-muted-foreground">
              {issued.toUpperCase()}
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
          <ReceiptField label="Receipt number" value={receiptNumber(doc)} />
          <ReceiptField label="Issued" value={issuedTime(doc.issued_at)} />
          <ReceiptField label="Payment For" value={CATEGORY_LABELS[doc.category] ?? doc.category} />
          <ReceiptField
            label="Department"
            value={doc.department === "loans" ? "Loans" : "Real Estate"}
          />
          <ReceiptField label="Status" value={doc.status.replaceAll("_", " ")} />
          <ReceiptField label="Payment Mode" value={doc.payment_mode ?? ""} />
          <ReceiptField label="Bank" value={doc.bank ?? ""} />
          <ReceiptField label="Account / UPI" value={doc.bank_account ?? ""} />
          <ReceiptField label="Reference" value={doc.reference} />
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
        <p>TDS and GST are withheld at the rates recorded when the payment was authorized.</p>
        <p>* This is a computer-generated statement and does not require a signature.</p>
      </footer>
    </article>
  );
}

/** Receipt detail cell (the receipt keeps its CS-034 layout). */
function ReceiptField({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-b border-border py-2">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 break-words font-medium">{value || "—"}</dd>
    </div>
  );
}
