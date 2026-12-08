"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AttendanceBreakdownDialog } from "@/features/payments/attendance-breakdown";
import { useConfirm } from "@/components/ui/confirm-dialog";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MultiSelect } from "@/components/ui/multi-select";
import { Textarea } from "@/components/ui/textarea";
import {
  DashboardHeader, DashboardPage, DashboardPanel, DashboardTextLink,
} from "@/features/dashboard/dashboard-ui";
import { FetchError } from "@/features/dashboard/fetch-error";
import { ListLoadingState } from "@/features/dashboard/list-states";
import { StatusBadge } from "@/features/dashboard/status-badge";
import {
  cancelAttendanceRequest, requestAttendanceAdjustment, requestAttendanceCorrection,
  requestAttendanceLeave, setAttendanceClock, type AttendanceDay, type AttendanceLeave, type AttendanceMine,
} from "@/lib/attendance-api";
import { cn } from "@/lib/utils";
import {
  ATTENDANCE_CODES, ATTENDANCE_STATUS, attendanceBadges, attendanceDate, attendanceLegend, attendanceTime, dayCodes,
  duration, istDay, leaveLabel, monthDays, previousMonth, requestLabel, type AttendanceBadge,
} from "./attendance-display";
import { AttendanceLegend } from "./attendance-legend";
import { AttendanceCertificateControl } from "./attendance-certificate-control";
import { prepareAttendanceChime } from "./attendance-chime";
import {
  COMP_OFF_WINDOW_DAYS, REQUEST_KIND_LABELS, addDays, balanceText, dayCalendar, leaveGroups,
  requestKindsForDay, requestKindsForEntry, type RequestEntry, type RequestKind,
} from "./attendance-requests";
import { useAttendanceState } from "./use-attendance-state";

function usePunchWindow(serverTime: string) {
  const observed = Date.parse(serverTime);
  const day = istDay(new Date(observed));
  const opens = Date.parse(day + "T09:15:00+05:30");
  const closes = Date.parse(day + "T18:45:00+05:30");
  const [elapsed, setElapsed] = useState({ observed, ms: 0 });
  const now = observed + (elapsed.observed === observed ? elapsed.ms : 0);
  useEffect(() => {
    const started = performance.now();
    const timers = [opens, closes].filter((at) => at > observed).map((at) =>
      window.setTimeout(() => setElapsed({ observed, ms: Math.max(at - observed, performance.now() - started) }), at - observed)
    );
    return () => timers.forEach(window.clearTimeout);
  }, [observed, opens, closes]);
  return { open: now >= opens && now < closes, ended: now >= closes };
}

