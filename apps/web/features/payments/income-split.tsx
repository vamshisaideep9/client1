import { formatPaise } from "@/lib/format";
import { formatRate } from "@/lib/payroll";

/**
 * Gross Income, TDS and Net Income for an Agent or Client payment (CS-034).
 * Rows recorded before TDS have no gross and render nothing.
 */
export function IncomeSplit({
  gross,
  tds,
  bps,
  net,
  className = "",
}: {
  gross: number | null | undefined;
  tds: number | null | undefined;
  bps: number | null | undefined;
  net: number;
  className?: string;
}) {
  if (gross == null) return null;
  const rows: [string, string][] = [
    ["Gross Income", formatPaise(gross)],
    [`TDS (${formatRate(bps ?? 0)}%)`, formatPaise(tds ?? 0)],
    ["Net Income", formatPaise(net)],
  ];
  return (
    <dl className={"grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm " + className}>
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-text-secondary">{label}</dt>
          <dd className="text-right font-medium tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
