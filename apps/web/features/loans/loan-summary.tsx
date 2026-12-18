import { listAdminLoans, type AdminLoanApplication } from "@/lib/admin-api";
import { useWorkspaceRead } from "@/lib/use-workspace-read";
import { Button } from "@/components/ui/button";
import { LoanIntake } from "./loan-intake";
import type { Details } from "./loan-information";

export function AdminIntake({ application }: { application: AdminLoanApplication }) {
  const { data, status, retry } = useWorkspaceRead(
    () => listAdminLoans(undefined, application.application_ref),
    [application.id, application.application_ref],
    { enabled: Boolean(application.application_ref) },
  );
  if (!application.application_ref) return null;
  if (status === "loading") return <p role="status">Loading loan information…</p>;
  if (status === "error")
    return (
      <Button type="button" variant="outline" onClick={() => void retry()}>
        Retry loan information
      </Button>
    );
  const item = data?.find((row) => row.id === application.id);
  return <LoanIntake details={item?.details} />;
}

export function LoanSummary({ details }: { details?: Details | null }) {
  if (!details?.disbursements) return null;
  return (
    <details className="rounded-xl border border-border p-4 text-sm">
      <summary className="cursor-pointer font-semibold">
        {details.final_loan_amount
          ? "Final loan amount ₹" + details.final_loan_amount
          : "Disbursements · confirmation pending"}
      </summary>
      {details.disbursements.map((item, index) => (
        <div className="mt-3 space-y-1 border-t border-border pt-3" key={index}>
          <p className="break-words font-medium">
            {item.product} · {item.bank}
          </p>
          <p>
            {item.disbursed_on} · {item.rate}% · {item.tenure_months} months
          </p>
          {item.bt_cheque && (
            <p>
              Balance transfer ₹{item.bt_amount} · {item.bt_cheque}
            </p>
          )}
          {item.direct_cheque && (
            <p>
              Direct ₹{item.direct_amount} · {item.direct_cheque}
            </p>
          )}
        </div>
      ))}
    </details>
  );
}
