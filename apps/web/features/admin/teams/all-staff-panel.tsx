"use client";

import * as React from "react";
import Link from "next/link";
import { Users } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { DataTable, DataTablePrimaryCell, type DataColumn } from "@/features/dashboard/data-table";
import { FetchError } from "@/features/dashboard/fetch-error";
import { EMPTY_FILTERS, FilterBar, type FilterBarValue } from "@/features/dashboard/filter-bar";
import { FilterSelect } from "@/features/dashboard/filter-select";
import { ListEmptyState, ListLoadingState, ListPagination } from "@/features/dashboard/list-states";
import { StatusBadge, type StatusTone } from "@/features/dashboard/status-badge";
import { LIST_PAGE_SIZE } from "@/features/dashboard/use-filtered-page";
import { useProductCatalogue } from "@/features/dashboard/use-product-catalogue";
import { getOperationalUsers, type AdminUser } from "@/lib/admin-users-api";
import type { StaffTeam } from "@/lib/staff-teams-api";
import { departmentLabel, productLabel } from "@/lib/team-labels";
import { staffOverviewHref } from "@/features/admin/staff-overview/staff-overview";

import {
  DEFAULT_ALL_STAFF_FILTERS,
  STAFF_ROLE_LABEL,
  STAFF_ROLE_OPTIONS,
  STAFF_STATUS_OPTIONS,
  allStaffFiltersActive,
  allStaffQuery,
  staffProfiles,
  teamLines,
  teamManagerOptions,
  type AllStaffFilters,
} from "./all-staff";

const STATUS_TONE: Record<string, StatusTone> = {
  active: "success",
  suspended: "danger",
  pending_password_reset: "warning",
  soft_deleted: "neutral",
};

type State =
  | { status: "loading" }
  | { status: "ready"; users: AdminUser[]; total: number; staffExcluded: boolean }
  | { status: "error"; error: string; code: number | null };

/** One line per staff profile; most people have exactly one. */
function PerProfile({ user, render }: { user: AdminUser; render: (index: number) => React.ReactNode }) {
  const profiles = staffProfiles(user);
  if (profiles.length === 0) return <span className="text-xs text-text-secondary">No active staff profile</span>;
  return (
    <ul className="space-y-1">
      {profiles.map((profile, index) => (
        <li key={profile.profile_uuid} className="break-words">
          {render(index)}
        </li>
      ))}
    </ul>
  );
}

/** "Back" from a staff overview returns to this tab. */
const ALL_STAFF_BACK = "/dashboard/teams?view=staff";

/**
 * Opens one staff profile's read-only overview. The API decides whether this
 * Admin may read it (a delegated Admin needs the overview grant).
 */
export function ViewDetailsLink({ user, index, back }: { user: AdminUser; index: number; back: string }) {
  const profiles = staffProfiles(user);
  const profile = profiles[index];
  if (!profile) return null;
  const name = `${user.first_name} ${user.last_name}`.trim() || "this staff member";
  return (
    <Link
      href={staffOverviewHref(profile.profile_uuid, back)}
      className="text-sm font-medium text-brand-link hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      View details
      <span className="sr-only">
        {" "}for {name}
        {profiles.length > 1 ? ` (${profile.code})` : ""}
      </span>
    </Link>
  );
}

/**
 * Every staff member, filtered by product, department, role and team manager
 * in the API (GET /api/v1/admin/users with `staff_only`). A table on wide
 * screens, cards on phones (DataTable).
 */
