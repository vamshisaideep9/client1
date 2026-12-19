"use client";

import * as React from "react";
import { flushSync } from "react-dom";
import { Archive, Pencil, Plus, UserPlus, X } from "lucide-react";
import { parseAsStringLiteral, useQueryState } from "nuqs";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useConfirm } from "@/components/ui/confirm-dialog";
import { FieldError } from "@/components/ui/field-error";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  DashboardHeader,
  DashboardPage,
  DashboardPanel,
} from "@/features/dashboard/dashboard-ui";
import { FetchError } from "@/features/dashboard/fetch-error";
import { ListLoadingState } from "@/features/dashboard/list-states";
import {
  TEAM_LINE_LABEL,
  TEAM_ROLE_LABEL,
  addTeamMember,
  createTeam,
  getTeamEligible,
  listTeams,
  personName,
  removeTeamMember,
  updateTeam,
  type StaffTeam,
  type StaffTeamList,
  type TeamLine,
  type TeamMemberRole,
  type TeamPerson,
} from "@/lib/staff-teams-api";
import { fieldErrorProps, focusFirstInvalidField, placeApiErrors, type FieldErrors } from "@/lib/form-validation";
import { departmentLabel, openWorkCount, openWorkSentence, productLabel } from "@/lib/team-labels";
import { cn } from "@/lib/utils";

import { AllStaffPanel } from "./all-staff-panel";

const LINES: TeamLine[] = ["loans", "real_estate"];
const ROLES: TeamMemberRole[] = ["telecaller", "employee"];
const VIEWS = ["teams", "staff"] as const;
/** `?view=staff` keeps the All staff view on reload and in a shared link. */
const VIEW_QUERY = parseAsStringLiteral(VIEWS)
  .withDefault("teams")
  .withOptions({ history: "replace", scroll: false });

type State =
  | { status: "loading" }
  | { status: "ready"; data: StaffTeamList }
  | { status: "error"; error: string; code: number | null };

function personOption(person: TeamPerson): string {
  return `${personName(person)} · ${person.staff_code}`;
}

/** Department, then product when the person can have one: "Loans · Home Loan". */
function placementText(person: TeamPerson): string {
  const product = productLabel(person);
  return product ? `${departmentLabel(person.business_line)} · ${product}` : departmentLabel(person.business_line);
}

function PersonPlacement({ person, className }: { person: TeamPerson; className?: string }) {
  return (
    <span className={cn("block text-xs text-text-secondary", className)}>{placementText(person)}</span>
  );
}

type FormMode = { kind: "create" } | { kind: "edit"; team: StaffTeam };

type TeamField = "name" | "line" | "role" | "manager";
const TEAM_FIELDS: Record<string, TeamField> = { name: "name", manager_staff_profile_uuid: "manager" };
// A team's department and members can be chosen only when it is created.
const NEW_TEAM_FIELDS: Record<string, TeamField> = { ...TEAM_FIELDS, business_line: "line", member_role: "role" };

