"use client";

import { ThemeProvider as NextThemesProvider, useTheme } from "next-themes";
import { usePathname } from "next/navigation";
import { useEffect, type ReactNode } from "react";

function BrowserThemeColor() {
  const { resolvedTheme } = useTheme();
  useEffect(() => {
    const meta = document.querySelector('meta[name="theme-color"]');
    meta?.setAttribute("content", resolvedTheme === "dark" ? "#0D1626" : "#F0F7FC");
  }, [resolvedTheme]);
  return null;
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const dashboard = pathname === "/dashboard" || pathname?.startsWith("/dashboard/");
  // Separate scopes prevent a saved dashboard choice from changing public/auth
  // pages. Remount only when crossing scopes so next-themes restores the right
  // preference. The old site-wide preference intentionally does not carry over.
  //
  // Public and auth pages follow the operating system. Only dashboard Settings
  // calls setTheme, so the "system" scope's key is never written and
  // next-themes keeps that scope on its "system" default, including live OS
  // changes. Do not force the theme from a client-only snapshot here: its
  // server value differs, so the context changes straight after hydration.
  // React then discards a streamed page that is still waiting to be revealed
  // and renders it again on the client, leaving two copies of every id until
  // the reveal runs (the home page's duplicate #loans-heading).
  const scope = dashboard ? "dashboard" : "system";
  return (
    <NextThemesProvider key={scope} attribute="class" defaultTheme="system" enableSystem
      storageKey={`dhanadhara:${scope}-theme`} disableTransitionOnChange>
      <BrowserThemeColor />{children}
    </NextThemesProvider>
  );
}
