"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { finance, message, type FinanceSchema } from "@/features/payments/finance-client";
import { ACCESS_LINES, ASSIGNMENTS } from "@/lib/sub-admin-access";

export type MyHierarchy = FinanceSchema["MyHierarchy"];
type Person = FinanceSchema["HierarchyPerson"];
type Department = FinanceSchema["HierarchyDepartment"];
type Team = FinanceSchema["HierarchyTeam"];

const MEMBER_ROLES: Record<Team["member_role"], string> = {
  telecaller: "Telecallers",
  employee: "Officers",
};

export function loadMyHierarchy() {
  return finance<MyHierarchy>("/me/hierarchy");
}

/** A staff or Agent code, the visible ID for each person. */
export function IdChip({ code }: { code: string }) {
  return (
    <span className="inline-flex max-w-full items-center gap-1 rounded-md border border-border bg-card px-1.5 py-0.5 text-xs">
      <span className="text-text-secondary">ID</span>
      <span className="select-all break-all font-mono font-medium tabular-nums text-text-primary">{code}</span>
    </span>
  );
}

function roleLine(person: Person) {
  return [person.role_label, person.designation].filter(Boolean).join(" · ");
}

function ChainNode({ caption, person, current = false }: { caption: string; person: Person; current?: boolean }) {
  const role = roleLine(person);
  return (
    <li className="group relative pb-4 pl-7 last:pb-0" aria-current={current ? "true" : undefined}>
      <span aria-hidden="true" className="absolute bottom-0 left-[5px] top-4 w-px bg-border group-last:hidden" />
      <span
        aria-hidden="true"
        className={
          "absolute left-0 top-1 h-3 w-3 rounded-full border-2 border-brand-link " +
          (current ? "bg-brand-link" : "bg-card")
        }
      />
      <p className="text-xs font-medium uppercase tracking-wide text-text-secondary">{caption}</p>
      <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
        <span className="break-words font-medium text-text-primary">{person.name}</span>
        <IdChip code={person.code} />
      </div>
      {role && role !== caption ? <p className="break-words text-sm text-text-secondary">{role}</p> : null}
    </li>
  );
}

function PersonRow({ person, detail }: { person: { name: string; code: string }; detail?: string }) {
  return (
    <li className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 py-1.5">
      <span className="break-words font-medium text-text-primary">{person.name}</span>
      <IdChip code={person.code} />
      {detail ? <span className="break-words text-sm text-text-secondary">{detail}</span> : null}
    </li>
  );
}

function TeamReports({ team }: { team: Team }) {
  return (
    <div>
      <p className="font-medium text-text-primary">
        {team.name} <span className="font-normal text-text-secondary">· {MEMBER_ROLES[team.member_role]}</span>
      </p>
      {team.members.length ? (
        <ul aria-label={`${team.name} members`} className="divide-y divide-border">
          {team.members.map((member) => (
            <PersonRow key={member.code} person={member} detail={roleLine(member)} />
          ))}
        </ul>
      ) : (
        <p className="text-sm text-text-secondary">No active members.</p>
      )}
    </div>
  );
}

function DepartmentHierarchy({
  me,
  department,
  heading,
}: {
  me: Person;
  department: Department;
  heading: boolean;
}) {
  const name = department.department ? ACCESS_LINES[department.department] : null;
  const top = [...department.chain].reverse();
  const reports = department.teams.length > 0 || department.agents.length > 0;
  return (
    <div className="min-w-0 space-y-3">
      {heading && name ? <h3 className="font-heading text-base font-semibold text-brand-heading">{name}</h3> : null}
      {department.team ? (
        <p className="text-sm">
          <span className="text-text-secondary">Team: </span>
          <span className="font-medium text-text-primary">{department.team}</span>
        </p>
      ) : null}
      <div className="grid gap-6 lg:grid-cols-2">
        <ol aria-label={name ? `Reporting chain in ${name}, from the top` : "Reporting chain, from the top"}>
          {top.map((level) => (
            <ChainNode key={level.relation + level.code} caption={level.relation} person={level} />
          ))}
          <ChainNode caption="You" person={me} current />
        </ol>
        {reports ? (
          <div className="min-w-0 space-y-3">
            <h4 className="font-medium text-brand-heading">Reports to you</h4>
            {department.teams.map((team) => (
              <TeamReports key={team.member_role + ":" + team.name} team={team} />
            ))}
            {department.agents.length ? (
              <div>
                <p className="font-medium text-text-primary">Agents you manage</p>
                <ul aria-label={name ? `Agents you manage in ${name}` : "Agents you manage"} className="divide-y divide-border">
                  {department.agents.map((agent) => (
                    <PersonRow key={agent.code} person={agent} />
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}

/** The caller's reporting chain (top first, ending at "You") and their reports. */
export function HierarchyView({ data }: { data: MyHierarchy }) {
  const many = data.departments.length > 1;
  return (
    <div className="space-y-6">
      {data.departments.length ? (
        data.departments.map((department) => (
          <DepartmentHierarchy
            key={department.department ?? "platform"}
            me={data.me}
            department={department}
            heading={many}
          />
        ))
      ) : (
        <p>No reporting line is recorded.</p>
      )}
      {data.sub_admins.length ? (
        <div className="space-y-2 border-t border-border pt-4">
          <h3 className="font-heading text-base font-semibold text-brand-heading">Sub Admins reporting to you</h3>
          <ul aria-label="Sub Admins reporting to you" className="divide-y divide-border">
            {data.sub_admins.map((person) => (
              <PersonRow
                key={person.code}
                person={person}
                detail={
                  [person.designation, ...person.assignments.map((key) => ASSIGNMENTS[key].label)]
                    .filter(Boolean)
                    .join(" · ") || undefined
                }
              />
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

/** Loads and shows the signed-in staff member's own hierarchy. */
export function JobHierarchyPanel({ title, description }: { title: string; description?: string }) {
  const [data, setData] = React.useState<MyHierarchy>();
  const [error, setError] = React.useState("");
  const [attempt, setAttempt] = React.useState(0);
  React.useEffect(() => {
    let current = true;
    loadMyHierarchy()
      .then((result) => { if (current) setData(result); })
      .catch((err) => { if (current) setError(message(err)); });
    return () => { current = false; };
  }, [attempt]);
  return (
    <DashboardPanel title={title} description={description}>
      {error ? (
        <div role="alert" className="flex flex-wrap items-center gap-2">
          {error}
          <Button variant="outline" onClick={() => { setError(""); setAttempt(attempt + 1); }}>Retry</Button>
        </div>
      ) : data ? (
        <HierarchyView data={data} />
      ) : (
        <p role="status">Loading job hierarchy…</p>
      )}
    </DashboardPanel>
  );
}