function TeamFormDialog({
  mode,
  onClose,
  onSaved,
}: {
  mode: FormMode | null;
  onClose: () => void;
  onSaved: (team: StaffTeam) => void;
}) {
  const editing = mode?.kind === "edit" ? mode.team : null;
  const [name, setName] = React.useState("");
  const [line, setLine] = React.useState<TeamLine>("loans");
  const [role, setRole] = React.useState<TeamMemberRole>("telecaller");
  const [manager, setManager] = React.useState<string | undefined>();
  const [managers, setManagers] = React.useState<TeamPerson[] | null>(null);
  const [errors, setErrors] = React.useState<FieldErrors<TeamField>>({});
  // What has no field of its own: the picker, a connection, an archived team.
  const [error, setError] = React.useState("");
  const [saving, setSaving] = React.useState(false);
  const formRef = React.useRef<HTMLFormElement>(null);

  React.useEffect(() => {
    if (!mode) return;
    setErrors({});
    setError("");
    setName(editing?.name ?? "");
    setLine(editing?.business_line ?? "loans");
    setRole(editing?.member_role ?? "telecaller");
    setManager(editing?.manager.staff_profile_uuid);
  }, [mode, editing]);

  React.useEffect(() => {
    if (!mode) return;
    let active = true;
    setManagers(null);
    void getTeamEligible(line, role).then((res) => {
      if (!active) return;
      const free = res.ok ? res.data.managers : [];
      // The current manager is "busy" with this very team; keep them choosable.
      setManagers(editing ? [editing.manager, ...free] : free);
      if (!res.ok) setError(res.error);
    });
    return () => {
      active = false;
    };
  }, [mode, line, role, editing]);

  const clear = (...fields: TeamField[]) =>
    setErrors((current) => ({ ...current, ...Object.fromEntries(fields.map((field) => [field, undefined])) }));

  // Render the messages first, then move to the first input that has one.
  function showErrors(next: FieldErrors<TeamField>, message: string) {
    flushSync(() => {
      setErrors(next);
      setError(message);
      setSaving(false);
    });
    if (formRef.current) focusFirstInvalidField(formRef.current);
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim() || !manager) {
      showErrors(
        {
          ...(name.trim() ? {} : { name: "Give the team a name." }),
          ...(manager ? {} : { manager: "Choose the Sub Admin who manages this team." }),
        },
        error,
      );
      return;
    }
    setSaving(true);
    setErrors({});
    setError("");
    const res = editing
      ? await updateTeam(editing.id, {
          name: name.trim(),
          manager_staff_profile_uuid: manager,
          archive: false,
        })
      : await createTeam({
          name: name.trim(),
          business_line: line,
          member_role: role,
          manager_staff_profile_uuid: manager,
        });
    if (!res.ok) {
      const { fieldErrors, formError } = placeApiErrors(res, editing ? TEAM_FIELDS : NEW_TEAM_FIELDS);
      showErrors(fieldErrors, formError);
      return;
    }
    setSaving(false);
    toast.success(editing ? "Team updated" : "Team created");
    onSaved(res.data);
  }

  return (
    <Dialog open={mode !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent preventOutsideClose className="max-w-lg">
        <form ref={formRef} onSubmit={submit} noValidate>
          <DialogHeader>
            <DialogTitle>{editing ? "Edit team" : "New team"}</DialogTitle>
            <DialogDescription>
              {editing
                ? `${TEAM_LINE_LABEL[editing.business_line]} · ${TEAM_ROLE_LABEL[editing.member_role]}. The line and role of a team cannot change.`
                : "A manager can supervise one Telecaller team and one Officer team in each department."}
            </DialogDescription>
          </DialogHeader>

          <div className="mt-4 space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="team-name">Team name</Label>
              <Input
                id="team-name"
                value={name}
                maxLength={80}
                onChange={(event) => {
                  setName(event.target.value);
                  clear("name");
                }}
                autoComplete="off"
                {...fieldErrorProps("team-name-error", errors.name)}
              />
              <FieldError id="team-name-error">{errors.name}</FieldError>
            </div>
            {editing ? null : (
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="team-line">Department</Label>
                  <Select
                    value={line}
                    onValueChange={(value) => {
                      setLine(value as TeamLine);
                      setManager(undefined);
                      clear("line", "manager");
                    }}
                  >
                    <SelectTrigger id="team-line" {...fieldErrorProps("team-line-error", errors.line)}>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {LINES.map((value) => (
                        <SelectItem key={value} value={value}>
                          {TEAM_LINE_LABEL[value]}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <FieldError id="team-line-error">{errors.line}</FieldError>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="team-role">Members</Label>
                  <Select
                    value={role}
                    onValueChange={(value) => {
                      setRole(value as TeamMemberRole);
                      setManager(undefined);
                      clear("role", "manager");
                    }}
                  >
                    <SelectTrigger id="team-role" {...fieldErrorProps("team-role-error", errors.role)}>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {ROLES.map((value) => (
                        <SelectItem key={value} value={value}>
                          {TEAM_ROLE_LABEL[value]}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <FieldError id="team-role-error">{errors.role}</FieldError>
                </div>
              </div>
            )}
            <div className="space-y-1.5">
              <Label htmlFor="team-manager">Manager (Sub Admin)</Label>
              <Select
                value={manager}
                onValueChange={(value) => {
                  setManager(value);
                  clear("manager");
                }}
                disabled={managers === null}
              >
                <SelectTrigger id="team-manager" {...fieldErrorProps("team-manager-error", errors.manager)}>
                  <SelectValue
                    placeholder={managers === null ? "Loading Sub Admins…" : "Choose a Sub Admin"}
                  />
                </SelectTrigger>
                <SelectContent>
                  {(managers ?? []).map((person) => (
                    <SelectItem key={person.staff_profile_uuid} value={person.staff_profile_uuid}>
                      {personOption(person)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {managers !== null && managers.length === 0 ? (
                <p className="text-xs text-text-secondary">
                  Every active Sub Admin already manages a {TEAM_LINE_LABEL[line]} team.
                </p>
              ) : null}
              <FieldError id="team-manager-error">{errors.manager}</FieldError>
            </div>
            {error ? (
              <p role="alert" className="text-sm text-error">
                {error}
              </p>
            ) : null}
          </div>

          <DialogFooter className="mt-6">
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "Saving…" : editing ? "Save changes" : "Create team"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function AddMemberDialog({
  team,
  onClose,
  onSaved,
}: {
  team: StaffTeam | null;
  onClose: () => void;
  onSaved: (team: StaffTeam) => void;
}) {
  const [people, setPeople] = React.useState<TeamPerson[] | null>(null);
  const [chosen, setChosen] = React.useState<string | undefined>();
  // The picker failing to load, a connection or an archived team is about the
  // dialog; a refused person shows under the field.
  const [dialogError, setDialogError] = React.useState("");
  const [memberError, setMemberError] = React.useState<string | undefined>();
  const [saving, setSaving] = React.useState(false);
  const triggerRef = React.useRef<HTMLButtonElement>(null);

  React.useEffect(() => {
    if (!team) return;
    let active = true;
    setPeople(null);
    setChosen(undefined);
    setDialogError("");
    setMemberError(undefined);
    void getTeamEligible(team.business_line, team.member_role).then((res) => {
      if (!active) return;
      setPeople(res.ok ? res.data.members : []);
      if (!res.ok) setDialogError(res.error);
    });
    return () => {
      active = false;
    };
  }, [team]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!team || !chosen) {
      setMemberError("Choose someone to add.");
      triggerRef.current?.focus();
      return;
    }
    setSaving(true);
    setMemberError(undefined);
    setDialogError("");
    const res = await addTeamMember(team.id, chosen);
    setSaving(false);
    if (!res.ok) {
      const { fieldErrors, formError } = placeApiErrors(res, { staff_profile_uuid: "member" });
      setMemberError(fieldErrors.member);
      setDialogError(formError);
      if (fieldErrors.member) triggerRef.current?.focus();
      return;
    }
    toast.success("Member added");
    onSaved(res.data);
  }

  const roleWord = team?.member_role === "employee" ? "Officer" : "Telecaller";
  const person = people?.find((candidate) => candidate.staff_profile_uuid === chosen);
  const carried = person ? openWorkSentence(person) : null;
  const describedBy = [carried ? "team-member-open-work" : null, memberError ? "team-member-error" : null]
    .filter(Boolean)
    .join(" ");
  return (
    <Dialog open={team !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent preventOutsideClose className="max-w-md">
        <form onSubmit={submit} noValidate>
          <DialogHeader>
            <DialogTitle>Add to {team?.name}</DialogTitle>
            <DialogDescription>
              Active {team ? TEAM_LINE_LABEL[team.business_line] : ""} {roleWord}s who are not
              in another {team ? TEAM_LINE_LABEL[team.business_line] : ""} team.
            </DialogDescription>
          </DialogHeader>
          <div className="mt-4 space-y-1.5">
            <Label htmlFor="team-member">{roleWord}</Label>
            <Select
              value={chosen}
              onValueChange={(value) => {
                setChosen(value);
                setMemberError(undefined);
              }}
              disabled={!people?.length}
            >
              <SelectTrigger
                id="team-member"
                ref={triggerRef}
                aria-invalid={Boolean(memberError)}
                aria-describedby={describedBy || undefined}
              >
                <SelectValue
                  placeholder={
                    people === null
                      ? "Loading…"
                      : people.length === 0
                        ? `No ${roleWord.toLowerCase()}s available`
                        : `Choose ${roleWord === "Officer" ? "an" : "a"} ${roleWord.toLowerCase()}`
                  }
                />
              </SelectTrigger>
              <SelectContent>
                {(people ?? []).map((candidate) => (
                  <SelectItem key={candidate.staff_profile_uuid} value={candidate.staff_profile_uuid}>
                    {personOption(candidate)} · {placementText(candidate)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {carried && team ? (
              <p id="team-member-open-work" role="status" className="text-sm text-text-secondary">
                {carried} {team.manager.first_name} will see their work once they join.
              </p>
            ) : null}
            <FieldError id="team-member-error">{memberError}</FieldError>
            {dialogError ? (
              <p role="alert" className="text-sm text-error">
                {dialogError}
              </p>
            ) : null}
          </div>
          <DialogFooter className="mt-6">
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving || !people?.length}>
              {saving ? "Adding…" : "Add member"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function TeamCard({
  team,
  canEdit,
  onEdit,
  onAdd,
  onRemove,
  onArchive,
}: {
  team: StaffTeam;
  canEdit: boolean;
  onEdit: () => void;
  onAdd: () => void;
  onRemove: (person: TeamPerson) => void;
  onArchive: () => void;
}) {
  const managerInactive = team.manager.status !== "active";
  return (
    <article className="rounded-xl border border-border bg-card p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-heading text-base font-semibold text-brand-heading">{team.name}</h3>
          <p className="mt-0.5 text-sm text-text-secondary">
            Managed by <span className="text-text-primary">{personName(team.manager)}</span>
            {managerInactive ? (
              <Badge variant="outline" className="ml-2">
                Manager inactive
              </Badge>
            ) : null}
          </p>
          <PersonPlacement person={team.manager} />
        </div>
        <Badge variant="secondary">{TEAM_ROLE_LABEL[team.member_role]}</Badge>
      </div>

      {team.members.length === 0 ? (
        <p className="mt-4 text-sm text-text-secondary">No members yet.</p>
      ) : (
        <ul className="mt-4 divide-y divide-border rounded-lg border border-border" aria-label={`${team.name} members`}>
          {team.members.map((member) => {
            const work = openWorkCount(member);
            return (
              <li key={member.staff_profile_uuid} className="flex min-h-11 items-center gap-3 px-3 py-2">
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm text-text-primary">
                    {personName(member)}
                    <span className="ml-2 text-xs text-text-secondary">{member.staff_code}</span>
                  </span>
                  <PersonPlacement person={member} />
                </span>
                {work ? (
                  <span className="shrink-0 text-xs tabular-nums text-text-secondary">{work}</span>
                ) : null}
                {member.status !== "active" ? <Badge variant="outline">Inactive</Badge> : null}
                {canEdit ? (
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove ${personName(member)} from ${team.name}`}
                    onClick={() => onRemove(member)}
                  >
                    <X />
                  </Button>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}

      {canEdit ? (
        <div className="mt-4 flex flex-wrap gap-2">
          <Button type="button" variant="outline" size="sm" onClick={onAdd}>
            <UserPlus /> Add member
          </Button>
          <Button type="button" variant="outline" size="sm" onClick={onEdit}>
            <Pencil /> Edit
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={onArchive}>
            <Archive /> Archive
          </Button>
        </div>
      ) : null}
    </article>
  );
}

export function TeamsView() {
  const [state, setState] = React.useState<State>({ status: "loading" });
  const [reloadKey, setReloadKey] = React.useState(0);
  const [formMode, setFormMode] = React.useState<FormMode | null>(null);
  const [addingTo, setAddingTo] = React.useState<StaffTeam | null>(null);
  const [view, setView] = useQueryState("view", VIEW_QUERY);
  const { confirm, confirmDialog } = useConfirm();

  React.useEffect(() => {
    let active = true;
    void listTeams().then((res) => {
      if (!active) return;
      setState(
        res.ok
          ? { status: "ready", data: res.data }
          : { status: "error", error: res.error, code: res.status },
      );
    });
    return () => {
      active = false;
    };
  }, [reloadKey]);

  const data = state.status === "ready" ? state.data : null;
  const canEdit = data?.can_edit ?? false;

  function upsert(team: StaffTeam) {
    setState((current) => {
      if (current.status !== "ready") return current;
      const others = current.data.teams.filter((existing) => existing.id !== team.id);
      const teams = team.archived_at ? others : [...others, team];
      teams.sort((a, b) => a.name.localeCompare(b.name));
      return { status: "ready", data: { ...current.data, teams } };
    });
  }

  async function remove(team: StaffTeam, person: TeamPerson) {
    // Work stays with the person (round 6 decision): say how much goes with them.
    const carried = openWorkSentence(person) ?? "Their leads and tasks stay with them.";
    const ok = await confirm({
      title: `Remove ${personName(person)}?`,
      description: `${carried} ${team.manager.first_name} will no longer see their work. If they join another team, its manager will.`,
      confirmLabel: "Remove",
      destructive: true,
    });
    if (!ok) return;
    const res = await removeTeamMember(team.id, person.staff_profile_uuid);
    if (!res.ok) return void toast.error("Could not remove member", { description: res.error });
    toast.success("Member removed");
    upsert(res.data);
  }

  async function archive(team: StaffTeam) {
    const ok = await confirm({
      title: `Archive ${team.name}?`,
      description: `${personName(team.manager)} loses access to this team's work at once, and its members become free to join another team. This cannot be undone.`,
      confirmLabel: "Archive team",
      destructive: true,
    });
    if (!ok) return;
    const res = await updateTeam(team.id, { archive: true });
    if (!res.ok) return void toast.error("Could not archive team", { description: res.error });
    toast.success("Team archived");
    upsert(res.data);
  }

  return (
    <DashboardPage>
      <DashboardHeader
        title="Teams"
        description="Assign Sub Admins to Telecaller and Officer teams. Managers can move open work between members of the assigned team."
        actions={
          canEdit ? (
            <Button type="button" onClick={() => setFormMode({ kind: "create" })}>
              <Plus /> New team
            </Button>
          ) : null
        }
      />

      {state.status === "error" ? (
        <FetchError
          status={state.code}
          message={state.error}
          onRetry={() => setReloadKey((key) => key + 1)}
        />
      ) : !data ? (
        <ListLoadingState rows={4} />
      ) : (
        <Tabs value={view} onValueChange={(value) => void setView(value as (typeof VIEWS)[number])}>
          <TabsList aria-label="Teams page views">
            <TabsTrigger value="teams">Teams</TabsTrigger>
            <TabsTrigger value="staff">All staff</TabsTrigger>
          </TabsList>
          <TabsContent value="staff" className="mt-3">
            <AllStaffPanel teams={data.teams} />
          </TabsContent>
          <TabsContent value="teams" className="mt-3">
            <div className="space-y-5">
              {canEdit ? null : (
                <p className="rounded-lg border border-border bg-muted px-4 py-3 text-sm text-text-secondary">
                  Only the Main Admin can create or change teams.
                </p>
              )}
              {LINES.map((line) => {
                const teams = data.teams.filter((team) => team.business_line === line);
                return (
                  <DashboardPanel
                    key={line}
                    title={TEAM_LINE_LABEL[line]}
                    description={
                      teams.length === 1 ? "1 team" : `${teams.length} teams`
                    }
                  >
                    {teams.length === 0 ? (
                      <p className="py-4 text-sm text-text-secondary">
                        No {TEAM_LINE_LABEL[line]} teams yet.
                      </p>
                    ) : (
                      <div className="grid gap-4 lg:grid-cols-2">
                        {teams.map((team) => (
                          <TeamCard
                            key={team.id}
                            team={team}
                            canEdit={canEdit}
                            onEdit={() => setFormMode({ kind: "edit", team })}
                            onAdd={() => setAddingTo(team)}
                            onRemove={(person) => void remove(team, person)}
                            onArchive={() => void archive(team)}
                          />
                        ))}
                      </div>
                    )}
                  </DashboardPanel>
                );
              })}
            </div>
          </TabsContent>
        </Tabs>
      )}

      <TeamFormDialog
        mode={formMode}
        onClose={() => setFormMode(null)}
        onSaved={(team) => {
          setFormMode(null);
          upsert(team);
        }}
      />
      <AddMemberDialog
        team={addingTo}
        onClose={() => setAddingTo(null)}
        onSaved={(team) => {
          setAddingTo(null);
          upsert(team);
        }}
      />
      {confirmDialog}
    </DashboardPage>
  );
}
