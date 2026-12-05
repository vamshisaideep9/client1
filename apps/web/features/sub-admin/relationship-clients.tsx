"use client";

import * as React from "react";
import { parseAsString, useQueryState } from "nuqs";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { ListPagination } from "@/features/dashboard/list-states";
import { useMe } from "@/features/dashboard/me-provider";
import {
  RECORD_KIND_LABELS,
  RELATIONSHIP_CLIENT_PAGE_SIZE,
  addRelationshipClientNote,
  clientRecordSummary,
  getRelationshipClientRecords,
  listRelationshipClientNotes,
  listRelationshipClients,
  recordStatusText,
  type RelationshipClient,
  type RelationshipClientList,
  type RelationshipClientNote,
  type RelationshipClientRecord,
  type RelationshipClientRecords,
} from "@/lib/client-relationships";
import { formatDate } from "@/lib/format";
import { formatMobile } from "@/lib/phone";
import { ACCESS_LINES, assignedLines } from "@/lib/sub-admin-access";

const CLIENT_QUERY = parseAsString.withOptions({ history: "replace", scroll: false });

export function clientDisplayName(client: Pick<RelationshipClient, "name" | "customer_code">): string {
  return client.name ?? client.customer_code;
}

/** The Clients tab: the calling RM's assigned Clients, then one read-only Client. */
export function RelationshipClients() {
  const { me } = useMe();
  const [clientId, setClientId] = useQueryState("client", CLIENT_QUERY);
  const [search, setSearch] = React.useState("");
  const [debounced, setDebounced] = React.useState("");
  const [page, setPage] = React.useState(0);
  const [list, setList] = React.useState<RelationshipClientList>();
  const [error, setError] = React.useState("");
  const [attempt, setAttempt] = React.useState(0);

  React.useEffect(() => {
    const timer = setTimeout(() => setDebounced(search.trim()), 300);
    return () => clearTimeout(timer);
  }, [search]);
  React.useEffect(() => setPage(0), [debounced]);
  React.useEffect(() => {
    let live = true;
    setList(undefined);
    setError("");
    void listRelationshipClients({ search: debounced, offset: page * RELATIONSHIP_CLIENT_PAGE_SIZE }).then(
      (result) => {
        if (!live) return;
        if (result.ok) setList(result.data);
        else setError(result.error);
      },
    );
    return () => { live = false; };
  }, [debounced, page, attempt]);

  const writableLines = assignedLines(me?.subAdminAccess, "relationship_manager", "follow_up");

  return <>
    <DashboardPanel title="Assigned Clients"
      description="Clients you look after on your departments. Records are read-only.">
      <div className="mb-4 max-w-sm space-y-1.5">
        <label htmlFor="relationship-client-search" className="text-sm font-medium">Search Clients</label>
        <Input id="relationship-client-search" type="search" value={search} maxLength={100}
          placeholder="Name, customer code or mobile" onChange={(event) => setSearch(event.target.value)} />
      </div>
      {error ? <div role="alert"><p className="text-sm text-destructive">{error}</p><Button size="sm" variant="outline" onClick={() => setAttempt((value) => value + 1)}>Retry</Button></div>
        : list === undefined ? <p role="status" className="text-sm">Loading Clients…</p>
          : <>
            <RelationshipClientCards clients={list.clients} selectedId={clientId}
              empty={debounced ? "No assigned Client matches this search." : "No Clients are assigned to you."}
              onSelect={(client) => void setClientId(client.id)} />
            <ListPagination page={page} total={list.total} onPageChange={setPage}
              pageSize={RELATIONSHIP_CLIENT_PAGE_SIZE} />
          </>}
    </DashboardPanel>
    {clientId ? <ClientDetail key={clientId} clientId={clientId} writableLines={writableLines}
      onClose={() => void setClientId(null)} /> : null}
  </>;
}

export function RelationshipClientCards({
  clients,
  selectedId,
  empty,
  onSelect,
}: {
  clients: RelationshipClient[];
  selectedId?: string | null;
  empty: string;
  onSelect: (client: RelationshipClient) => void;
}) {
  if (!clients.length) return <p className="text-sm text-text-secondary">{empty}</p>;
  return <ul className="grid gap-2 md:grid-cols-2">{clients.map((client) => (
    <li key={client.id}>
      <button type="button" aria-pressed={selectedId === client.id} onClick={() => onSelect(client)}
        className="w-full rounded-lg border border-border p-3 text-left hover:bg-muted/50 aria-pressed:border-ring aria-pressed:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <span className="block font-medium">{clientDisplayName(client)} · {client.customer_code}</span>
        <span className="block text-xs text-text-secondary">
          {ACCESS_LINES[client.business_line]} · {formatMobile(client.mobile)}
        </span>
        <span className="block text-xs text-text-secondary">
          {clientRecordSummary(client)}
          {client.latest_status ? ` · Latest: ${recordStatusText(client.latest_status)}` : ""}
          {client.latest_at ? ` (${formatDate(client.latest_at)})` : ""}
        </span>
      </button>
    </li>
  ))}</ul>;
}

