import * as React from "react";
import { Button } from "@/components/ui/button";
import { LoanField } from "./loan-field";
import { disbursedTotal, hasReturn, type Disbursement } from "./loan-information";

export function freshDisbursement(product: string, bank: string): Disbursement {
  return {
    product,
    bank,
    kind: "fresh",
    disbursed_on: "",
    rate: "",
    tenure_months: 0,
    bt_amount: "0",
    direct_amount: "",
    direct_cheque: null,
  };
}

const types = {
  fresh: "New loan",
  bt: "Balance transfer",
  bt_fresh: "Balance transfer and fresh funds",
};
const cheque = { deposited: "Deposited", returned: "Returned" };

export function DisbursementFields({
  rows,
  saved,
  onChange,
  errors,
  blank,
  closing,
}: {
  rows: Disbursement[];
  saved?: Disbursement[] | null;
  onChange: (rows: Disbursement[]) => void;
  errors: Record<string, string>;
  blank: Disbursement;
  closing: boolean;
}) {
  return (
    <div className="space-y-4">
      {rows.map((row, index) => {
        const fixed = saved?.[index];
        const prefix = "disbursements." + index;
        function patch(changes: Partial<Disbursement>) {
          onChange(rows.map((item, i) => (i === index ? { ...item, ...changes } : item)));
        }
        const field = (
          key: keyof Disbursement,
          label: string,
          type: "text" | "date" | "number" = "text",
        ) => (
          <LoanField
            name={prefix + "." + key}
            label={label}
            type={type}
            disabled={!!fixed}
            step={key === "tenure_months" ? "1" : key === "rate" ? "0.001" : undefined}
            min={key === "tenure_months" ? 1 : undefined}
            value={key === "tenure_months" && !row[key] ? "" : row[key]}
            onChange={(v) => patch({ [key]: key === "tenure_months" ? Number(v) : v })}
            error={errors[prefix + "." + key]}
          />
        );
        return (
          <fieldset key={index} className="min-w-0 space-y-3 border-t border-border pt-3">
            <legend className="text-sm font-semibold">Disbursed loan {index + 1}</legend>
            <div className="grid gap-3 sm:grid-cols-2">
              {field("product", "Product")}
              {field("bank", "Lending bank")}
              {field("disbursed_on", "Disbursement date", "date")}
              {field("rate", "Annual interest (%)", "number")}
              {field("tenure_months", "Tenure in months", "number")}
              <LoanField
                name={prefix + ".kind"}
                label="Disbursement type"
                disabled={!!fixed}
                value={row.kind}
                options={types}
                onChange={(kind) => {
                  if (kind === "bt" || kind === "fresh" || kind === "bt_fresh") {
                    patch({
                      kind,
                      bt_amount: kind === "fresh" ? "0" : row.bt_amount,
                      direct_amount: kind === "bt" ? "0" : row.direct_amount,
                      bt_cheque: kind === "fresh" ? null : row.bt_cheque,
                      direct_cheque: kind === "bt" ? null : row.direct_cheque,
                    });
                  }
                }}
              />
              {(["bt", "direct"] as const).map((part) => {
                if (row.kind === (part === "bt" ? "fresh" : "bt")) return null;
                const key = part === "bt" ? "bt_cheque" : "direct_cheque";
                const word = part === "bt" ? "Balance transfer" : "Direct";
                return (
                  <React.Fragment key={part}>
                    {field(
                      part === "bt" ? "bt_amount" : "direct_amount",
                      word + " amount (₹)",
                      "number",
                    )}
                    <LoanField
                      name={prefix + "." + key}
                      label={word + " cheque"}
                      value={row[key]}
                      disabled={!!fixed && fixed[key] !== "returned"}
                      options={
                        fixed?.[key] === "returned"
                          ? { returned: "Returned", deposited: "Replacement deposited" }
                          : cheque
                      }
                      onChange={(value) => patch({ [key]: value || null })}
                      error={errors[prefix + "." + key]}
                    />
                  </React.Fragment>
                );
              })}
            </div>
            {errors[prefix] && (
              <p
                role="alert"
                tabIndex={-1}
                aria-invalid="true"
                className="text-sm text-destructive"
              >
                {errors[prefix]}
              </p>
            )}
            {!fixed && rows.length > 1 && (
              <Button
                type="button"
                variant="outline"
                onClick={() => onChange(rows.filter((_, i) => index !== i))}
              >
                Remove loan {index + 1}
              </Button>
            )}
          </fieldset>
        );
      })}
      {!saved && rows.length < 20 && (
        <Button type="button" variant="outline" onClick={() => onChange([...rows, blank])}>
          Add disbursed loan
        </Button>
      )}
      <p className="text-sm font-semibold" aria-live="polite">
        Total disbursed ₹{disbursedTotal(rows)}
      </p>
      {hasReturn(rows) && (
        <p className="text-sm text-warning">
          Record a deposited replacement for each returned cheque before closing.
        </p>
      )}
      {closing && (
        <label className="flex min-h-11 items-center gap-2 text-sm font-medium">
          <input
            type="checkbox"
            name="confirmAmount"
            key={disbursedTotal(rows) + String(hasReturn(rows))}
            disabled={hasReturn(rows)}
          />
          Confirm final loan amount of ₹{disbursedTotal(rows)}
        </label>
      )}
    </div>
  );
}
