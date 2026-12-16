"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ShieldAlert, UserRoundSearch } from "lucide-react";

import {
  DashboardBackLink,
  DashboardHeader,
  DashboardPage,
  DashboardPanel,
} from "@/features/dashboard/dashboard-ui";
import { FetchError } from "@/features/dashboard/fetch-error";
import { InPageAnchor } from "@/features/dashboard/in-page-anchor";
import { ListEmptyState, ListLoadingState } from "@/features/dashboard/list-states";
import { StatusBadge, type StatusTone } from "@/features/dashboard/status-badge";
import { BACK_PARAM } from "@/features/dashboard/url-filters";
import { getStaffOverview } from "@/lib/admin-users-api";
import { formatDate, formatPaise } from "@/lib/format";
import { departmentLabel } from "@/lib/team-labels";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

import {
  OVERVIEW_SECTIONS,
  advanceLine,
  attendanceCodeLine,
  attendanceFacts,
  destinationText,
  fullName,
  hierarchyLines,
  leaveLine,
  monthLabel,
  overviewBack,
  overviewErrorCopy,
  overviewSubtitle,
  payrollAccessNote,
  payrollGap,
  payslipRunHref,
  payslipStatus,
  profileFacts,
  salaryRows,
  standingDeductions,
  statusLabel,
  statutoryFacts,
  teamLine,
  workText,
  type Fact,
  type StaffOverview,
} from "./staff-overview";

type SectionId = (typeof OVERVIEW_SECTIONS)[number]["id"];

const STATUS_TONE: Record<string, StatusTone> = {
  active: "success",
  inactive: "neutral",
  pending: "warning",
  suspended: "danger",
  pending_password_reset: "warning",
  soft_deleted: "neutral",
};

function sectionTitle(id: SectionId): string {
  return OVERVIEW_SECTIONS.find((section) => section.id === id)?.title ?? id;
}

/** One headed, focusable section the "On this page" links move to. */
function Section({ id, description, children }: { id: SectionId; description?: string; children: React.ReactNode }) {
  return (
    <DashboardPanel id={`staff-${id}`} tabIndex={-1} title={sectionTitle(id)} description={description}>
      {children}
    </DashboardPanel>
  );
}

