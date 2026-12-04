import type { AttendanceDay, AttendanceLeaveType } from "@/lib/attendance-api";
import { attendanceLegend } from "./attendance-display";

/**
 * What every code means: the fixed day codes (filled chips) and the leave
 * types (outlined chips), including other leave types in view.
 */
export function AttendanceLegend({ days, leaveTypes }: {
  days: readonly AttendanceDay[];
  leaveTypes?: readonly Pick<AttendanceLeaveType, "code" | "label">[];
}) {
  const legend = attendanceLegend(days, leaveTypes);
  return <section aria-labelledby="attendance-legend-title" className="mb-4">
    <h3 id="attendance-legend-title" className="mb-2 text-sm font-semibold text-text-primary">Legend</h3>
    <ul className="flex flex-wrap gap-x-4 gap-y-2 text-xs" aria-label="Attendance codes">
      {legend.map(({ code, label, tone }) => <li key={code} className="flex items-center gap-1.5">
        <span className={`rounded px-1 font-medium ${tone}`} aria-hidden="true">{code}</span><span>{label}</span>
        <span className="sr-only">({code})</span>
      </li>)}
    </ul>
  </section>;
}
