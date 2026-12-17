"use client";

import { useState } from "react";
import { toast } from "sonner";
import type { components } from "@contracts/generated/schema";
import { apiRequest } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";

type Schemas = components["schemas"];
export type Hierarchy = Schemas["HierarchyRead"];
type Grant = Schemas["Grant"];
const root = "/api/v1/admin/hierarchy";
const field = "rounded-md border border-border bg-background px-3 py-2 text-sm";
const scopeNames = { platform: "Platform-wide", loans: "Loans", real_estate: "Real Estate" };
function grantScopeLabel(grant: Grant) {
  return grant.action.startsWith("staff.") ? "This Admin’s roster" : scopeNames[grant.scope];
}
const sameGrant = (a: Grant, b: Grant) => a.action === b.action && a.scope === b.scope;
export const loadHierarchy = () => apiRequest<Hierarchy>(root);

async function update(path: string, method: "POST" | "PUT", body?: unknown) {
  const result = await apiRequest(root + path, { method, body });
  if (!result.ok) toast.error(result.error);
  return result.ok;
}

function Permissions({
  admin,
  data,
  reload,
}: {
  admin: Schemas["AdminSummary"];
  data: Hierarchy;
  reload: () => Promise<void>;
}) {
  const [draft, setDraft] = useState(admin.grants);
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const added = draft.filter((g) => !admin.grants.some((old) => sameGrant(old, g)));
  const removed = admin.grants.filter((g) => !draft.some((item) => sameGrant(item, g)));
  const missingRosterView = draft.some((g) => ["staff.invite", "staff.suspend", "staff.restore"].includes(g.action)) &&
    !draft.some((g) => g.action === "staff.view");
  const summary = (items: Grant[]) =>
    items
      .map(
        (g) =>
          (data.catalogue.find((c) => c.action === g.action)?.label ?? g.action) +
          " · " +
          grantScopeLabel(g),
      )
      .join(", ");
  async function save() {
    setBusy(true);
    const body: Schemas["GrantUpdate"] = { expected_version: admin.version, grants: draft };
    if (await update("/admins/" + admin.id + "/grants", "PUT", body))
      toast.success("Admin powers saved.");
    await reload();
    setBusy(false);
  }
  return (
    <div className="space-y-3">
      {admin.legacy && !data.enforced && (
        <p className="text-sm">
          This Admin has legacy access until reviewed permissions are activated.
        </p>
      )}
      <Input
        aria-label="Filter powers"
        placeholder="Find a power"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      <div className="max-h-80 space-y-3 overflow-y-auto rounded-md border border-border p-3">
        {data.catalogue
          .filter((c) => c.label.toLowerCase().includes(query.toLowerCase()))
          .map((cap) => (
            <fieldset key={cap.action}>
              <legend className="font-medium">{cap.label}</legend>
              <div className="flex flex-wrap gap-x-5 gap-y-2">
                {cap.scopes.map((scope) => {
                  const grant: Grant = { action: cap.action, scope: scope as Grant["scope"] };
                  const checked = draft.some((g) => sameGrant(g, grant));
                  return (
                    <label key={scope} className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={busy}
                        onChange={() =>
                          setDraft((old) =>
                            checked ? old.filter((g) => !sameGrant(g, grant)) : [...old, grant],
                          )
                        }
                      />
                      {grantScopeLabel(grant)}
                    </label>
                  );
                })}
              </div>
            </fieldset>
          ))}
      </div>
      <div aria-live="polite" className="space-y-1 text-sm">
        {missingRosterView && <p>Grant roster viewing to let this Admin invite, suspend or restore assigned Sub Admins.</p>}
        {added.length > 0 && <p>Grant {summary(added)}</p>}
        {removed.length > 0 && <p>Revoke {summary(removed)}</p>}
        {!admin.reviewed && !added.length && !removed.length && (
          <p>Reviewing this selection confirms {draft.length} powers.</p>
        )}
      </div>
      <Button
        disabled={busy || missingRosterView || (admin.reviewed && !added.length && !removed.length)}
        onClick={() => void save()}
      >
        Save reviewed powers
      </Button>
    </div>
  );
}