function Facts({ facts }: { facts: Fact[] }) {
  return (
    <dl className="grid gap-x-6 gap-y-4 sm:grid-cols-2 xl:grid-cols-3">
      {facts.map((fact) => (
        <div key={fact.label} className="min-w-0">
          <dt className="text-xs font-medium uppercase tracking-wide text-text-secondary">{fact.label}</dt>
          <dd className="mt-1 break-words text-sm leading-6 text-text-primary">{fact.value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="text-sm leading-6 text-text-secondary">{children}</p>;
}

/** A payroll section partly withheld from a delegated Admin (round 6 S6). */
function PayrollNote({ children }: { children: React.ReactNode }) {
  return (
    <p role="note" className="rounded-md border border-border bg-muted/40 px-3 py-2 text-sm text-text-secondary">
      {children}
    </p>
  );
}

function Subheading({ children }: { children: React.ReactNode }) {
  return <h3 className="text-sm font-semibold text-text-primary">{children}</h3>;
}

function SectionNav() {
  return (
    <nav aria-label="On this page" className="rounded-xl border border-border bg-card p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-text-secondary">On this page</p>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-2">
        {OVERVIEW_SECTIONS.map((section) => (
          <li key={section.id}>
            <InPageAnchor
              href={`#staff-${section.id}`}
              className="text-sm font-medium text-brand-link hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              {section.title}
            </InPageAnchor>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function TeamSection({ data }: { data: StaffOverview }) {
  const teams = data.teams ?? [];
  const chains = hierarchyLines(data.hierarchy);
  const supervised = data.hierarchy?.sub_admins ?? [];
  return (
    <Section id="team">
      <div className="space-y-5">
        <div className="space-y-2">
          <Subheading>Teams</Subheading>
          {teams.length === 0 ? (
            <Empty>Not in a team.</Empty>
          ) : (
            <ul className="space-y-1 text-sm text-text-primary">
              {teams.map((team) => (
                <li key={`${team.business_line}-${team.name}`}>{teamLine(team, data.profile.staff_id)}</li>
              ))}
            </ul>
          )}
        </div>
        <div className="space-y-2">
          <Subheading>Reports to</Subheading>
          {chains.length === 0 || chains.every((line) => line.chain.length === 0) ? (
            <Empty>No reporting line recorded.</Empty>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {chains.map((line) => (
                <div key={line.department} className="rounded-lg border border-border p-3">
                  <p className="text-xs font-medium uppercase tracking-wide text-text-secondary">{line.department}</p>
                  {line.chain.length === 0 ? (
                    <Empty>No reporting line recorded.</Empty>
                  ) : (
                    <ol className="mt-2 space-y-1 text-sm text-text-primary">
                      {line.chain.map((level) => (
                        <li key={level}>{level}</li>
                      ))}
                    </ol>
                  )}
                  {line.managed.length > 0 ? (
                    <p className="mt-2 text-sm text-text-secondary">Manages {line.managed.join(", ")}</p>
                  ) : null}
                  {line.agents.length > 0 ? (
                    <p className="mt-2 text-sm text-text-secondary">Relationship Manager for {line.agents.join(", ")}</p>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </div>
        {supervised.length > 0 ? (
          <div className="space-y-2">
            <Subheading>Supervises</Subheading>
            <ul className="space-y-1 text-sm text-text-primary">
              {supervised.map((person) => (
                <li key={person.code}>
                  {person.name} ({person.code})
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>
    </Section>
  );
}

function SalarySection({ data, gap }: { data: StaffOverview; gap: string | null }) {
  const { salary, destination } = data;
  const deductions = salary ? standingDeductions(salary) : [];
  return (
    <Section id="salary" description="Current structure and the saved payment destination, masked.">
      <div className="space-y-5">
        <div className="space-y-2">
          <Subheading>Salary structure</Subheading>
          {salary ? (
            <>
              <p className="text-xs text-text-secondary">
                Effective from {formatDate(salary.effective_from)} · {departmentLabel(salary.business_line)}
              </p>
              <table className="w-full max-w-xl text-sm">
                <caption className="sr-only">Monthly salary components</caption>
                <thead>
                  <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-text-secondary">
                    <th scope="col" className="py-2 font-medium">Component</th>
                    <th scope="col" className="py-2 text-right font-medium">Monthly</th>
                  </tr>
                </thead>
                <tbody>
                  {salaryRows(salary).map((row, index, rows) => (
                    <tr key={row.label} className={index === rows.length - 1 ? "font-semibold" : "border-b border-border/60"}>
                      <th scope="row" className="py-2 text-left font-normal">{row.label}</th>
                      <td className="py-2 text-right tabular-nums">{row.value}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {deductions.length > 0 ? (
                <p className="text-sm text-text-secondary">
                  Standing deductions: {deductions.map((row) => `${row.label} ${row.value}`).join(" · ")}
                </p>
              ) : null}
            </>
          ) : (
            <Empty>{payrollAccessNote(data, "salary") ?? gap ?? "No salary structure in effect."}</Empty>
          )}
        </div>
        <div className="space-y-2">
          <Subheading>Payment destination</Subheading>
          {destination ? (
            <div className="flex flex-wrap items-center gap-2 text-sm text-text-primary">
              <span>{destinationText(destination)}</span>
              <StatusBadge tone={destination.verified ? "success" : "warning"}>
                {destination.verified ? "Verified" : "Not verified"}
              </StatusBadge>
            </div>
          ) : (
            <Empty>{payrollAccessNote(data, "destination") ?? gap ?? "No payment destination saved."}</Empty>
          )}
        </div>
      </div>
    </Section>
  );
}

function AttendanceSection({ data, gap }: { data: StaffOverview; gap: string | null }) {
  const month = data.attendance;
  const codes = month?.codes ?? [];
  return (
    <Section id="attendance" description={month ? monthLabel(month.month) : undefined}>
      {month ? (
        <div className="space-y-4">
          <Facts facts={attendanceFacts(month)} />
          {month.issue ? <p className="text-sm text-warning">{month.issue}</p> : null}
          {codes.length > 0 ? (
            <ul className="space-y-1 text-sm text-text-primary" aria-label="Attendance codes this month">
              {codes.map((code) => (
                <li key={code.code}>{attendanceCodeLine(code)}</li>
              ))}
            </ul>
          ) : (
            <Empty>No attendance recorded this month yet.</Empty>
          )}
        </div>
      ) : (
        <Empty>{gap ?? "This month's attendance can't be calculated yet."}</Empty>
      )}
    </Section>
  );
}

function AdvancesSection({ data, gap }: { data: StaffOverview; gap: string | null }) {
  const advances = data.advances ?? [];
  const note = payrollAccessNote(data, "advances", advances.length > 0);
  return (
    <Section id="advances" description="Open advances first, then the most recent.">
      {advances.length === 0 ? (
        <Empty>{note ?? (data.profile.role === "admin" ? gap : "No salary advances.")}</Empty>
      ) : (
        <div className="space-y-3">
          {note ? <PayrollNote>{note}</PayrollNote> : null}
          <ul className="divide-y divide-border">
            {advances.map((advance) => {
              const line = advanceLine(advance);
              return (
                <li key={advance.id} className="flex flex-wrap items-start justify-between gap-2 py-3 first:pt-0 last:pb-0">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-text-primary">{line.title}</p>
                    <p className="text-sm text-text-secondary">{line.detail}</p>
                  </div>
                  <StatusBadge tone={line.open ? "warning" : advance.status === "cancelled" ? "neutral" : "success"}>
                    {line.status}
                  </StatusBadge>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </Section>
  );
}

function PayslipsSection({ data, gap }: { data: StaffOverview; gap: string | null }) {
  const payslips = data.payslips ?? [];
  const note = payrollAccessNote(data, "payslips", payslips.length > 0);
  return (
    <Section id="payslips" description="The latest issued payslips. Open a run to see the full payslip.">
      {note && payslips.length > 0 ? (
        <div className="mb-3">
          <PayrollNote>{note}</PayrollNote>
        </div>
      ) : null}
      {payslips.length === 0 ? (
        <Empty>{note ?? (data.profile.role === "admin" ? gap : "No payslips issued yet.")}</Empty>
      ) : (
        // `relative` keeps the table's sr-only labels (absolutely positioned)
        // inside this scroller, so they cannot widen the page on phones.
        <div className="relative overflow-x-auto">
          <table className="w-full min-w-[40rem] text-sm">
            <caption className="sr-only">Recent payslips</caption>
            <thead>
              <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-text-secondary">
                <th scope="col" className="py-2 font-medium">Month</th>
                <th scope="col" className="py-2 text-right font-medium">Gross</th>
                <th scope="col" className="py-2 text-right font-medium">Deductions</th>
                <th scope="col" className="py-2 text-right font-medium">Net</th>
                <th scope="col" className="py-2 pl-4 font-medium">Transfer</th>
                <th scope="col" className="py-2 text-right font-medium"><span className="sr-only">Payment run</span></th>
              </tr>
            </thead>
            <tbody>
              {payslips.map((payslip) => (
                <tr key={payslip.id} className="border-b border-border/60 last:border-0">
                  <th scope="row" className="py-2 text-left font-normal">
                    {monthLabel(payslip.month)}
                    <span className="block text-xs text-text-secondary">
                      {departmentLabel(payslip.business_line)} · issued {formatDate(payslip.issued_at)}
                    </span>
                  </th>
                  <td className="py-2 text-right tabular-nums">{formatPaise(payslip.gross_paise)}</td>
                  <td className="py-2 text-right tabular-nums">{formatPaise(payslip.deductions_paise)}</td>
                  <td className="py-2 text-right font-medium tabular-nums">{formatPaise(payslip.net_paise)}</td>
                  <td className="py-2 pl-4">{payslipStatus(payslip.status)}</td>
                  <td className="py-2 text-right">
                    <Link
                      href={payslipRunHref(payslip)}
                      className="text-sm font-medium text-brand-link hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      Open run<span className="sr-only"> for {monthLabel(payslip.month)}</span>
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

function OverviewBody({ data }: { data: StaffOverview }) {
  const { profile } = data;
  const gap = payrollGap(profile);
  const leave = data.leave ?? [];
  return (
    <div className="space-y-6">
      <SectionNav />
      <Section id="profile">
        <Facts facts={profileFacts(profile)} />
      </Section>
      <TeamSection data={data} />
      <Section id="statutory" description="PAN and Aadhaar are masked. Documents are not shown here.">
        {data.statutory ? (
          <Facts facts={statutoryFacts(data.statutory)} />
        ) : (
          <Empty>{payrollAccessNote(data, "statutory") ?? gap ?? "No statutory details recorded."}</Empty>
        )}
      </Section>
      <SalarySection data={data} gap={gap} />
      <AttendanceSection data={data} gap={gap} />
      <Section id="leave">
        {leave.length === 0 ? (
          <Empty>{gap ?? "No leave policy applies this month."}</Empty>
        ) : (
          <ul className="space-y-1 text-sm text-text-primary">
            {leave.map((balance) => (
              <li key={`${balance.leave_type}-${balance.month ?? ""}`}>{leaveLine(balance)}</li>
            ))}
          </ul>
        )}
      </Section>
      <AdvancesSection data={data} gap={gap} />
      <PayslipsSection data={data} gap={gap} />
      <Section id="work">
        {data.work ? (
          <p className="text-sm text-text-primary">{workText(data.work)}</p>
        ) : (
          <Empty>Only Telecallers and Officers carry leads or field tasks.</Empty>
        )}
      </Section>
    </div>
  );
}

/**
 * One staff member, read-only (round 6). The API decides who may read whom:
 * a refused or out-of-scope id comes back as 403 or 404 and is explained here.
 */
export function StaffOverviewView({ staffId }: { staffId: string }) {
  const searchParams = useSearchParams();
  const back = overviewBack(searchParams.get(BACK_PARAM));
  // Every read is audited, so no live re-reads.
  const { state, retry } = useWorkspaceRead(() => getStaffOverview(staffId), [staffId], { live: false });
  const errorCopy = state.status === "error" ? overviewErrorCopy(state.code) : null;

  return (
    <DashboardPage>
      <DashboardBackLink href={back.href}>{back.label}</DashboardBackLink>
      {state.status === "loading" ? (
        <ListLoadingState rows={6} />
      ) : state.status === "error" ? (
        errorCopy ? (
          <ListEmptyState
            icon={state.code === 403 ? ShieldAlert : UserRoundSearch}
            title={errorCopy.title}
            description={errorCopy.description}
            titleAs="h1"
          />
        ) : (
          <FetchError status={state.code} message={state.error} onRetry={retry} />
        )
      ) : (
        <>
          <DashboardHeader
            title={fullName(state.data.profile)}
            description={overviewSubtitle(state.data.profile)}
            actions={
              <StatusBadge tone={STATUS_TONE[state.data.profile.profile_status] ?? "neutral"}>
                {statusLabel(state.data.profile.profile_status)}
              </StatusBadge>
            }
          />
          <OverviewBody data={state.data} />
        </>
      )}
    </DashboardPage>
  );
}
