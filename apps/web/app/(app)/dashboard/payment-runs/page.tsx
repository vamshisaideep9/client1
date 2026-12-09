import { Suspense } from "react";
import { RunWorkspace } from "@/features/payments/run-workspace";
export default function PaymentsPage() {
  return (
    <Suspense fallback={<p role="status">Loading payments…</p>}>
      <RunWorkspace />
    </Suspense>
  );
}
