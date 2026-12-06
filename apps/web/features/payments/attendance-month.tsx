"use client";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { ContextHelp } from "@/components/ui/context-help";
import { Input } from "@/components/ui/input";
import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import {
  changeAttendanceMonth,
  getAttendanceMonth,
  type AttendanceMonth,
} from "@/lib/attendance-api";

function monthName(month: string) {
  const [year, value] = month.split("-").map(Number);
  return new Date(Date.UTC(year, value - 1, 1)).toLocaleString("en-IN", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

/**
 * Attendance close for the pay month (CS-032). Admins and Account Managers whose
 * payroll grant covers every department in the month can close or reopen it;
 * closing also prepares each department's payroll draft.
 */
export function AttendanceMonthPanel({
  month,
  onChanged,
}: {
  month: string;
  onChanged: () => void;
}) {
  const day = month + "-01";
  const [state, setState] = React.useState<AttendanceMonth>();
  const [note, setNote] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [message, setMessage] = React.useState("");
  React.useEffect(() => {
    let live = true;
    setState(undefined);
    setMessage("");
    getAttendanceMonth(day).then((result) => {
      if (!live) return;
      if (result.ok) setState(result.data);
      else setMessage(result.error);
    });
    return () => {
      live = false;
    };
  }, [day]);
  const latest = state?.revisions[0];
  const closed = Boolean(latest && !latest.reopened_at);
  async function act(action: "close" | "reopen") {
    if (!state) return;
    setBusy(true);
    setMessage("");
    const result = await changeAttendanceMonth(day, action, {
      expected_version: latest?.version ?? 0,
      note: note.trim(),
    });
    setBusy(false);
    if (!result.ok) {
      setMessage(result.error);
      return;
    }
    setState(result.data);
    setNote("");
    setMessage(
      action === "close"
        ? "Attendance closed. Payroll drafts are prepared for each department."
        : "Attendance reopened.",
    );
    onChanged();
  }
  return (
    <DashboardPanel
      id="attendance-month"
      title={`Attendance for ${monthName(month)}`}
      description={
        closed
          ? "Salary drafts use this closed attendance record. Finance reviews the drafts before release."
          : "Finish checking attendance, then close the month to prepare each department’s salary draft. Salary payments still need approval."
      }
      action={
        <ContextHelp label="closing attendance">
          Open means attendance can still change. Closing saves the month’s attendance for payroll.
          Record why you are closing or reopening it.
        </ContextHelp>
      }
    >
      {!state && !message && <p role="status">Loading attendance month…</p>}
      {state && (
        <div className="space-y-3">
          <p>
            <strong>{closed ? `Closed (revision ${latest?.version})` : "Open"}</strong>
            {!closed && state.close_blocker ? ` · ${state.close_blocker}` : ""}
          </p>
          {(state.can_close || closed) && (
            <div className="flex flex-wrap items-end gap-2">
              <label className="grid gap-1 text-sm">
                {closed ? "Reason for reopening" : "Reason for closing"}
                <Input
                  value={note}
                  maxLength={240}
                  required
                  onChange={(e) => setNote(e.target.value)}
                />
              </label>
              {closed ? (
                <Button
                  variant="outline"
                  disabled={busy || !note.trim()}
                  onClick={() => void act("reopen")}
                >
                  Reopen attendance month
                </Button>
              ) : (
                <Button disabled={busy || !note.trim()} onClick={() => void act("close")}>
                  Close attendance month
                </Button>
              )}
            </div>
          )}
        </div>
      )}
      {message && (
        <p role={message.startsWith("Attendance") ? "status" : "alert"} className="mt-2">
          {message}
        </p>
      )}
    </DashboardPanel>
  );
}