function ClientDetail({
  clientId,
  writableLines,
  onClose,
}: {
  clientId: string;
  writableLines: readonly string[];
  onClose: () => void;
}) {
  const [detail, setDetail] = React.useState<RelationshipClientRecords>();
  const [error, setError] = React.useState("");
  const [attempt, setAttempt] = React.useState(0);
  React.useEffect(() => {
    let live = true;
    void getRelationshipClientRecords(clientId).then((result) => {
      if (!live) return;
      if (result.ok) setDetail(result.data);
      else setError(result.error);
    });
    return () => { live = false; };
  }, [clientId, attempt]);

  if (error) {
    return <DashboardPanel title="Client">
      <div role="alert" className="space-y-2">
        <p className="text-sm text-destructive">{error}</p>
        <div className="flex gap-2">
          <Button size="sm" variant="outline" onClick={() => { setError(""); setAttempt((value) => value + 1); }}>Retry</Button>
          <Button size="sm" variant="ghost" onClick={onClose}>Close</Button>
        </div>
      </div>
    </DashboardPanel>;
  }
  if (!detail) {
    return <DashboardPanel title="Client"><p role="status" className="text-sm">Loading Client…</p></DashboardPanel>;
  }
  const { client } = detail;
  const name = clientDisplayName(client);
  return <>
    <DashboardPanel id="relationship-client-records" title={`Records for ${name}`}
      description={`${client.customer_code} · ${ACCESS_LINES[client.business_line]} · ${formatMobile(client.mobile)}. Read-only: documents and KYC stay with the assigned staff.`}
      action={<Button size="sm" variant="outline" onClick={onClose}>Close</Button>}>
      <ClientRecordsTable name={name} records={detail.records} />
    </DashboardPanel>
    <ClientNotes client={client} writable={writableLines.includes(client.business_line)} />
  </>;
}

export function ClientRecordsTable({ name, records }: { name: string; records: RelationshipClientRecord[] }) {
  if (!records.length) return <p className="text-sm text-text-secondary">This Client has no records yet.</p>;
  return <div className="overflow-x-auto">
    <table className="w-full min-w-[640px] text-left text-sm" aria-label={`Records for ${name}`}>
      <thead className="border-b border-border text-xs uppercase tracking-wide text-text-secondary">
        <tr>
          <th scope="col" className="px-3 py-2 font-medium">Record</th>
          <th scope="col" className="px-3 py-2 font-medium">Reference</th>
          <th scope="col" className="px-3 py-2 font-medium">Status</th>
          <th scope="col" className="px-3 py-2 font-medium">Product</th>
          <th scope="col" className="px-3 py-2 font-medium">Created</th>
          <th scope="col" className="px-3 py-2 font-medium">Last update</th>
        </tr>
      </thead>
      <tbody>
        {records.map((record) => (
          <tr key={`${record.kind}-${record.id}`} className="border-b border-border last:border-0">
            <td className="px-3 py-2">{RECORD_KIND_LABELS[record.kind]}</td>
            <td className="whitespace-nowrap px-3 py-2 font-mono tabular-nums">{record.ref ?? "-"}</td>
            <td className="px-3 py-2">{recordStatusText(record.status)}</td>
            <td className="px-3 py-2">{record.product_label ?? "-"}</td>
            <td className="whitespace-nowrap px-3 py-2">{formatDate(record.created_at)}</td>
            <td className="whitespace-nowrap px-3 py-2">{record.updated_at ? formatDate(record.updated_at) : "-"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>;
}

function ClientNotes({ client, writable }: { client: RelationshipClient; writable: boolean }) {
  const [items, setItems] = React.useState<RelationshipClientNote[]>();
  const [error, setError] = React.useState("");
  const [note, setNote] = React.useState("");
  const [kind, setKind] = React.useState<RelationshipClientNote["kind"]>("follow_up");
  const [busy, setBusy] = React.useState(false);
  const [attempt, setAttempt] = React.useState(0);
  const noteId = React.useId();
  React.useEffect(() => {
    let live = true;
    void listRelationshipClientNotes(client.id).then((result) => {
      if (!live) return;
      if (result.ok) setItems(result.data);
      else setError(result.error);
    });
    return () => { live = false; };
  }, [client.id, attempt]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const result = await addRelationshipClientNote(client.id, { kind, note });
    if (result.ok) {
      setItems((previous) => [result.data, ...(previous ?? [])].slice(0, 100));
      setNote("");
    } else setError(result.error);
    setBusy(false);
  }

  return <DashboardPanel title={`Follow-up notes for ${clientDisplayName(client)}`}>
    {writable ? <form onSubmit={(event) => void submit(event)} className="mb-4 space-y-2">
      <label className="flex items-center gap-3 text-sm">Note type
        <select className="h-10 rounded-md border border-input bg-background px-2" value={kind}
          onChange={(event) => setKind(event.target.value === "recommendation" ? "recommendation" : "follow_up")}>
          <option value="follow_up">Follow-up</option><option value="recommendation">Recommendation</option>
        </select>
      </label>
      <label className="block text-sm" htmlFor={noteId}>Note</label>
      <Textarea id={noteId} value={note} maxLength={1000} onChange={(event) => setNote(event.target.value)} required />
      <Button type="submit" disabled={busy || items === undefined || !note.trim()}>{busy ? "Saving…" : "Save note"}</Button>
    </form> : null}
    {error ? <div role="alert"><p className="text-sm text-destructive">{error}</p>{items === undefined ? <Button size="sm" variant="outline" onClick={() => { setError(""); setAttempt((value) => value + 1); }}>Retry</Button> : null}</div> : null}
    {!items && !error ? <p role="status" className="text-sm">Loading notes…</p> : null}
    {items?.length ? <ol className="divide-y divide-border">{items.map((item) => (
      <li className="py-3" key={item.id}>
        <p className="text-xs font-medium text-text-secondary">{item.kind === "follow_up" ? "Follow-up" : "Recommendation"} · {formatDate(item.created_at)}</p>
        <p className="whitespace-pre-wrap break-words text-sm">{item.note}</p>
      </li>
    ))}</ol> : items ? <p className="text-sm text-text-secondary">No notes yet.</p> : null}
  </DashboardPanel>;
}
