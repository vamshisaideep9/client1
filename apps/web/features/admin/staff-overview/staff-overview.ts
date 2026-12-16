// The Admin staff overview (round 6): links, section order and display text.
// Framework-free so the wording and masking rules are unit-tested. Values are
// shown exactly as the API masks them (PAN "ABCDE****F", Aadhaar last four,
// bank "HDFC ****6789"); nothing here can unmask or widen them.

import type { components } from "@contracts/generated/schema";

import { BACK_PARAM, safeBackHref } from "@/features/dashboard/url-filters";
import { formatDate, formatPaise } from "@/lib/format";
import { formatMobile } from "@/lib/phone";
import { departmentLabel } from "@/lib/team-labels";

type Schemas = components["schemas"];
export type StaffOverview = Schemas["StaffOverview"];
type Profile = Schemas["StaffOverviewProfile"];
type Statutory = Schemas["StatutoryProfileRead"];
type Salary = Schemas["StaffOverviewSalary"];
type Destination = Schemas["StaffOverviewDestination"];
type Attendance = Schemas["StaffOverviewAttendance"];
type Balance = Schemas["AttendanceBalance"];
type Advance = Schemas["SalaryAdvanceRead"];
type Payslip = Schemas["StaffOverviewPayslip"];
type Work = Schemas["StaffOverviewWork"];
type Hierarchy = Schemas["MyHierarchy"];
type Team = Schemas["ProfileTeamRead"];
type AttendanceCode = Schemas["AttendanceCodeSummary"];

export type Fact = { label: string; value: string };

export const STAFF_OVERVIEW_PATH = "/dashboard/staff";
/** The list pages that open an overview, and so the only "Back" targets. */
export const OVERVIEW_BACK_PATHS = ["/dashboard/users", "/dashboard/teams"] as const;

/** `/dashboard/staff/<id>`, with `?back=` to the list it was opened from. */
export function staffOverviewHref(staffId: string, back?: string): string {
  const path = `${STAFF_OVERVIEW_PATH}/${encodeURIComponent(staffId)}`;
  return back ? `${path}?${BACK_PARAM}=${encodeURIComponent(back)}` : path;
}

/** Where "Back" goes: the opening list (path and filters) or Users & staff. */
export function overviewBack(raw: string | null | undefined): { href: string; label: string } {
  const href = safeBackHref(raw, OVERVIEW_BACK_PATHS, "/dashboard/users");
  return { href, label: href.startsWith("/dashboard/teams") ? "Teams" : "Users & staff" };
}

export const OVERVIEW_SECTIONS = [
  { id: "profile", title: "Profile" },
  { id: "team", title: "Team & hierarchy" },
  { id: "statutory", title: "Statutory" },
  { id: "salary", title: "Salary & bank" },
  { id: "attendance", title: "Attendance this month" },
  { id: "leave", title: "Leave" },
  { id: "advances", title: "Advances" },
  { id: "payslips", title: "Payslips" },
  { id: "work", title: "Work" },
] as const;

/** The page-level message for a refused or unknown overview, else null. */
export function overviewErrorCopy(status: number | null): { title: string; description: string } | null {
  if (status === 403) {
    return {
      title: "Staff details are not part of your access",
      description: "Only Admins can open a staff overview. Ask the Main Admin if you need it.",
    };
  }
  if (status === 404) {
    return {
      title: "Staff member not found",
      description: "This person doesn't exist or is outside the departments you can see.",
    };
  }
  return null;
}

export function fullName(person: { first_name: string; last_name: string }): string {
  return `${person.first_name} ${person.last_name}`.trim() || "Unnamed staff member";
}

const STATUS_LABEL: Record<string, string> = {
  active: "Active",
  inactive: "Inactive",
  pending: "Pending",
  suspended: "Suspended",
  pending_password_reset: "Awaiting password setup",
  soft_deleted: "Deleted",
};

export function statusLabel(status: string): string {
  return STATUS_LABEL[status] ?? status.replaceAll("_", " ");
}

/** "Telecaller · TC-1042 · Loans · Home Loan" under the page title. */
export function overviewSubtitle(profile: Profile): string {
  const parts = [profile.role_label, profile.staff_code, departmentLabel(profile.business_line)];
  if (profile.product_label) parts.push(profile.product_label);
  return parts.join(" · ");
}

function orDash(value: string | null | undefined): string {
  return value && value.trim() ? value : "-";
}

/**
 * Why the payroll sections are empty for this person, or null when they are
 * on payroll (each section then explains its own gap). Admins are not paid
 * through staff payroll; other staff appear once enrolled in attendance.
 */
export function payrollGap(profile: Profile): string | null {
  if (profile.role === "admin") return "Admins are not paid through staff payroll.";
  if (!profile.payroll_department) return "Not enrolled in attendance and payroll yet.";
  return null;
}

export type PayrollSection = NonNullable<StaffOverview["payroll_hidden_sections"]>[number];

