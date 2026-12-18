"use client";

import { useEffect, useState } from "react";
import type { components } from "@contracts/generated/schema";
import { apiRequest } from "@/lib/api/client";
import { instantFromIST, timeInputIST } from "@/lib/media-time";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";

type Schedule = components["schemas"]["PropertyMediaSchedule"];

export function PropertyMediaSchedule({ id, close }: { id: string; close: () => void }) {
  const url = "/api/v1/properties/" + id + "/media-schedule";
  const [items, setItems] = useState<Schedule[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    void apiRequest<Schedule[]>(url).then(r => {
      if (active) { if (r.ok) setItems(r.data); else setError(r.error); }
    });
    return () => { active = false; };
  }, [url]);
  return <Dialog open onOpenChange={open => { if (!open) close(); }}>
    <DialogContent className="max-h-[85vh] overflow-auto"><DialogTitle>Media schedule</DialogTitle>
      {error && <p role="alert">{error}</p>}
      {items.map(item => <ScheduleRow key={item.key} item={item} url={url} />)}
    </DialogContent></Dialog>;
}

function ScheduleRow({ item, url }: { item: Schedule; url: string }) {
  const [saved, setSaved] = useState(item);
  const [start, setStart] = useState(timeInputIST(item.starts_at));
  const [end, setEnd] = useState(timeInputIST(item.ends_at));
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  return <form className="grid gap-2 border-t pt-3" onSubmit={async e => {
    e.preventDefault();
    setBusy(true);
    const schedule = { starts_at: instantFromIST(start), ends_at: instantFromIST(end) };
    const result = await apiRequest(url + "/" + item.key, { method: "PUT", body: {
      ...schedule, expected: { starts_at: saved.starts_at, ends_at: saved.ends_at },
    } });
    setBusy(false);
    setStatus(result.ok ? "Schedule saved." : result.error);
    if (result.ok) setSaved({ ...item, ...schedule });
  }}>
    <h3>{item.label}</h3>
    <label>Starts at (IST)<Input type="datetime-local" step="1" value={start} onChange={e => setStart(e.target.value)} /></label>
    <label>Ends at (IST)<Input type="datetime-local" step="1" value={end} onChange={e => setEnd(e.target.value)} /></label>
    <Button disabled={busy}>Save schedule</Button><p role="status">{status}</p>
  </form>;
}
