import type { ApiResponse } from "@/lib/api/client";
import type { AttendanceDay } from "@/lib/attendance-api";

/** Shown when Login or Logout is pressed outside the fixed 9:15 am–6:45 pm IST window. */
export const PUNCH_TIMEOUT_MESSAGE = "Timeout — attendance login opens at 9:15 am and logout closes at 6:45 pm IST.";

/** Before the window opens, inside it, or after it closes. */
export type PunchPhase = "before" | "open" | "after";

/** The window on the IST date `day`, as epoch milliseconds (the API enforces the same times). */
export function punchBoundaries(day: string) {
  return { opens: Date.parse(`${day}T09:15:00+05:30`), closes: Date.parse(`${day}T18:45:00+05:30`) };
}

export function punchPhase(day: string, now: number): PunchPhase {
  const { opens, closes } = punchBoundaries(day);
  return now < opens ? "before" : now < closes ? "open" : "after";
}

export type PunchOutcome =
  | { timeout: true }
  | { timeout: false; recorded: boolean; confirmed: boolean; message: string };

/**
 * A Login (`running` false) or Logout (`running` true) press. Outside the
 * window it times out here and nothing is sent; inside it, `send` records the
 * punch. `confirmed` is false for a refusal and for a shift the server had
 * already closed at midnight IST.
 */
export async function punchOutcome(
  phase: PunchPhase,
  running: boolean,
  send: (checkingIn: boolean) => Promise<ApiResponse<AttendanceDay>>,
): Promise<PunchOutcome> {
  if (phase !== "open") return { timeout: true };
  const response = await send(!running);
  if (!response.ok) return { timeout: false, recorded: false, confirmed: false, message: response.error };
  const expired = running && Boolean(response.data.system_check_out) && !response.data.check_out;
  return {
    timeout: false,
    recorded: true,
    confirmed: !expired,
    message: expired ? "Your previous shift closed at midnight IST without a logout."
      : running ? "Attendance logout recorded." : "Attendance login recorded.",
  };
}
