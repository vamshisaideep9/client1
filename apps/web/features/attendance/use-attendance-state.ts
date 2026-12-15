"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { getMyAttendance, type AttendanceMine } from "@/lib/attendance-api";
import { istDay } from "./attendance-display";
import { startAttendanceSync } from "./attendance-sync";

/**
 * The signed-in staff member's attendance (`/me`), shared by the Home "today"
 * card and the Attendance page. It re-reads on focus, on becoming visible and
 * every 30 s while visible (`startAttendanceSync`), so a login or logout on
 * another device shows here without a reload; and once more just after IST
 * midnight (or every 15 s while yesterday's login waits for the rollover).
 *
 * `refresh()` is for this screen's own actions: a failure replaces the view
 * with the error. A failed background read keeps the attendance already shown.
 */
export function useAttendanceState(month?: string) {
  const [payload, setPayload] = useState<AttendanceMine | null>(null);
  const [error, setError] = useState<{ status: number; message: string } | null>(null);
  const [tick, setTick] = useState(0);
  const background = useRef(false);
  const loaded = useRef(false);
  const refresh = useCallback(() => {
    background.current = false;
    setTick((value) => value + 1);
  }, []);
  const sync = useCallback(() => {
    background.current = true;
    setTick((value) => value + 1);
  }, []);

  useEffect(() => {
    const quiet = background.current && loaded.current;
    background.current = false;
    let current = true;
    void getMyAttendance(month).then((response) => {
      if (!current) return;
      if (response.ok) {
        loaded.current = true;
        setPayload(response.data);
        setError(null);
      } else if (!quiet) {
        setError({ status: response.status, message: response.error });
      }
    });
    return () => { current = false; };
  }, [month, tick]);

  // `sync` never changes, so one listener set and one interval live as long as the screen.
  useEffect(() => startAttendanceSync(sync), [sync]);

  useEffect(() => {
    if (!payload) return;
    const serverTime = new Date(payload.server_time);
    const today = istDay(serverTime);
    const midnight = Date.parse(`${today}T00:00:00+05:30`) + 86_400_000;
    const waitingForRollover = payload.days.some((day) => day.status === "checked_in" && day.day < today);
    const timer = window.setTimeout(sync, waitingForRollover ? 15_000 : midnight - serverTime.getTime() + 1000);
    return () => window.clearTimeout(timer);
  }, [payload, sync]);

  return { payload, error, refresh };
}
