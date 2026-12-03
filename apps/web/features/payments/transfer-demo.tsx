"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { formatPaise } from "@/lib/format";

const example = [
  { role: "Demo Officer", method: "Bank account ending 0101", amount: 2450000 },
  { role: "Demo Telecaller", method: "UPI ending @demo", amount: 1825000 },
];
type Outcome = "Processing" | "Settled" | "Failed";
type Stage = "Prepare" | "Approve" | "Track transfers";

export function TransferDemo() {
  const [stage, setStage] = useState<Stage>("Prepare");
  const [included, setIncluded] = useState([true, true]);
  const [outcomes, setOutcomes] = useState<Outcome[]>(["Processing", "Processing"]);
  const count = included.filter(Boolean).length;
  const total = example.reduce((sum, row, index) => sum + (included[index] ? row.amount : 0), 0);
  function update(index: number, next: Outcome) {
    setOutcomes((previous) => previous.map((value, i) => (i === index ? next : value)));
  }
  function restart() {
    setIncluded([true, true]);
    setOutcomes(["Processing", "Processing"]);
    setStage("Prepare");
  }
  return (
    <DashboardPanel
      title="RazorpayX transfer demo"
      description="Practice a two-person payroll release with fictional recipients. Demo actions stay in this browser."
    >
      <ol aria-label="Demo progress" className="mb-5 flex flex-wrap gap-2">
        {(["Prepare", "Approve", "Track transfers"] as const).map((step, i) => (
          <li
            key={step}
            aria-current={stage === step ? "step" : undefined}
            className={
              stage === step
                ? "rounded-md bg-primary px-3 py-1 text-sm text-primary-foreground"
                : "rounded-md border px-3 py-1 text-sm"
            }
          >
            {i + 1}. {step}
          </li>
        ))}
      </ol>
      <dl className="mb-4 grid gap-3 rounded-lg border bg-muted/30 p-4 sm:grid-cols-3">
        <div>
          <dt className="text-sm text-muted-foreground">Selected amount</dt>
          <dd className="text-xl font-semibold">{formatPaise(total)}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted-foreground">Recipients</dt>
          <dd className="font-semibold">{count}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted-foreground">Current role</dt>
          <dd className="font-semibold">
            {stage === "Prepare"
              ? "Account Manager"
              : stage === "Approve"
                ? "Independent Admin"
                : "Finance"}
          </dd>
        </div>
      </dl>
      <p role="status" className="mb-3">
        {stage === "Prepare"
          ? "Choose the recipients to send for approval."
          : stage === "Approve"
            ? "Review the exact amounts and masked destinations before releasing the demo batch."
            : "Choose a bank outcome for each demo transfer. A settled transfer has a receipt."}
      </p>
      <ul className="divide-y rounded-lg border px-4">
        {example.map(
          (row, i) =>
            (stage === "Prepare" || included[i]) && (
              <li key={row.role} className="flex flex-wrap items-center justify-between gap-3 py-4">
                <div>
                  <label className="flex items-center gap-2 font-semibold">
                    {stage === "Prepare" && (
                      <input
                        type="checkbox"
                        checked={included[i]}
                        onChange={(e) =>
                          setIncluded(included.map((v, j) => (i === j ? e.target.checked : v)))
                        }
                      />
                    )}
                    {row.role}
                  </label>
                  <p className="text-sm text-muted-foreground">{row.method}</p>
                </div>
                <div className="text-end">
                  <strong>{formatPaise(row.amount)}</strong>
                  {stage === "Track transfers" && (
                    <p aria-live="polite">
                      {outcomes[i]}
                      {outcomes[i] === "Settled" && " · Demo receipt DEMO-0" + (i + 1)}
                    </p>
                  )}
                </div>
                {stage === "Track transfers" && (
                  <div className="flex flex-wrap gap-2">
                    {outcomes[i] === "Processing" && (
                      <>
                        <Button size="sm" variant="outline" onClick={() => update(i, "Settled")}>
                          Simulate settlement
                        </Button>
                        <Button size="sm" variant="outline" onClick={() => update(i, "Failed")}>
                          Simulate failure
                        </Button>
                      </>
                    )}
                    {outcomes[i] === "Failed" && (
                      <Button size="sm" variant="outline" onClick={() => update(i, "Processing")}>
                        Retry demo transfer
                      </Button>
                    )}
                  </div>
                )}
              </li>
            ),
        )}
      </ul>
      <div className="mt-4 flex flex-wrap gap-2">
        {stage === "Prepare" && (
          <Button disabled={!count} onClick={() => setStage("Approve")}>
            Submit demo batch
          </Button>
        )}
        {stage === "Approve" && (
          <>
            <Button onClick={() => setStage("Track transfers")}>Approve demo release</Button>
            <Button variant="outline" onClick={() => setStage("Prepare")}>
              Return to preparer
            </Button>
          </>
        )}
        {stage === "Track transfers" && (
          <Button variant="outline" onClick={restart}>
            Restart demo
          </Button>
        )}
      </div>
    </DashboardPanel>
  );
}
