import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

// The provider uses the automatic JSX runtime; this config compiles JSX classically.
vi.stubGlobal("React", React);

const pathname = vi.hoisted(() => ({ current: "/" }));
const providerProps = vi.hoisted(() => ({ calls: [] as Record<string, unknown>[] }));

vi.mock("next/navigation", () => ({ usePathname: () => pathname.current }));
vi.mock("next-themes", () => ({
  ThemeProvider: ({ children, ...props }: { children: React.ReactNode } & Record<string, unknown>) => {
    providerProps.calls.push(props);
    return <>{children}</>;
  },
  useTheme: () => ({ resolvedTheme: undefined }),
}));

import { ThemeProvider } from "@/components/theme-provider";

function render(path: string) {
  pathname.current = path;
  providerProps.calls = [];
  renderToStaticMarkup(<ThemeProvider><p>page</p></ThemeProvider>);
  return providerProps.calls;
}

describe("ThemeProvider", () => {
  beforeEach(() => {
    providerProps.calls = [];
  });

  // A forced theme read from the browser differs between the server render and
  // hydration. That change reaches every streamed boundary below the provider,
  // and React then client-renders a page still waiting to be revealed, which
  // duplicates its ids. The provider must depend only on the route.
  it.each(["/", "/loans/personal-loan", "/calculators/emi", "/login"])(
    "keeps %s on the operating-system scope without forcing a theme",
    (path) => {
      const [props] = render(path);
      expect(props).toMatchObject({
        defaultTheme: "system",
        enableSystem: true,
        storageKey: "dhanadhara:system-theme",
      });
      expect(props).not.toHaveProperty("forcedTheme");
    },
  );

  it.each(["/dashboard", "/dashboard/settings"])("keeps %s on the saved dashboard choice", (path) => {
    const [props] = render(path);
    expect(props).toMatchObject({ defaultTheme: "system", storageKey: "dhanadhara:dashboard-theme" });
    expect(props).not.toHaveProperty("forcedTheme");
  });
});