export function AllStaffPanel({ teams }: { teams: readonly StaffTeam[] }) {
  const [filters, setFilters] = React.useState<AllStaffFilters>(DEFAULT_ALL_STAFF_FILTERS);
  const [search, setSearch] = React.useState("");
  const [page, setPage] = React.useState(0);
  const [state, setState] = React.useState<State>({ status: "loading" });
  const [reloadKey, setReloadKey] = React.useState(0);
  const { products } = useProductCatalogue();
  const managers = React.useMemo(() => teamManagerOptions(teams), [teams]);

  // Debounced, as in the Users & staff directory: search reaches the server.
  React.useEffect(() => {
    const timer = setTimeout(() => setSearch(filters.search), 300);
    return () => clearTimeout(timer);
  }, [filters.search]);

  const update = (patch: Partial<AllStaffFilters>) => {
    setFilters((current) => ({ ...current, ...patch }));
    setPage(0);
  };

  // The typed search reaches the query only through the debounced `search`.
  const { status, role, department, product, manager } = filters;
  const query = React.useMemo(
    () => allStaffQuery({ search, status, role, department, product, manager }, page, LIST_PAGE_SIZE),
    [search, status, role, department, product, manager, page],
  );

  React.useEffect(() => {
    let active = true;
    setState({ status: "loading" });
    void getOperationalUsers(query).then((res) => {
      if (!active) return;
      // A delegated Admin can hold the Teams grant without the directory one:
      // the 403 means "not in your access", not an inactive account.
      setState(
        res.ok
          ? { status: "ready", users: res.data.users, total: res.data.total, staffExcluded: res.data.staff_excluded }
          : res.status === 403
            ? { status: "ready", users: [], total: 0, staffExcluded: true }
            : { status: "error", error: res.error, code: res.status },
      );
    });
    return () => {
      active = false;
    };
  }, [query, reloadKey]);

  const barValue: FilterBarValue = {
    ...EMPTY_FILTERS,
    search: filters.search,
    line: filters.department,
    kind: filters.role,
  };
  const filtered = allStaffFiltersActive(filters);

  const columns: DataColumn<AdminUser>[] = [
    {
      key: "name",
      header: "Staff member",
      cellClassName: "max-w-[16rem]",
      render: (user) => (
        <DataTablePrimaryCell
          title={`${user.first_name} ${user.last_name}`.trim() || "Unnamed account"}
          subtitle={staffProfiles(user).map((profile) => profile.code).join(", ") || undefined}
        />
      ),
    },
    {
      key: "role",
      header: "Role",
      render: (user) => (
        <div className="flex flex-wrap gap-1.5">
          {staffProfiles(user).map((profile) => (
            <Badge key={profile.profile_uuid} variant="secondary">
              {STAFF_ROLE_LABEL[profile.role] ?? profile.role}
            </Badge>
          ))}
        </div>
      ),
    },
    {
      key: "department",
      header: "Department",
      render: (user) => (
        <PerProfile user={user} render={(index) => departmentLabel(staffProfiles(user)[index].business_line)} />
      ),
    },
    {
      key: "product",
      header: "Product",
      render: (user) => (
        <PerProfile
          user={user}
          render={(index) => productLabel(staffProfiles(user)[index]) ?? <span className="text-text-secondary">Not applicable</span>}
        />
      ),
    },
    {
      key: "team",
      header: "Team and manager",
      cellClassName: "max-w-[18rem]",
      render: (user) => (
        <PerProfile
          user={user}
          render={(index) => {
            const lines = teamLines(staffProfiles(user)[index]);
            return lines.length ? (
              <span className="flex flex-col gap-0.5">
                {lines.map((line) => (
                  <span key={line}>{line}</span>
                ))}
              </span>
            ) : (
              <span className="text-text-secondary">No team</span>
            );
          }}
        />
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (user) => (
        <StatusBadge tone={STATUS_TONE[user.status] ?? "neutral"}>{user.status.replaceAll("_", " ")}</StatusBadge>
      ),
    },
    {
      key: "details",
      header: "Details",
      align: "right",
      render: (user) => (
        <PerProfile
          user={user}
          render={(index) => <ViewDetailsLink user={user} index={index} back={ALL_STAFF_BACK} />}
        />
      ),
    },
  ];

  return (
    <div className="space-y-3">
      <FilterBar
        value={barValue}
        onChange={(next) => update({ search: next.search, department: next.line, role: next.kind })}
        searchLabel="Search staff"
        searchPlaceholder="Name, mobile, or email"
        showStatus={false}
        showDates={false}
        kindOptions={STAFF_ROLE_OPTIONS}
        kindLabel="Role"
        note="Filters run against every staff account, not just this page."
        hasExternalFilters={filtered}
        onClear={() => update(DEFAULT_ALL_STAFF_FILTERS)}
        extra={
          <>
            <FilterSelect
              label="Product"
              value={filters.product}
              options={products}
              onValueChange={(product) => update({ product })}
            />
            <FilterSelect
              label="Manager"
              ariaLabel="Filter by team manager"
              value={filters.manager}
              options={managers}
              onValueChange={(manager) => update({ manager })}
            />
            <FilterSelect
              label="Status"
              ariaLabel="Filter by account status"
              allLabel="All statuses"
              value={filters.status}
              options={STAFF_STATUS_OPTIONS}
              onValueChange={(status) => update({ status })}
            />
          </>
        }
      />

      {state.status === "loading" ? (
        <ListLoadingState />
      ) : state.status === "error" ? (
        <FetchError status={state.code} message={state.error} onRetry={() => setReloadKey((key) => key + 1)} />
      ) : state.users.length === 0 ? (
        <ListEmptyState
          icon={Users}
          title={
            state.staffExcluded
              ? "Staff accounts are not part of your access"
              : filtered
                ? "No staff match these filters"
                : "No staff yet"
          }
          description={
            state.staffExcluded
              ? "Your Admin access leaves staff accounts out of the directory. Ask the Main Admin if you need it."
              : filtered
                ? "Try another product, department, role, manager or status."
                : "Staff appear here once an Admin adds them in Users & staff."
          }
        />
      ) : (
        <>
          <div className="overflow-hidden rounded-xl border border-border">
            <DataTable
              columns={columns}
              rows={state.users}
              rowKey={(user) => user.id}
              minWidth="min-w-[960px]"
            />
          </div>
          <p className="text-xs text-text-secondary" role="status">
            {state.total === 1 ? "1 staff member" : `${state.total} staff members`}
          </p>
          <ListPagination page={page} total={state.total} onPageChange={setPage} />
        </>
      )}
    </div>
  );
}