function AttendanceClock({ payload, refresh }: { payload: AttendanceMine; refresh: () => void }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const windowState = usePunchWindow(payload.server_time);
  const row = payload.today;
  const running = row?.status === "checked_in";
  useEffect(() => {
    if (!running || !row.check_in) return;
    const serverMinutes = Math.max(0, (Date.parse(payload.server_time) - Date.parse(row.check_in)) / 60_000);
    const viewedAt = performance.now();
    const update = () => setElapsed(Math.floor(serverMinutes + (performance.now() - viewedAt) / 60_000));
    update();
    const timer = window.setInterval(update, 15_000);
    return () => window.clearInterval(timer);
  }, [payload.server_time, row, running]);
  async function punch() {
    const chime = prepareAttendanceChime(!running);
    setBusy(true);
    setMessage("");
    const response = await setAttendanceClock(!running);
    setBusy(false);
    const expired = response.ok && running && response.data.system_check_out && !response.data.check_out;
    chime?.(response.ok && !expired);
    if (response.ok) {
      setMessage(expired ? "Your previous shift closed at midnight IST without a logout." : running ? "Attendance logout recorded." : "Attendance login recorded.");
      refresh();
    } else {
      setMessage(response.error);
    }
  }

  if (!payload.policy) return <p className="text-sm text-text-secondary">Admin setup is pending. Attendance will open after the policy is configured.</p>;
  const workDay = payload.work_day;
  const outsideEmployment = Boolean((payload.employment_start && workDay < payload.employment_start)
    || (payload.employment_end && workDay > payload.employment_end));
  const clockAvailable = running || (!outsideEmployment && !row?.check_in && row?.leave_units !== 2);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-medium">{attendanceDate(payload.work_day)}</span>
        {row ? <StatusBadge tone={running ? "info" : row.status === "present" ? "success" : "neutral"}>{ATTENDANCE_STATUS[row.status]}</StatusBadge> : null}
        {row?.late ? <StatusBadge tone="warning">Late</StatusBadge> : null}
      </div>
      <dl className="grid gap-2 text-sm sm:grid-cols-3">
        <div><dt className="text-text-secondary">Login (IST)</dt><dd>{attendanceTime(row?.check_in ?? null)}</dd></div>
        <div><dt className="text-text-secondary">{row?.system_check_out && !row.original_check_out && row.system_check_out === row.check_out ? "System logout (IST)" : "Logout (IST)"}</dt><dd>{attendanceTime(row?.check_out ?? null)}</dd></div>
        <div><dt className="text-text-secondary">{running ? "Elapsed (estimate)" : "Worked"}</dt><dd>{duration(running ? elapsed : row?.worked_minutes ?? 0)}</dd></div>
      </dl>
      {clockAvailable ? <Button disabled={busy || !windowState.open} variant={running ? "destructive" : "default"} className={running ? undefined : "bg-green-700 text-white hover:bg-green-800"} onClick={() => void punch()}>{running ? "Logout" : "Login"}</Button> : null}
      {clockAvailable && !windowState.open && <p className="text-sm text-text-secondary">
        Attendance opens at 9:15 am and closes at 6:45 pm IST.
        {running && windowState.ended && " For a missed logout, select the date in Attendance and request a correction."}
      </p>}
      {outsideEmployment && !running ? <p className="text-sm text-text-secondary">This work date is outside your recorded employment period.</p> : null}
      {message ? <p role="status" className="text-sm text-text-secondary">{message}</p> : null}
    </div>
  );
}

export function AttendanceTodayCard() {
  const { payload, error, refresh } = useAttendanceState();
  return (
    <DashboardPanel title="Attendance today" action={<DashboardTextLink href="/dashboard/attendance">View attendance</DashboardTextLink>}>
      {error ? <FetchError status={error.status} message={error.message} onRetry={refresh} />
        : payload ? <AttendanceClock payload={payload} refresh={refresh} />
          : <ListLoadingState rows={1} />}
    </DashboardPanel>
  );
}

type OpenRequest = { entry?: RequestEntry; date?: string; trigger?: HTMLElement };

/** The badges a calendar date shows: its recorded codes, else its calendar day off. */
function calendarBadges(date: string, entry: AttendanceDay | undefined, payload: AttendanceMine): AttendanceBadge[] {
  if (entry) return attendanceBadges(entry);
  const calendar = dayCalendar(date, payload);
  return calendar === "week_off" ? [ATTENDANCE_CODES.SUN] : calendar === "holiday" ? [ATTENDANCE_CODES.H] : [];
}

