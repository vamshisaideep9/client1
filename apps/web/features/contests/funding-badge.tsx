import { StatusBadge } from "@/features/dashboard/status-badge";
import { fundingBadgeLabel } from "@/lib/contest-funding";

/**
 * Round 6: "Self-funded by <Team Manager>" on a self-funded contest, wherever
 * contests are listed or opened. Company contests show nothing extra. The
 * pill wraps on narrow screens so a long name never overflows its row.
 */
export function FundingBadge({
  contest,
}: {
  contest: Parameters<typeof fundingBadgeLabel>[0];
}) {
  const label = fundingBadgeLabel(contest);
  if (!label) return null;
  return (
    <StatusBadge tone="neutral" className="whitespace-normal">
      {label}
    </StatusBadge>
  );
}
