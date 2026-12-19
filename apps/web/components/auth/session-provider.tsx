"use client";

import * as React from "react";

import { registerTokenGetter, registerTokenRefresher } from "@/lib/api/client";
import {
  isRefreshRejected,
  refresh as refreshSession,
  sessionSubject,
  type AuthTokens,
  type StaffBusinessLine,
  type StaffFeature,
  type UserRole,
} from "@/lib/auth";
import { rememberBookmarkedIds } from "@/lib/bookmark-cache";
import { rememberOwnReferralCode } from "@/lib/referral-share";
import { getMyReferral } from "@/lib/referrals-api";

// The access token lives in memory only (never localStorage) so an XSS payload
// can't read it. A hard reload loses it, then re-hydrates from the httponly
// refresh cookie via POST /auth/refresh on mount.

// A readable, non-sensitive hint that a session MIGHT exist. The real session is
// the httponly refresh cookie, which JS cannot see, so without this the provider
// would probe /auth/refresh on every mount — including on /register and /login
// where no one has logged in yet, producing a harmless but noisy 401 in the
// console. Set on login, cleared on logout or a failed re-hydrate. It only gates
// whether we bother probing; it is never trusted as proof of auth.
const SESSION_HINT_KEY = "auth.session_hint";

// Both comparison stores hydrate from shared browser keys when AppGuard opens.
// Discard unowned legacy lists before either provider can read them.
const COMPARE_OWNER_KEY = "dashboard:compare:owner";

function setComparisonOwner(subject: string | null): void {
  try {
    const storage = window.localStorage;
    if (subject && storage.getItem(COMPARE_OWNER_KEY) === subject) return;
    storage.removeItem("dashboard:loans:compare");
    storage.removeItem("dashboard:loans:compare:v2");
    storage.removeItem("dashboard:re:compare");
    if (subject) storage.setItem(COMPARE_OWNER_KEY, subject);
    else storage.removeItem(COMPARE_OWNER_KEY);
  } catch {
    // Unavailable browser storage must not prevent sign-in or sign-out.
  }
}

// Cookie mirror of the localStorage hint above, readable by middleware.ts
// (localStorage isn't visible at the edge). Same non-authoritative trust
// level: it only gates whether middleware bothers letting a request through
// to AppGuard, which remains the real client-side check; it never grants
// access on its own. Max-Age is set well past REFRESH_TOKEN_EXPIRE_DAYS (30,
// apps/api/app/core/config.py) — a cookie that outlives the session just
// falls through to AppGuard same as today, but one that expires first would
// wrongly edge-redirect a still-valid session before AppGuard gets a chance
// to check it (also re-synced on every AuthProvider mount, see below).
const SESSION_HINT_COOKIE = "session_hint";

function shouldProbeSession(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(SESSION_HINT_KEY) === "1";
  } catch {
    // Storage blocked (private mode) — we can't track the hint, so fall back to
    // the original always-probe behaviour rather than silently dropping sessions.
    return true;
  }
}

// CS-025: a readable routing hint that this account still owes the "Add your
// email" step, so middleware can send /dashboard straight to /add-email. Same
// non-authoritative trust as session_hint: the API refuses every business
// endpoint for such an account regardless of this cookie.
const EMAIL_REQUIRED_COOKIE = "email_required";

export function setEmailRequiredHint(on: boolean): void {
  if (typeof document === "undefined") return;
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = on
    ? `${EMAIL_REQUIRED_COOKIE}=1; Path=/; Max-Age=${60 * 60 * 24}; SameSite=Lax${secure}`
    : `${EMAIL_REQUIRED_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax${secure}`;
}

function setSessionHintCookie(on: boolean): void {
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = on
    ? `${SESSION_HINT_COOKIE}=1; Path=/; Max-Age=${60 * 60 * 24 * 90}; SameSite=Lax${secure}`
    : `${SESSION_HINT_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax${secure}`;
}

function setSessionHint(on: boolean): void {
  if (typeof window === "undefined") return;
  try {
    if (on) window.localStorage.setItem(SESSION_HINT_KEY, "1");
    else window.localStorage.removeItem(SESSION_HINT_KEY);
  } catch {
    /* storage unavailable — shouldProbeSession() fails open to probing */
  }
  setSessionHintCookie(on);
}

type Session = {
  accessToken: string;
  role: UserRole;
  phoneVerified: boolean;
  emailVerified: boolean;
  emailRequired: boolean;
  businessLine: StaffBusinessLine | null;
  staffFeatures: StaffFeature[];
};

type AuthContextValue = {
  session: Session | null;
  isAuthenticated: boolean;
  // True while the initial refresh-on-mount is in flight; route guards wait on
  // this so they don't bounce a user who is actually logged in.
  isLoading: boolean;
  setSession: (tokens: AuthTokens) => void;
  // CS-025: the email step was just completed (or found owed) in this tab.
  setEmailRequired: (required: boolean) => void;
  clear: () => void;
};

