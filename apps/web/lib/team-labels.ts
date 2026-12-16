// Labels for teams and the staff in them (round 6). Framework-free so the
// wording is unit-tested; the Teams page, its dialogs and the attendance
// team-wise filter all read from here.

type Named = { first_name: string; last_name: string };

function fullName(person: Named): string {
  return `${person.first_name} ${person.last_name}`.trim();
}

/**
 * "North callers · Meera Rao": a team-wise filter option names the team's
 * manager, so two teams with similar names stay apart. A team without a
 * readable manager says so.
 */
export function teamOptionLabel(team: { name: string; manager?: Named | null }): string {
  const manager = team.manager ? fullName(team.manager) : "";
  return `${team.name} · ${manager || "No manager"}`;
}

const DEPARTMENT_LABEL: Record<string, string> = {
  loans: "Loans",
  real_estate: "Real Estate",
  both: "Loans and Real Estate",
};

/** A staff profile's department. Platform staff (Admins, Sub Admins) have none: they work across both. */
export function departmentLabel(line: string | null | undefined): string {
  return (line && DEPARTMENT_LABEL[line]) || "All departments";
}

/**
 * A staff profile's product specialty. Only Loans and dual-line Telecallers
 * and Officers can have one, so Real Estate-only and platform staff (no line)
 * get no product label at all; a Loans person without one reads "No product".
 */
export function productLabel(person: {
  business_line?: string | null;
  loan_specialty_id?: string | null;
  loan_specialty_label?: string | null;
}): string | null {
  if (person.loan_specialty_id) return person.loan_specialty_label || "Unnamed product";
  return person.business_line === "loans" || person.business_line === "both" ? "No product" : null;
}

type OpenWork = { open_leads?: number | null; open_tasks?: number | null };

function count(n: number, noun: string): string {
  return `${n} open ${noun}${n === 1 ? "" : "s"}`;
}

/** "3 open leads" / "1 open task" for a member row; null when the read has no count. */
export function openWorkCount(person: OpenWork): string | null {
  if (typeof person.open_leads === "number") return count(person.open_leads, "lead");
  if (typeof person.open_tasks === "number") return count(person.open_tasks, "task");
  return null;
}

/**
 * What happens to a person's work when they leave or join a team: it stays
 * with them (round 6 decision). "3 open leads stay with them." Null when the
 * read carries no count, so the caller keeps its general wording.
 */
export function openWorkSentence(person: OpenWork): string | null {
  const n = typeof person.open_leads === "number" ? person.open_leads : person.open_tasks;
  if (typeof n !== "number") return null;
  const noun = typeof person.open_leads === "number" ? "lead" : "task";
  if (n === 0) return `They have no open ${noun}s.`;
  return `${count(n, noun)} ${n === 1 ? "stays" : "stay"} with them.`;
}
