import { ChevronDown } from "lucide-react";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import type { AttendanceMine } from "@/lib/attendance-api";
import { attendanceDate } from "./attendance-display";
import { attendancePolicyRules } from "./attendance-policy-rules";

/** "Attendance policies & rules" on the staff Attendance page (client feedback round 6). */
export function AttendancePolicyRulesPanel({ policy }: { policy: AttendanceMine["policy"] }) {
  if (!policy) return null;
  const sections = attendancePolicyRules(policy);
  const late = sections.find((section) => section.title === "Late logins");
  return (
    <DashboardPanel id="attendance-rules" title="Attendance policies & rules"
      description={`The rules your attendance and pay follow, in force since ${attendanceDate(policy.effective_from)}.`}>
      {late ? <p className="text-sm"><span className="font-medium">Late logins: </span>{late.items[0]}</p> : null}
      <details className="group mt-3 border-t border-border">
        <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-2 rounded text-sm font-medium focus-visible:outline-2 focus-visible:outline-ring [&::-webkit-details-marker]:hidden">
          All policies and rules
          <ChevronDown aria-hidden="true" className="size-4 group-open:rotate-180 motion-safe:transition-transform" />
        </summary>
        <div className="grid gap-x-8 gap-y-5 pb-1 pt-2 md:grid-cols-2">
          {sections.map((section, index) => (
            <section key={section.title} aria-labelledby={`policy-rules-${index}`} className="min-w-0">
              <h3 id={`policy-rules-${index}`} className="text-sm font-semibold">{section.title}</h3>
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm text-text-secondary [overflow-wrap:anywhere]">
                {section.items.map((item) => <li key={item}>{item}</li>)}
              </ul>
            </section>
          ))}
        </div>
      </details>
    </DashboardPanel>
  );
}