export function StaffAttendanceView() {
  const [month, setMonth] = useState(previousMonth);
  const { payload, error, refresh } = useAttendanceState(month);
  const [request, setRequest] = useState<OpenRequest | null>(null);
  const [message, setMessage] = useState("");
  const [cancelling, setCancelling] = useState<string | null>(null);
  const [codeFilter, setCodeFilter] = useState<string[]>([]);
  const { confirm, confirmDialog } = useConfirm();
  const calendar = monthDays(month);
  const dates = new Map(payload?.days.map((day) => [day.day, day]));
  if (payload?.today) dates.set(payload.today.day, dates.get(payload.today.day) ?? payload.today);
  const holidayDates = new Map(payload?.holidays.map((holiday) => [holiday.day, holiday.name]));
  const firstWeekday = new Date(`${calendar[0]}T12:00:00Z`).getUTCDay();
  const today = payload ? istDay(new Date(payload.server_time)) : "";
  const leaveTypes = payload?.leave_types ?? [];
  const codeOptions = payload ? attendanceLegend(payload.days, leaveTypes).map(({ code, label }) => ({ value: code, label: `${code} · ${label}` })) : [];
  const matches = (codes: readonly string[]) => !codeFilter.length || codes.some((code) => codeFilter.includes(code));
  const shownDays = payload?.days.filter((day) => matches(dayCodes(day))) ?? [];
  const leaveChoices = payload ? leaveGroups(payload) : { paid: [], unpaid: [] };
  async function cancel(id: string) {
    if (cancelling || !await confirm({ title: "Cancel this request?", confirmLabel: "Cancel request" })) return;
    setCancelling(id);
    const response = await cancelAttendanceRequest(id);
    setCancelling(null);
    setMessage(response.ok ? "Request cancelled." : response.error);
    if (response.ok) refresh();
  }
  const autoLogouts = payload?.days.filter((day) => dayCodes(day).includes("AL")).length ?? 0;
  return (
    <DashboardPage>
      <DashboardHeader title="Attendance" description="Record your work day, check your hours and manage leave or corrections." />
      {error ? <FetchError status={error.status} message={error.message} onRetry={refresh} /> : !payload
        ? <ListLoadingState rows={3} />
        : <>
            <DashboardPanel title="Today"><AttendanceClock payload={payload} refresh={refresh} /></DashboardPanel>
            <DashboardPanel title="Monthly attendance" description="Work dates and recorded times use IST. Choose a date to request leave, a correction or a regularization for it.">
              <div className="mb-4 grid gap-3 sm:max-w-xl sm:grid-cols-2">
                <div className="min-w-0 space-y-1.5">
                  <Label htmlFor="attendance-month">Month</Label>
                  <Input id="attendance-month" type="month" value={month} min="2000-01" max="9998-12"
                    onChange={(event) => { if (event.target.value) setMonth(event.target.value); }} />
                </div>
                <div className="min-w-0 space-y-1.5">
                  <span aria-hidden="true" className="block text-sm font-medium leading-none">Codes</span>
                  <MultiSelect label="All codes" ariaLabel="Codes" options={codeOptions} value={codeFilter}
                    onChange={setCodeFilter} searchable={false} clearLabel="Show all codes"
                    summary={(selected) => selected.join(", ")} />
                </div>
              </div>
              <p className="mb-3 text-sm text-text-secondary">
                {payload.policy && <span className="mb-2 block">
                  <AttendanceBreakdownDialog line={payload.payroll_line ?? null} month={month} />
                </span>}
                {duration(payload.days.reduce((total, day) => total + day.worked_minutes, 0))} worked ·{" "}
                {payload.days.filter((day) => day.late).length} late ·{" "}
                {payload.days.reduce((total, day) => total + day.leave_units, 0) / 2} leave days
                {payload.days.some((day) => day.lop_units != null)
                  ? ` · ${payload.days.reduce((total, day) => total + (day.lop_units ?? 0), 0) / 4} LOP days`
                  : ""}
                {autoLogouts ? ` · ${autoLogouts} auto ${autoLogouts === 1 ? "logout" : "logouts"}` : ""}
              </p>
              {codeFilter.length ? <p role="status" className="mb-3 text-sm">
                {shownDays.length} {shownDays.length === 1 ? "day shows" : "days show"} {codeFilter.join(" or ")}.
              </p> : null}
              <AttendanceLegend days={payload.days} leaveTypes={leaveTypes} />
              <div className="grid grid-cols-7 gap-1 text-xs" role="group" aria-label="Attendance calendar">
                {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((day) => (
                  <span key={day} aria-hidden="true" className="text-center text-text-secondary">{day}</span>
                ))}
                {Array.from({ length: firstWeekday }, (_, index) => <span key={index} aria-hidden />)}
                {calendar.map((date) => {
                  const entry = dates.get(date);
                  const status = entry ? ATTENDANCE_STATUS[entry.status] : holidayDates.get(date) ?? "—";
                  const badges = calendarBadges(date, entry, payload);
                  const shown = matches(badges.map(({ code }) => code));
                  const isToday = date === today;
                  const meaning = [...badges.map(({ label }) => label), ...(entry && badges.length ? [] : [entry ? status : holidayDates.get(date) ?? "Nothing recorded"])];
                  return <button key={date} type="button" aria-haspopup="dialog" aria-current={isToday ? "date" : undefined}
                    aria-label={`${attendanceDate(date)}${isToday ? ", today" : ""}: ${[...new Set(meaning)].join(", ")}`}
                    data-match={shown ? undefined : "false"}
                    onClick={(event) => setRequest({ date, trigger: event.currentTarget })}
                    className={cn(
                      "min-h-11 min-w-0 rounded-lg border p-1 text-center transition-colors hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring motion-reduce:transition-none sm:p-2",
                      isToday ? "border-brand-cta" : "border-border",
                    )}>
                    <time dateTime={date} className={cn("block font-medium", !shown && "text-text-secondary")}>{Number(date.slice(-2))}</time>
                    {shown ? <>
                      <span className="flex flex-wrap justify-center gap-0.5">
                        {badges.map(({ code, label, tone }) => <span key={code} className={`rounded px-1 font-medium ${tone}`} title={label}>
                          <span aria-hidden="true">{code}</span><span className="sr-only">{label}</span>
                        </span>)}
                      </span>
                      <span className="block text-text-secondary [overflow-wrap:anywhere]">{status}</span>
                    </> : null}
                  </button>;
                })}
              </div>
              {shownDays.length ? (
                <details key={month} className="group mt-4 border-t border-border">
                  <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-2 rounded text-sm font-medium focus-visible:outline-2 focus-visible:outline-ring [&::-webkit-details-marker]:hidden">
                    Daily attendance details
                    <ChevronDown aria-hidden="true" className="size-4 group-open:rotate-180" />
                  </summary>
                  <ul aria-label="Daily attendance history" className="divide-y divide-border">
                    {shownDays.map((day) => (
                      <li key={day.day} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                        <span>{attendanceDate(day.day)} · {dayCodes(day).length ? `${dayCodes(day).join(" ")} · ` : ""}{ATTENDANCE_STATUS[day.status]}{day.lop_units ? ` · ${day.lop_units / 4} day LOP` : ""}</span>
                        <span className="text-text-secondary">{attendanceTime(day.check_in)} – {attendanceTime(day.check_out ?? day.system_check_out ?? null)}{day.system_check_out && !day.check_out ? " (system)" : ""} · {duration(day.worked_minutes)}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              ) : <p className="mt-3 text-sm text-text-secondary">{codeFilter.length ? "No days this month show these codes." : "No attendance recorded this month."}</p>}
            </DashboardPanel>
            <DashboardPanel title="Leave and corrections">
              {payload.policy ? (
                <div className="flex flex-wrap gap-2">
                  <Button onClick={(event) => setRequest({ entry: "leave", trigger: event.currentTarget })} disabled={!leaveChoices.paid.length && !leaveChoices.unpaid.length}>Request leave</Button>
                  <Button variant="outline" onClick={(event) => setRequest({ entry: "correction", trigger: event.currentTarget })}>Request correction</Button>
                  {payload.policy.session_clock ? <Button variant="outline" onClick={(event) => setRequest({ entry: "regularization", trigger: event.currentTarget })}>Request regularization</Button> : null}
                </div>
              ) : <p className="text-sm text-text-secondary">Leave and corrections open after Admin setup.</p>}
              {/* Loss-of-pay leave (paid: false) has no balance to show here. */}
              {payload.balances.some((balance) => balance.paid !== false) ? (
                <ul className="mt-4 space-y-1 text-sm" aria-label={`Leave balance for ${payload.balance_year}`}>
                  {payload.balances.filter((balance) => balance.paid !== false).map((balance) => <li key={balance.leave_type}>
                    {leaveLabel(balance.leave_type)} · {Math.max(0, balance.allocated_units - balance.used_units) / 2} days left of {balance.allocated_units / 2} ({balance.month ? new Intl.DateTimeFormat("en-IN", { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(balance.month)) : payload.balance_year})
                  </li>)}
                </ul>
              ) : null}
              {message ? <p role="status" className="mt-3 text-sm">{message}</p> : null}
              {payload.requests.length ? (
                <ul className="mt-4 divide-y divide-border">
                  {payload.requests.map((row) => (
                    <li key={row.id} className="flex flex-wrap justify-between gap-2 py-3 text-sm">
                      <div className="min-w-0">
                        <p className="font-medium">{requestLabel(row)} · {attendanceDate(row.start_day)}{row.end_day !== row.start_day ? ` – ${attendanceDate(row.end_day)}` : ""}</p>
                        <p className="text-text-secondary [overflow-wrap:anywhere]">{leaveLabel(row.status)} · Submitted {attendanceDate(istDay(new Date(row.created_at)))} at {attendanceTime(row.created_at)}{row.decisions.at(-1)?.note ? ` · ${row.decisions.at(-1)?.note}` : ""}</p>
                      </div>
                      {row.status === "pending" || (!row.two_stage && row.status === "approved" && row.kind === "leave" && row.start_day > istDay(new Date(payload.server_time))) ? (
                        <Button variant="outline" size="sm" disabled={cancelling !== null} onClick={() => void cancel(row.id)}>Cancel request</Button>
                      ) : null}
                      {row.certificate_required ? <div className="w-full rounded-md border border-border p-3">
                        <AttendanceCertificateControl requestId={row.id} editable={row.status === "pending"} />
                      </div> : null}
                    </li>
                  ))}
                </ul>
              ) : <p className="mt-3 text-sm text-text-secondary">No requests for this month.</p>}
            </DashboardPanel>
            {request ? <AttendanceRequestDialog entry={request.entry} date={request.date} trigger={request.trigger} payload={payload}
              close={() => setRequest(null)}
              saved={(day, certificate) => { setMonth(day.slice(0, 7)); setMessage(certificate ? "Request submitted. Upload the required medical certificate below." : "Request submitted."); refresh(); }} /> : null}
          </>}
      {confirmDialog}
    </DashboardPage>
  );
}

const selectClass = "mt-1 min-h-10 w-full rounded-md border border-input bg-background p-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

const KIND_HELP: Record<RequestKind, string> = {
  comp_off: "Your approved work on this holiday earns a paid day off. Choose the day off, or leave it empty to take the next scheduled working day.",
  holiday_work: "Ask for your work on this holiday or weekly off to be approved. Once it is approved you can request a comp-off for it.",
  correction: "Enter the correct login and logout times in IST. Approval updates the hours and attendance status for that day. The original punches stay on record.",
  late_waiver: "Ask for the late login on this day to be excused.",
  early_exit: "Ask for the early exit on this day to be excused.",
  leave: "Choose the days and leave type to send for review.",
  on_duty: "Tell your reviewer you were working away from the office on this day.",
};

/**
 * Leave, a punch correction or a regularization. Opened from a calendar
 * `date`, it offers only the requests that make sense for that day (see
 * `requestKindsForDay`) with the date filled in; opened from a "Request …"
 * button (`entry`), it asks for the date.
 */
export function AttendanceRequestDialog({ entry = "leave", date, trigger, payload, close, saved }: {
  entry?: RequestEntry;
  date?: string;
  trigger?: HTMLElement;
  payload: AttendanceMine;
  close: () => void;
  saved: (day: string, certificate: boolean) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const today = istDay(new Date(payload.server_time));
  const groups = leaveGroups(payload);
  const compOffDays = payload.comp_off_days ?? [];
  const sessionClock = Boolean(payload.policy?.session_clock);
  const recorded = date ? payload.days.find((day) => day.day === date) ?? (payload.today?.day === date ? payload.today : undefined) : undefined;
  const kinds = !payload.policy ? [] : date ? requestKindsForDay({
    date, today, calendar: dayCalendar(date, payload), day: recorded, compOffDays, sessionClock,
    canRequestLeave: groups.paid.length + groups.unpaid.length > 0,
    employmentStart: payload.employment_start, employmentEnd: payload.employment_end,
  }) : requestKindsForEntry(entry, compOffDays);
  const [chosen, setChosen] = useState<RequestKind | null>(kinds[0] ?? null);
  const kind = chosen && kinds.includes(chosen) ? chosen : kinds[0] ?? null;
  const [leaveType, setLeaveType] = useState(groups.paid[0]?.leave_type ?? groups.unpaid[0]?.leave_type ?? "");
  const [workedDay, setWorkedDay] = useState(date ?? compOffDays[0] ?? "");
  const unpaid = groups.unpaid.some((type) => type.leave_type === leaveType);
  const balance = unpaid ? null : balanceText(payload, leaveType);
  const leaveStart = date && date > today ? date : today;
  const title = date ? `Requests for ${attendanceDate(date)}`
    : entry === "leave" ? "Request leave" : entry === "regularization" ? "Request regularization" : "Request an attendance correction";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!kind) return;
    const form = new FormData(event.currentTarget);
    const field = (name: string) => String(form.get(name) ?? "");
    const reason = field("reason").trim();
    const leaveSession = field("leave_session") as NonNullable<AttendanceLeave["leave_session"]> | "";
    if (reason.length < 3) { setError("Enter a reason of at least three characters."); return; }
    setBusy(true);
    setError("");
    const response = kind === "leave" ? await requestAttendanceLeave({
      start_day: field("start"), end_day: field("end"), half_day: form.has("half") || Boolean(leaveSession),
      leave_type: leaveType, reason, leave_session: leaveSession || null,
    }) : kind === "correction" ? await requestAttendanceCorrection({
      day: field("day"), check_in: `${field("check_in")}:00+05:30`,
      check_out: `${field("check_out")}:00+05:30`, reason,
    }) : await requestAttendanceAdjustment({
      day: field("day"), adjustment_type: kind, reason,
      ...(kind === "comp_off" && field("end_day") ? { end_day: field("end_day") } : {}),
    });
    setBusy(false);
    if (!response.ok) {
      setError(response.status === 409 || response.status === 422 ? `This request could not be sent: ${response.error}` : response.error);
      return;
    }
    saved(response.data.start_day, Boolean(response.data.certificate_required));
    close();
  }

  const dayField = (id: string, max?: string) => <div><Label htmlFor={id}>Work date</Label>
    <Input id={id} name="day" type="date" required readOnly={Boolean(date)} max={max}
      defaultValue={date ?? payload.work_day} aria-describedby={date ? `${id}-fixed` : undefined} />
    {date ? <p id={`${id}-fixed`} className="mt-1 text-xs text-text-secondary">From the date you chose in the calendar.</p> : null}
  </div>;

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !busy) close(); }}>
      <DialogContent preventOutsideClose className="max-h-[92dvh] overflow-y-auto sm:max-w-lg"
        onCloseAutoFocus={(event) => { if (trigger?.isConnected) { event.preventDefault(); trigger.focus(); } }}>
        <DialogHeader><DialogTitle>{title}</DialogTitle>
          <DialogDescription>{kind ? KIND_HELP[kind] : "Nothing can be requested for this date."}</DialogDescription>
        </DialogHeader>
        {!kind ? <>
          <p className="text-sm text-text-secondary">
            {!payload.policy ? "Requests open after Admin setup."
              : "Leave is for today or later, corrections and regularizations are for today or earlier, and a comp-off needs approved work on a holiday first."}
          </p>
          <DialogFooter><Button variant="outline" type="button" onClick={close}>Close</Button></DialogFooter>
        </> : <form onSubmit={(event) => void submit(event)} className="space-y-4">
          {kinds.length > 1 ? <div><Label htmlFor="request-kind">Request type</Label>
            <select id="request-kind" className={selectClass} value={kind} onChange={(event) => { setChosen(event.target.value as RequestKind); setError(""); }}>
              {kinds.map((value) => <option key={value} value={value}>{REQUEST_KIND_LABELS[value]}</option>)}
            </select></div> : null}
          {kind === "leave" ? <>
            <div><Label htmlFor="leave-type">Leave type</Label>
              <select id="leave-type" name="type" required className={selectClass} value={leaveType}
                aria-describedby="leave-type-help" onChange={(event) => setLeaveType(event.target.value)}>
                {groups.paid.length ? <optgroup label="Paid leave">
                  {groups.paid.map((type) => <option key={type.leave_type} value={type.leave_type}>{type.label}</option>)}
                </optgroup> : null}
                {groups.unpaid.length ? <optgroup label="LOP (unpaid)">
                  {groups.unpaid.map((type) => <option key={type.leave_type} value={type.leave_type}>{type.label} (LOP)</option>)}
                </optgroup> : null}
              </select>
              <p id="leave-type-help" className="mt-1 text-xs text-text-secondary">
                {unpaid ? "Loss of pay is unpaid leave: it uses no leave balance, still needs approval, and each day is deducted from your salary."
                  : balance ? `Paid leave. ${balance}.` : "Paid leave."}
              </p></div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div><Label htmlFor="leave-start">First day</Label><Input id="leave-start" name="start" type="date" required min={today} defaultValue={leaveStart} /></div>
              <div><Label htmlFor="leave-end">Last day</Label><Input id="leave-end" name="end" type="date" required min={today} defaultValue={leaveStart} /></div>
            </div>
            {sessionClock ? (
              <div><Label htmlFor="leave-session">Leave duration</Label>
                <select id="leave-session" name="leave_session" className={selectClass}>
                  <option value="">Full day</option>
                  <option value="morning">Morning half day</option>
                  <option value="afternoon">Afternoon half day</option>
                </select></div>
            ) : <div className="flex items-center gap-2"><input id="leave-half" name="half" type="checkbox" /><Label htmlFor="leave-half">Half day on one date</Label></div>}
          </> : kind === "correction" ? <>
            {dayField("correction-day", today)}
            <div><Label htmlFor="correction-in">Correct login time (IST)</Label><Input id="correction-in" name="check_in" type="datetime-local" required min={date ? `${date}T00:00` : undefined} /></div>
            <div><Label htmlFor="correction-out">Correct logout time (IST)</Label><Input id="correction-out" name="check_out" type="datetime-local" required min={date ? `${date}T00:00` : undefined} /></div>
          </> : kind === "comp_off" ? <>
            {date ? dayField("comp-off-day") : <div><Label htmlFor="comp-off-day">Holiday worked</Label>
              <select id="comp-off-day" name="day" required className={selectClass} value={workedDay} onChange={(event) => setWorkedDay(event.target.value)}>
                {compOffDays.map((day) => <option key={day} value={day}>{attendanceDate(day)}</option>)}
              </select></div>}
            <div><Label htmlFor="comp-off-end">Day off (optional)</Label>
              <Input key={workedDay} id="comp-off-end" name="end_day" type="date" min={addDays(workedDay, 1)} max={addDays(workedDay, COMP_OFF_WINDOW_DAYS)}
                aria-describedby="comp-off-end-help" />
              <p id="comp-off-end-help" className="mt-1 text-xs text-text-secondary">
                A scheduled working day within {COMP_OFF_WINDOW_DAYS} days after the holiday. Leave it empty to take the next working day.
              </p></div>
          </> : dayField("regularization-day", kind === "on_duty" ? undefined : today)}
          <div><Label htmlFor="attendance-reason">Reason</Label><Textarea id="attendance-reason" name="reason" maxLength={500} required /></div>
          {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}
          <DialogFooter>
            <Button variant="outline" disabled={busy} type="button" onClick={close}>Cancel</Button>
            <Button disabled={busy} type="submit">{busy ? "Submitting…" : "Submit request"}</Button>
          </DialogFooter>
        </form>}
      </DialogContent>
    </Dialog>
  );
}
