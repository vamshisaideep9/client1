"use client";

import * as React from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ChevronRight } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { formatMetric } from "@/features/analytics/analytics-format";
import { AnalyticsLoading, AnalyticsReport } from "@/features/analytics/staff-analytics-view";
import { DashboardHeader, DashboardPage, DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { FetchError } from "@/features/dashboard/fetch-error";
import { ListEmptyState, ListLoadingState } from "@/features/dashboard/list-states";
import { DASHBOARD_ICONS } from "@/features/dashboard/dashboard-icons";
import { FilterSelect } from "@/features/dashboard/filter-select";
import { UUID_PATTERN, choiceCodec, detailHref, patternCodec, type UrlSchema } from "@/features/dashboard/url-filters";
import { useLinkedRecord } from "@/features/dashboard/linked-record";
import { useUrlFilters } from "@/features/dashboard/use-url-filters";
import { productDashboardHref } from "@/features/products/product-coverage";
import { formatRangeLabel, resolveRangePreset, type DateRangeValue } from "@/lib/analytics-range";
import {
  getMyTeams,
  getTeamOverview,
  personName,
  teamLabel,
  type StaffTeam,
  type TeamAnalyticsFilters,
  type TeamOverview,
} from "@/lib/staff-teams-api";

import { TeamContestsPanel } from "@/features/contests/team-contests-panel";
import { FieldWorkPanel } from "@/features/field-work/field-work-panel";

import {
  TeamAnalyticsFilterBar,
  useHiddenFilters,
  useTeamAnalyticsRequest,
} from "./team-analytics-filter-bar";
import { filterMembersBySpecialty, memberSpecialtyOptions } from "./member-specialty";
import { TeamPayrollPanel } from "./team-payroll";
import { DEFAULT_TEAM_WORK_URL_STATE, TEAM_WORK_URL_SCHEMA, type TeamWorkUrlState } from "./team-work-filters";
import { TeamWorkList } from "./team-work-list";
import { useLoad } from "./use-load";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

/** A member's product specialty; on a Loans team it opens that product's dashboard. */
function SpecialtyChip({ member }: { member: StaffTeam["members"][number] }) {
  if (!member.loan_specialty_id) return <span className="text-text-secondary">None</span>;
  return (
    <Link
      href={productDashboardHref(member.loan_specialty_id)}
      className="inline-flex min-h-8 max-w-full items-center rounded-full bg-brand-cta-tint px-2.5 text-xs font-medium text-brand-link outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
    >
      <span className="truncate">{member.loan_specialty_label ?? "Product"}</span>
      <span className="sr-only"> dashboard</span>
    </Link>
  );
}

function MembersTable({ team, overview }: { team: StaffTeam; overview: TeamOverview }) {
  const columns = overview.members[0]?.kpis ?? overview.totals;
  // The member page's "My team" link returns to this view (validated there).
  const searchParams = useSearchParams();
  const href = (memberId: string) =>
    detailHref(`/dashboard/team/${team.id}/members/${memberId}`, "/dashboard/team", searchParams.toString());
  const loans = team.business_line === "loans";
  const [specialty, setSpecialty] = React.useState("all");
  const specialtyOptions = React.useMemo(
    () => memberSpecialtyOptions(overview.members),
    [overview.members],
  );
  const members = loans ? filterMembersBySpecialty(overview.members, specialty) : overview.members;

  if (overview.members.length === 0) {
    return (
      <ListEmptyState
        icon={DASHBOARD_ICONS.team}
        title="No members yet"
        description="The Main Admin adds people to your team from the Teams page."
      />
    );
  }

  return (
    <>
      {loans && specialtyOptions.length > 0 ? (
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <FilterSelect
            label="Specialty"
            value={specialty}
            onValueChange={setSpecialty}
            options={specialtyOptions}
            className="w-full sm:w-64"
          />
          <p className="text-xs text-text-secondary" aria-live="polite">
            {members.length} of {overview.members.length} members
          </p>
        </div>
      ) : null}
      {members.length === 0 ? (
        <p className="py-6 text-center text-sm text-text-secondary">
          No members with this specialty.
        </p>
      ) : null}
      {/* Phones: one card per member. */}
      <ul className="space-y-3 md:hidden" aria-label="Team members">
        {members.map(({ member, kpis }) => (
          <li key={member.staff_profile_uuid}>
            <Link
              href={href(member.staff_profile_uuid)}
              className="block rounded-xl border border-border bg-card p-4 shadow-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span className="flex items-center justify-between gap-2">
                <span className="font-medium text-text-primary">{personName(member)}</span>
                <ChevronRight aria-hidden="true" className="size-4 text-text-secondary" />
              </span>
              {member.status !== "active" ? (
                <Badge variant="outline" className="mt-1">
                  Inactive
                </Badge>
              ) : null}
              {loans ? (
                <span className="mt-1 block text-xs text-text-secondary">
                  Specialty: {member.loan_specialty_label ?? "None"}
                </span>
              ) : null}
              <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                {kpis.map((kpi) => (
                  <div key={kpi.key} className="min-w-0">
                    <dt className="truncate text-xs text-text-secondary">{kpi.label}</dt>
                    <dd className="tabular-nums text-text-primary">
                      {formatMetric(kpi.value, kpi.unit)}
                    </dd>
                  </div>
                ))}
              </dl>
            </Link>
          </li>
        ))}
      </ul>

      {/* Tablet and up: a comparison table. */}
      <div className="hidden overflow-x-auto rounded-lg border border-border md:block">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">{team.name}: figures per member</caption>
          <thead className="bg-muted text-xs text-text-secondary">
            <tr>
              <th scope="col" className="px-3 py-2 font-medium">
                Member
              </th>
              {loans ? (
                <th scope="col" className="px-3 py-2 font-medium">
                  Specialty
                </th>
              ) : null}
              {columns.map((kpi) => (
                <th key={kpi.key} scope="col" className="px-3 py-2 text-right font-medium">
                  {kpi.label}
                </th>
              ))}
              <th scope="col" className="px-3 py-2">
                <span className="sr-only">Open</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {members.map(({ member, kpis }) => (
              <tr key={member.staff_profile_uuid} className="hover:bg-background">
                <th scope="row" className="px-3 py-2 font-medium text-text-primary">
                  {personName(member)}
                  {member.status !== "active" ? (
                    <Badge variant="outline" className="ml-2">
                      Inactive
                    </Badge>
                  ) : null}
                </th>
                {loans ? (
                  <td className="px-3 py-2">
                    <SpecialtyChip member={member} />
                  </td>
                ) : null}
                {kpis.map((kpi) => (
                  <td key={kpi.key} className="px-3 py-2 text-right tabular-nums">
                    {formatMetric(kpi.value, kpi.unit)}
                  </td>
                ))}
                <td className="px-3 py-2 text-right">
                  <Link
                    href={href(member.staff_profile_uuid)}
                    className="inline-flex min-h-11 items-center gap-1 text-brand-link outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    View<span className="sr-only"> {personName(member)}</span>
                    <ChevronRight aria-hidden="true" className="size-4" />
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function TeamOverviewPanel({ team }: { team: StaffTeam }) {
  const [range, setRange] = React.useState<DateRangeValue>(() =>
    resolveRangePreset("last_month", new Date()),
  );
  const [filters, setFilters] = React.useState<TeamAnalyticsFilters>({});
  const [hidden, reportHidden] = useHiddenFilters();
  const { context, sent } = useTeamAnalyticsRequest(team, filters, hidden);
  const { state, retry } = useWorkspaceRead(
    () => getTeamOverview(team.id, range, sent),
    [team.id, range, sent],
  );
  const data = state.status === "ready" ? state.data : null;
  React.useEffect(() => reportHidden(data?.hidden_filters), [data, reportHidden]);

  return (
    <div className="space-y-5">
      <TeamAnalyticsFilterBar
        team={team}
        range={range}
        onRangeChange={setRange}
        filters={filters}
        onFiltersChange={setFilters}
        withMembers
        context={context}
      />
      {state.status === "error" ? (
        <FetchError status={state.code} message={state.error} onRetry={retry} />
      ) : !data ? (
        <AnalyticsLoading />
      ) : (
        <>
          {data.report ? (
            <AnalyticsReport data={data.report} />
          ) : (
            <ListEmptyState icon={DASHBOARD_ICONS.team} title="No members to show" />
          )}
          <DashboardPanel
            title="Members"
            description={`Each member's figures for ${formatRangeLabel({ dateFrom: data.date_from, dateTo: data.date_to })}. Open a member to see their work.`}
          >
            <MembersTable team={team} overview={data} />
          </DashboardPanel>
        </>
      )}
    </div>
  );
}

// Round 6: "field-work" holds the field-work approval and assignment queues.
const TEAM_SECTIONS = ["overview", "work", "field-work", "payroll"] as const;
type TeamSection = (typeof TEAM_SECTIONS)[number];
type MyTeamUrlState = TeamWorkUrlState & { team: string; section: TeamSection };

const DEFAULT_MY_TEAM_URL_STATE: MyTeamUrlState = { ...DEFAULT_TEAM_WORK_URL_STATE, team: "", section: "overview" };

/** `/dashboard/team?team=<id>&section=work&…`, the work list's own filters included so a team switch clears them. */
const MY_TEAM_URL_SCHEMA: UrlSchema<MyTeamUrlState> = {
  ...TEAM_WORK_URL_SCHEMA,
  team: { key: "team", codec: patternCodec(UUID_PATTERN) },
  section: { key: "section", codec: choiceCodec(TEAM_SECTIONS) },
};

export function MyTeamView() {
  const { state, retry } = useLoad(getMyTeams, []);
  const teams = state.status === "ready" ? state.data.teams : null;
  // The chosen team and section live in the URL (round 4) with the work
  // list's filters; another team starts from its own unfiltered work.
  const [view, updateView] = useUrlFilters(MY_TEAM_URL_SCHEMA, DEFAULT_MY_TEAM_URL_STATE);
  const section = view.section;
  const setSelected = (id: string) => updateView({ ...DEFAULT_TEAM_WORK_URL_STATE, team: id, section });
  const [linkedTaskId, clearLinkedTask] = useLinkedRecord("task");
  const setSection = (next: TeamSection) => {
    // A field-work link belongs to the Field tasks tab: leaving that tab forgets
    // it, so the Work tab does not try to open the request as team work.
    if (section === "field-work" && next !== "field-work" && linkedTaskId) clearLinkedTask();
    updateView({ section: next });
  };
  const team = teams?.find((candidate) => candidate.id === view.team) ?? teams?.[0] ?? null;
  // A notification link (`?lead=` / `?task=`, round 4) opens that work's
  // details, which live on the Work tab. A field-work notice (round 6)
  // names its own section and opens the request there.
  const [linkedLeadId] = useLinkedRecord("lead");
  const linked = linkedLeadId ?? linkedTaskId;
  React.useEffect(() => {
    if (linked && section !== "work" && section !== "field-work") updateView({ section: "work" });
  }, [linked, section, updateView]);

  return (
    <DashboardPage>
      <DashboardHeader
        title="My team"
        description="How your team is doing, and the work each member holds. New leads and tasks are still shared across the whole line."
      />
      {state.status === "error" ? (
        <FetchError status={state.code} message={state.error} onRetry={retry} />
      ) : teams === null ? (
        <ListLoadingState rows={4} />
      ) : !team ? (
        <ListEmptyState
          icon={DASHBOARD_ICONS.team}
          title="You don't manage a team yet"
          description="The Main Admin can make you the manager of a Telecaller or Officer team."
        />
      ) : (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            {teams.length > 1 ? (
              <Select value={team.id} onValueChange={setSelected}>
                <SelectTrigger className="w-full sm:w-72" aria-label="Team">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {teams.map((candidate) => (
                    <SelectItem key={candidate.id} value={candidate.id}>
                      {candidate.name} · {teamLabel(candidate)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <h2 className="font-heading text-lg font-semibold text-brand-heading">{team.name}</h2>
            )}
            <p className="text-sm text-text-secondary">
              {teamLabel(team)} · {team.members.length}{" "}
              {team.members.length === 1 ? "member" : "members"}
            </p>
          </div>
          <TeamContestsPanel teamName={team.name} />
          <Tabs
            value={section}
            onValueChange={(value) => setSection(value as TeamSection)}
          >
            <TabsList aria-label="Team sections">
              <TabsTrigger value="overview">Overview</TabsTrigger>
              <TabsTrigger value="work">Work</TabsTrigger>
              <TabsTrigger value="field-work">Field tasks</TabsTrigger>
              <TabsTrigger value="payroll">Payroll</TabsTrigger>
            </TabsList>
            <TabsContent value="overview" className="mt-5">
              <TeamOverviewPanel key={team.id} team={team} />
            </TabsContent>
            <TabsContent value="work" className="mt-5">
              <TeamWorkList key={team.id} team={team} />
            </TabsContent>
            <TabsContent value="field-work" className="mt-5">
              <FieldWorkPanel />
            </TabsContent>
            <TabsContent value="payroll" className="mt-5">
              <TeamPayrollPanel key={team.id} teamId={team.id} />
            </TabsContent>
          </Tabs>
        </div>
      )}
    </DashboardPage>
  );
}