export const PAYROLL_ACCESS_COPY = "You don't have payroll access.";
export const PAYROLL_PARTIAL_COPY =
  "You don't have payroll access for every department, so some entries are hidden.";

/**
 * Why a payroll section is withheld from a delegated Admin (round 6 S6), or
 * null when it is not. `shown` says whether the section still has entries
 * from the departments the Admin may read (a dual-line person).
 */
export function payrollAccessNote(data: StaffOverview, section: PayrollSection, shown = false): string | null {
  if (!data.payroll_hidden_sections?.includes(section)) return null;
  return shown ? PAYROLL_PARTIAL_COPY : PAYROLL_ACCESS_COPY;
}

export function profileFacts(profile: Profile): Fact[] {
  const hidden = "Not shown for your access";
  return [
    { label: "Staff code", value: profile.staff_code },
    { label: "Role", value: profile.role_label },
    { label: "Designation", value: orDash(profile.designation) },
    { label: "Department", value: departmentLabel(profile.business_line) },
    {
      label: "Payroll department",
      value: profile.payroll_department ? departmentLabel(profile.payroll_department) : "Not on payroll",
    },
    { label: "Product", value: profile.product_label ?? "-" },
    { label: "Profile status", value: statusLabel(profile.profile_status) },
    { label: "Account status", value: statusLabel(profile.account_status) },
    {
      label: "Mobile",
      value: profile.contact_hidden ? hidden : profile.mobile ? formatMobile(profile.mobile) : "Removed",
    },
    { label: "Email", value: profile.contact_hidden ? hidden : (profile.email ?? "Not set") },
    { label: "Date of joining", value: formatDate(profile.date_of_joining) },
    { label: "Employment ends", value: profile.employment_end ? formatDate(profile.employment_end) : "-" },
    { label: "Account created", value: formatDate(profile.account_created_at) },
    { label: "Last signed in", value: profile.last_login_at ? formatDate(profile.last_login_at) : "Never" },
  ];
}

/** "North callers · Meera Rao", or "Manages North callers" for its manager. */
export function teamLine(team: Team, staffId: string): string {
  if (team.manager_staff_profile_uuid && team.manager_staff_profile_uuid === staffId) {
    return `Manages ${team.name} (${departmentLabel(team.business_line)})`;
  }
  return `${team.name} (${departmentLabel(team.business_line)}) · ${team.manager_name || "No manager"}`;
}

export type HierarchyLine = {
  department: string;
  /** Nearest first: "Team Manager: Meera Rao (SA-1)". */
  chain: string[];
  /** Teams a Sub Admin manages here: "North callers · 4 members". */
  managed: string[];
  /** Agents on their Relationship Manager grant here: "Ravi Kumar (AG-1)". */
  agents: string[];
};

/** Each department's reporting chain, managed teams and Agents. */
export function hierarchyLines(hierarchy: Hierarchy | null | undefined): HierarchyLine[] {
  if (!hierarchy) return [];
  return hierarchy.departments.map((department) => ({
    department: department.department ? departmentLabel(department.department) : "All departments",
    chain: department.chain.map((level) => `${level.relation}: ${level.name} (${level.code})`),
    managed: department.teams.map(
      (team) => `${team.name} · ${team.members.length} ${team.members.length === 1 ? "member" : "members"}`,
    ),
    agents: department.agents.map((agent) => `${agent.name} (${agent.code})`),
  }));
}

export function statutoryFacts(statutory: Statutory): Fact[] {
  return [
    { label: "PAN", value: statutory.pan_masked ?? "Not set" },
    {
      label: "Aadhaar",
      value: statutory.aadhaar_last_four ? `XXXX XXXX ${statutory.aadhaar_last_four}` : "Not set",
    },
    { label: "UAN", value: orDash(statutory.uan) },
    { label: "PF number", value: orDash(statutory.pf_number) },
    { label: "Date of birth", value: formatDate(statutory.date_of_birth) },
    { label: "Gender", value: orDash(statutory.gender_label) },
    { label: "Work location", value: orDash(statutory.work_location) },
  ];
}

function rate(bps: number): string {
  return `${(bps / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}%`;
}

/** The salary structure's monthly components, then the gross. */
export function salaryRows(salary: Salary): Fact[] {
  return [
    ...salary.components.map((component) => ({ label: component.label, value: formatPaise(component.monthly_paise) })),
    { label: "Monthly gross", value: formatPaise(salary.monthly_gross_paise) },
  ];
}

/** Standing monthly deductions that are set (zero ones are left out). */
export function standingDeductions(salary: Salary): Fact[] {
  const rows: Fact[] = [];
  const amount = (label: string, paise: number | undefined) => {
    if (paise) rows.push({ label, value: formatPaise(paise) });
  };
  amount("Provident Fund", salary.provident_fund_paise);
  amount("Gratuity", salary.gratuity_paise);
  amount("Professional Tax", salary.professional_tax_paise);
  amount("ESI", salary.esi_paise);
  if (salary.esi_bps) rows.push({ label: "ESI", value: rate(salary.esi_bps) });
  if (salary.tds_bps) rows.push({ label: "TDS", value: rate(salary.tds_bps) });
  if (salary.gst_bps) rows.push({ label: "GST", value: rate(salary.gst_bps) });
  return rows;
}