function Person({
  person,
  data,
  reload,
}: {
  person: Schemas["RosterEntry"];
  data: Hierarchy;
  reload: () => Promise<void>;
}) {
  const [supervisor, setSupervisor] = useState(person.supervisor_id);
  const [reason, setReason] = useState("");
  const [invite, setInvite] = useState("");
  const [busy, setBusy] = useState(false);
  const path = "/sub-admins/" + person.id;
  const can = (action: string) => data.is_main || data.powers.some((g) => g.action === action);
  const suspended = person.status === "suspended";
  async function submit(kind: "transfer" | "status" | "invite") {
    setBusy(true);
    setInvite("");
    if (kind === "invite") {
      const res = await apiRequest<Schemas["StaffInviteLinkRead"]>(root + path + "/invite", {
        method: "POST",
      });
      if (res.ok) setInvite(new URL(res.data.share_path, window.location.origin).href);
      else toast.error(res.error);
    } else if (kind === "transfer") {
      await update(path + "/supervisor", "PUT", {
        supervisor_id: supervisor,
        expected_version: person.version,
      } satisfies Schemas["Transfer"]);
      await reload();
    } else {
      await update(path + "/status", "POST", {
        status: suspended ? "active" : "suspended",
        reason,
        expected_version: person.version,
      } satisfies Schemas["StaffStatus"]);
      await reload();
    }
    setBusy(false);
  }
  return (
    <li className="space-y-3 border-t border-border py-3">
      <div>
        <strong>{person.name}</strong> · {person.staff_code}
        <p className="text-sm">
          Staff {person.status} · Dashboard {person.access_status}
        </p>
      </div>
      {data.is_main && (
        <div className="flex flex-wrap items-center gap-2">
          <label>
            Supervisor{" "}
            <select
              className={field}
              value={supervisor}
              onChange={(e) => setSupervisor(e.target.value)}
            >
              <option value={data.main_id}>Main Admin</option>
              {data.admins
                .filter((a) => a.active || a.id === person.supervisor_id)
                .map((a) => (
                  <option key={a.id} value={a.id} disabled={!a.active}>
                    {a.name}
                  </option>
                ))}
            </select>
          </label>
          <Button
            variant="outline"
            disabled={busy || supervisor === person.supervisor_id}
            onClick={() => void submit("transfer")}
          >
            Transfer
          </Button>
        </div>
      )}
      {can(suspended ? "staff.restore" : "staff.suspend") && (
        <div className="flex flex-wrap items-center gap-2">
          <Input
            className="max-w-sm"
            aria-label={"Reason for changing " + person.name + "'s staff status"}
            placeholder="Reason for status change"
            value={reason}
            maxLength={240}
            onChange={(e) => setReason(e.target.value)}
          />
          <Button
            variant="outline"
            disabled={busy || !reason.trim()}
            onClick={() => void submit("status")}
          >
            {suspended ? "Restore staff access" : "Suspend staff access"}
          </Button>
        </div>
      )}
      {can("staff.invite") && !suspended && (
        <Button variant="outline" disabled={busy} onClick={() => void submit("invite")}>
          Issue first-login link
        </Button>
      )}
      {invite && (
        <label className="block">
          First-login link
          <Input readOnly value={invite} onFocus={(e) => e.target.select()} />
        </label>
      )}
    </li>
  );
}

export function AdminHierarchy({ data, reload }: { data: Hierarchy; reload: () => Promise<void> }) {
  const [selected, setSelected] = useState(data.main_id);
  const [busy, setBusy] = useState(false);
  const admin = data.admins.find((a) => a.id === selected);
  const people = data.is_main
    ? data.roster.filter((p) => p.supervisor_id === selected)
    : data.roster;
  return (
    <DashboardPanel title={data.is_main ? "Admin supervision" : "My Sub Admins"}>
      <div className="space-y-5">
        {data.is_main && (
          <label className="block">
            Reporting to{" "}
            <select
              className={field}
              value={selected}
              onChange={(e) => setSelected(e.target.value)}
            >
              <option value={data.main_id}>
                Main Admin ({data.roster.filter((p) => p.supervisor_id === data.main_id).length})
              </option>
              {data.admins.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} ({data.roster.filter((p) => p.supervisor_id === a.id).length})
                  {a.reviewed ? "" : " · review needed"}
                </option>
              ))}
            </select>
          </label>
        )}
        {admin && (
          <Permissions
            key={admin.id + ":" + admin.version}
            admin={admin}
            data={data}
            reload={reload}
          />
        )}
        {admin && people.length > 0 && (
          <Button
            variant="outline"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              await update("/admins/" + admin.id + "/return-roster", "POST", {
                versions: Object.fromEntries(people.map((p) => [p.id, p.version])),
              });
              await reload();
              setBusy(false);
            }}
          >
            Return all {people.length} Sub Admins to Main Admin
          </Button>
        )}
        {people.length ? (
          <ul>
            {people.map((p) => (
              <Person key={p.id + ":" + p.version} data={data} person={p} reload={reload} />
            ))}
          </ul>
        ) : (
          <p className="text-sm">No Sub Admins to show.</p>
        )}
        {data.is_main && !data.enforced && (
          <div className="space-y-2 border-t border-border pt-3">
            <p className="text-sm">
              Apply the reviewed powers to all existing Admins. New Admins already use individual
              grants.
            </p>
            <Button
              disabled={busy || data.admins.some((a) => a.legacy && !a.reviewed)}
              onClick={async () => {
                setBusy(true);
                await update("/enforce", "POST");
                await reload();
                setBusy(false);
              }}
            >
              Activate reviewed permissions
            </Button>
          </div>
        )}
      </div>
    </DashboardPanel>
  );
}
