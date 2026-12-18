// The Teams page's All staff view (round 6): filter state, the server query
// and row projections. Framework-free so the rules are unit-tested. Every
// filter runs in GET /api/v1/admin/users; the browser never narrows a page.

import type { components } from "@contracts/generated/schema";

import type { FilterOption } from "@/features/dashboard/filter-options";
import type { AdminUserQuery } from "@/lib/admin-users-api";
import { teamOptionLabel } from "@/lib/team-labels";

type Schemas = components["schemas"];
type AdminUser = Schemas["AdminUserRead"];
type RoleProfile = Schemas["RoleProfileRead"];
type StaffTeam = Schemas["StaffTeamRead"];

export const STAFF_ROLE_LABEL: Record<string, string> = {
  admin: "Admin",
  sub_admin: "Sub Admin",
  telecaller: "Telecaller",
  employee: "Officer",
};

export const STAFF_ROLE_OPTIONS: FilterOption[] = Object.entries(STAFF_ROLE_LABEL).map(
  ([value, label]) => ({ value, label }),
);

export const STAFF_STATUS_OPTIONS: FilterOption[] = [
  { value: "active", label: "Active" },
  { value: "suspended", label: "Suspended" },
  { value: "pending_password_reset", label: "Pending password reset" },
  { value: "soft_deleted", label: "Deleted" },
];

export type AllStaffFilters = {
  search: string;
  /** "all" or an account status; the view opens on active staff. */
  status: string;
  role: string;
  department: string;
  product: string;
  manager: string;
};

export const DEFAULT_ALL_STAFF_FILTERS: AllStaffFilters = {
  search: "",
  status: "active",
  role: "all",
  department: "all",
  product: "all",
  manager: "all",
};

export function allStaffFiltersActive(filters: AllStaffFilters): boolean {
  return (Object.keys(DEFAULT_ALL_STAFF_FILTERS) as (keyof AllStaffFilters)[]).some((key) =>
    key === "search"
      ? filters.search.trim() !== ""
      : filters[key] !== DEFAULT_ALL_STAFF_FILTERS[key],
  );
}

function chosen(value: string): string | undefined {
  return value && value !== "all" ? value : undefined;
}

/** The server query for one page of the All staff view. */
export function allStaffQuery(
  filters: AllStaffFilters,
  page: number,
  pageSize: number,
): AdminUserQuery {
  return {
    limit: pageSize,
    offset: page * pageSize,
    staffOnly: true,
    search: filters.search.trim() || undefined,
    status: chosen(filters.status) as AdminUserQuery["status"],
    role: chosen(filters.role) as AdminUserQuery["role"],
    department: chosen(filters.department) as AdminUserQuery["department"],
    productId: chosen(filters.product),
    teamManager: chosen(filters.manager),
  };
}

/** One option per Sub Admin who manages a live team, by name. */
export function teamManagerOptions(teams: readonly StaffTeam[]): FilterOption[] {
  const managers = new Map<string, string>();
  for (const team of teams) {
    if (team.archived_at) continue;
    const name = `${team.manager.first_name} ${team.manager.last_name}`.trim();
    managers.set(team.manager.staff_profile_uuid, name || team.manager.staff_code);
  }
  return [...managers]
    .map(([value, label]) => ({ value, label }))
    .sort((a, b) => a.label.localeCompare(b.label));
}

/** The account's staff profiles (an Agent profile is not staff). */
export function staffProfiles(user: Pick<AdminUser, "role_profiles">): RoleProfile[] {
  return (user.role_profiles ?? []).filter((profile) => profile.role in STAFF_ROLE_LABEL);
}

/**
 * Each team of a profile with its manager: "North callers · Meera Rao", or
 * "Manages North callers" for the Sub Admin who runs it.
 */
export function teamLines(profile: Pick<RoleProfile, "profile_uuid" | "teams">): string[] {
  return (profile.teams ?? []).map((team) =>
    team.manager_staff_profile_uuid && team.manager_staff_profile_uuid === profile.profile_uuid
      ? `Manages ${team.name}`
      : teamOptionLabel({
          name: team.name,
          manager: team.manager_name ? { first_name: team.manager_name, last_name: "" } : null,
        }),
  );
}