const METHOD_LABEL: Record<string, string> = {
  bank_account: "Bank account",
  vpa: "UPI",
  cheque: "Cheque",
};

/** "Bank account · HDFC ****6789" (already masked by the API). */
export function destinationText(destination: Destination): string {
  return `${METHOD_LABEL[destination.method] ?? destination.method} · ${destination.hint}`;
}

const monthFormat = new Intl.DateTimeFormat("en-IN", { month: "long", year: "numeric", timeZone: "UTC" });

/** "December 2026" from an ISO date (the first of the month). */
export function monthLabel(iso: string): string {
  const date = new Date(`${iso.slice(0, 10)}T00:00:00Z`);
  return Number.isNaN(date.getTime()) ? iso : monthFormat.format(date);
}

function days(value: number): string {
  const text = value.toLocaleString("en-IN", { maximumFractionDigits: 2 });
  return `${text} ${value === 1 ? "day" : "days"}`;
}

export function attendanceFacts(attendance: Attendance): Fact[] {
  return [
    { label: "Working days", value: days(attendance.working_days) },
    { label: "Payable days", value: days(attendance.payable_days) },
    { label: "Loss of pay", value: days(attendance.lop_days) },
    { label: "Month status", value: attendance.closed ? "Closed" : "Open" },
  ];
}

/** "P · Present · 12 times" or "CL · Casual leave · 1.5 days · ¼ day LOP". */
export function attendanceCodeLine(code: AttendanceCode): string {
  const used = code.unit === "days" ? days(code.used) : `${code.used} ${code.used === 1 ? "time" : "times"}`;
  const parts = [code.code, code.label, used];
  if (code.lop_units) parts.push(`${days(code.lop_units / 4)} loss of pay`);
  return parts.join(" · ");
}

function leaveName(type: string): string {
  return type === "lop" ? "Loss-of-pay leave" : `${type.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase())} leave`;
}

/** "Casual leave · 10 of 12 days left" (units are half days). */
export function leaveLine(balance: Balance): string {
  if (balance.paid === false) return `${leaveName(balance.leave_type)} · ${days(balance.used_units / 2)} taken`;
  const left = Math.max(0, balance.allocated_units - balance.used_units) / 2;
  const period = balance.month ? ` (${monthLabel(balance.month)})` : "";
  return `${leaveName(balance.leave_type)} · ${left} of ${days(balance.allocated_units / 2)} left${period}`;
}

const ADVANCE_STATUS: Record<string, string> = {
  scheduled: "Scheduled",
  recovering: "Recovering",
  recovered: "Recovered",
  cancelled: "Cancelled",
};

export function advanceLine(advance: Advance): { title: string; detail: string; status: string; open: boolean } {
  return {
    title: `${formatPaise(advance.amount_paise)} paid in ${monthLabel(advance.paid_month)}`,
    detail: `${formatPaise(advance.outstanding_paise)} outstanding · ${advance.installments} × ${formatPaise(advance.installment_paise)} from ${monthLabel(advance.recovery_start_month)}`,
    status: ADVANCE_STATUS[advance.status] ?? advance.status,
    open: advance.status === "scheduled" || advance.status === "recovering",
  };
}

// The payslip's transfer (payout) status, or zero_net when nothing was paid.
const PAYSLIP_STATUS: Record<string, string> = {
  zero_net: "No transfer (zero net)",
  pending_approval: "Transfer awaiting approval",
  approved: "Transfer approved",
  initiated: "Transfer sent",
  processing: "Transfer processing",
  paid: "Paid",
  rejected: "Transfer rejected",
  failed: "Transfer failed",
  reversed: "Reversed",
};

export function payslipStatus(status: string): string {
  return PAYSLIP_STATUS[status] ?? status.replaceAll("_", " ");
}

/** The payment run that holds the payslip, as Finance opens it. */
export function payslipRunHref(payslip: Payslip): string {
  const params = new URLSearchParams({ line: payslip.business_line, run: payslip.run_id });
  return `/dashboard/payment-runs?${params}`;
}

/** "2 open leads" / "1 open task", with each department when there are two. */
export function workText(work: Work): string {
  const noun = work.kind === "leads" ? "lead" : "task";
  const total = `${work.total} open ${noun}${work.total === 1 ? "" : "s"}`;
  const lines = work.by_department ?? [];
  if (lines.length < 2) return total;
  const split = lines.map((line) => `${departmentLabel(line.business_line)} ${line.count}`).join(", ");
  return `${total} (${split})`;
}