const AuthContext = React.createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSessionState] = React.useState<Session | null>(null);
  const [isLoading, setIsLoading] = React.useState(true);
  const [accountVersion, resetWorkspace] = React.useReducer((n: number) => n + 1, 0);

  // Ref mirror so the token getter always reads the latest token without being
  // re-registered on every session change.
  const sessionRef = React.useRef<Session | null>(null);
  sessionRef.current = session;

  // Register the getter during render (not in an effect): child effects run
  // before parent effects, so an effect-based registration could leave a child's
  // first authed call reading a null token.
  const getterRegistered = React.useRef(false);
  if (!getterRegistered.current) {
    getterRegistered.current = true;
    registerTokenGetter(() => sessionRef.current?.accessToken ?? null);
  }

  const setSession = React.useCallback((tokens: AuthTokens) => {
    const subject = sessionSubject(tokens.accessToken);
    setComparisonOwner(subject);
    // Remount only on an in-place account switch. Registration continues in
    // the same form after the first sign-in, and token rotations keep drafts.
    if (sessionRef.current && sessionSubject(sessionRef.current.accessToken) !== subject) {
      resetWorkspace();
    }
    setSessionState({
      accessToken: tokens.accessToken,
      role: tokens.role,
      phoneVerified: tokens.phoneVerified,
      emailVerified: tokens.emailVerified,
      emailRequired: tokens.emailRequired,
      businessLine: tokens.businessLine,
      staffFeatures: tokens.staffFeatures,
    });
    setSessionHint(true);
    setEmailRequiredHint(tokens.emailRequired);
  }, []);

  const setEmailRequired = React.useCallback((required: boolean) => {
    setSessionState((current) =>
      current
        ? { ...current, emailRequired: required, emailVerified: current.emailVerified || !required }
        : current,
    );
    setEmailRequiredHint(required);
  }, []);

  const clear = React.useCallback(() => {
    setComparisonOwner(null);
    setSessionState(null);
    setSessionHint(false);
    setEmailRequiredHint(false);
    rememberBookmarkedIds(null);
    rememberOwnReferralCode(null);
  }, []);

  // Drop the old tab's in-memory lists without clearing the new tab's session.
  React.useEffect(() => {
    function onStorage(event: StorageEvent) {
      if (event.key !== COMPARE_OWNER_KEY && event.key !== null) return;
      const current = sessionRef.current;
      if (current && (!event.newValue || event.newValue !== sessionSubject(current.accessToken))) {
        setSessionState(null);
      }
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  // Cache a signed-in client's own referral code so public share buttons
  // (which render outside this provider) can add ?ref= to loan and property
  // links. Runs once per signed-in role, not on every token rotation.
  const sessionRole = session?.role ?? null;
  React.useEffect(() => {
    if (sessionRole !== "client") {
      if (sessionRole !== null) rememberOwnReferralCode(null);
      return;
    }
    let active = true;
    void getMyReferral().then((res) => {
      if (!active) return;
      rememberOwnReferralCode(res.ok && res.data.eligible ? res.data.code : null);
    });
    return () => {
      active = false;
    };
  }, [sessionRole]);

  // Register the 401 refresher (once). When any authed call 401s, the client
  // wrapper calls this to rotate the token via the refresh cookie and retries.
  // Hitting /auth/refresh is excluded from auto-refresh, so no recursion.
  const refresherRegistered = React.useRef(false);
  if (!refresherRegistered.current) {
    refresherRegistered.current = true;
    registerTokenRefresher(async () => {
      const result = await refreshSession();
      if (result.ok) {
        setSession(result.data);
        return result.data.accessToken;
      }
      // Sign out locally only when the server refused the session. A blip
      // (offline, timeout, 5xx) leaves the session in place: the request
      // that triggered this still fails with its own error, the next call
      // tries the refresh again, and the page — with any open form — stays
      // mounted instead of being replaced by the sign-in redirect.
      if (isRefreshRejected(result.status)) clear();
      return null;
    });
  }

  // Backfill the session_hint cookie from the (possibly older, indefinitely-
  // lived) localStorage hint on every mount, not only at setSession/clear.
  // Without this, a user who logged in before middleware.ts shipped has the
  // localStorage hint but no cookie yet, so the edge middleware would redirect
  // their first post-deploy /dashboard visit to /login before AppGuard ever
  // runs its real check — a spurious mass logout on deploy.
  // No ref guard needed: setSessionHintCookie is idempotent, safe to re-run
  // on strict-mode's double mount.
  React.useEffect(() => {
    setSessionHintCookie(shouldProbeSession());
  }, []);

  // Re-hydrate from the httponly refresh cookie once on first mount. The ref
  // guard (not just the `active` flag) stops React strict-mode's double mount
  // from firing two concurrent /auth/refresh calls with the same cookie, which
  // could rotate-then-reject and revoke the fresh session.
  const didHydrate = React.useRef(false);
  React.useEffect(() => {
    if (didHydrate.current) return;
    didHydrate.current = true;
    // No prior login on this device → no refresh cookie to restore. Skip the probe
    // (and its cosmetic 401) entirely; the user is simply not authenticated.
    if (!shouldProbeSession()) {
      setIsLoading(false);
      return;
    }
    void (async () => {
      const result = await refreshSession();
      if (result.ok) setSession(result.data);
      // Do NOT clear the hint on failure here: refreshSession() can't tell a real
      // auth rejection from a transient network/5xx blip, and clearing on a blip
      // would skip the probe on every later reload — a still-valid cookie would
      // then never re-hydrate (sticky logout). A genuinely dead session is cleared
      // by the 401 refresher (clear()) during normal authed use; the cost of a
      // stale hint is at most one cosmetic 401 per reload.
      setIsLoading(false);
    })();
  }, [setSession]);

  const value = React.useMemo<AuthContextValue>(
    () => ({
      session,
      isAuthenticated: session !== null,
      isLoading,
      setSession,
      setEmailRequired,
      clear,
    }),
    [session, isLoading, setSession, setEmailRequired, clear],
  );

  return <AuthContext.Provider key={accountVersion} value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = React.useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return ctx;
}
