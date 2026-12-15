"use client";

import * as React from "react";
import { usePathname } from "next/navigation";
import { Menu } from "lucide-react";
import { Logo } from "@/components/logo";

import { useAuth } from "@/components/auth/session-provider";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { LoanCompareProvider } from "@/features/loans/loan-offers-store";
import { RealEstateProvider } from "@/features/real-estate/store";
import { useMediaQuery } from "@/lib/use-media-query";
import { cn } from "@/lib/utils";

import { AppSidebar } from "./app-sidebar";
import { AssignmentToaster } from "./assignment-toaster";
import { DashboardRouteGuard } from "./dashboard-route-guard";
import { LineProvider } from "./line-provider";
import { LineSwitcher } from "./line-switcher";
import { MeProvider } from "./me-provider";
import { NotificationBell } from "./notification-bell";
import { NotificationsProvider } from "./notifications-provider";
import { ProfileMenu } from "./profile-menu";
import {
  isDesktopSidebarExpanded,
  readStoredSidebarPreference,
  storeSidebarPreference,
} from "./shell-state";

// Authenticated dashboard shell: every role gets a collapsible desktop rail.
// Clients start collapsed each session (not remembered across reloads);
// operational roles start expanded and remember their choice on this device.
// Payments opens with its own collapsed rail. The mobile drawer remains available.
export function AppShell({ children }: { children: React.ReactNode }) {
  const { session } = useAuth();
  const payments = usePathname() === "/dashboard/payment-runs";
  const [paymentRail, setPaymentRail] = React.useState(false);
  React.useEffect(() => {
    if (!payments) setPaymentRail(false);
  }, [payments]);
  const role = session?.role;
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const mobileTriggerRef = React.useRef<HTMLButtonElement>(null);
  // The session (and so `role`) only exists after the client refresh, so the
  // server and first client render agree (collapsed) and the stored choice is
  // read in render once the role is known — no expanded-then-collapsed flash.
  const [toggledPreference, setRailPreference] = React.useState<boolean | null>(null);
  const storedPreference = React.useMemo(() => readStoredSidebarPreference(role), [role]);
  // Tablets (md up to lg, e.g. iPad portrait) keep the rail visible instead of
  // the menu button, but always as the collapsed icon rail so the content keeps
  // its width; the expand toggle only applies from lg up.
  const wideEnoughToExpand = useMediaQuery("(min-width: 64rem)");
  const desktopSidebarExpanded =
    wideEnoughToExpand &&
    (payments
      ? paymentRail
      : isDesktopSidebarExpanded(role, toggledPreference ?? storedPreference));

  const toggleRail = React.useCallback(() => {
    const next = !desktopSidebarExpanded;
    if (payments) {
      setPaymentRail(next);
      return;
    }
    setRailPreference(next);
    storeSidebarPreference(role, next);
  }, [desktopSidebarExpanded, payments, role]);

  const NavigationBar = payments ? "div" : "header";
  return (
    <MeProvider>
      <LineProvider>
        <RealEstateProvider>
          <LoanCompareProvider>
            <NotificationsProvider>
              <AssignmentToaster />
              <div
                className={cn(
                  "font-geist min-h-dvh bg-background transition-[grid-template-columns] duration-200 ease-out motion-reduce:transition-none md:grid md:grid-cols-[6rem_minmax(0,1fr)]",
                  desktopSidebarExpanded && "lg:grid-cols-[15.5rem_minmax(0,1fr)]",
                )}
              >
                <a
                  href="#dashboard-main-content"
                  className="fixed left-4 top-4 z-[60] -translate-y-24 rounded-md bg-brand-navy px-4 py-2 text-sm font-semibold text-white shadow-lg transition-transform duration-150 ease-out focus:translate-y-0 focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 motion-reduce:transition-none"
                >
                  Skip to main content
                </a>
                {/* The grid stretches the rail with the page; only its navigation
                  stays in the viewport. Width and content offset share one track. */}
                <aside className="relative z-30 hidden min-w-0 bg-dash-rail md:block">
                  <div className="sticky top-0 h-dvh min-h-0">
                    <AppSidebar
                      expanded={desktopSidebarExpanded}
                      onToggle={session && wideEnoughToExpand ? toggleRail : undefined}
                    />
                  </div>
                </aside>

                {/* Mobile drawer */}
                <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
                  <SheetContent
                    side="left"
                    className="font-geist h-dvh w-64 border-dash-border bg-dash-rail p-0 text-dash-foreground"
                    closeButtonClassName="z-10 text-dash-foreground hover:bg-dash-rail-hover focus-visible:ring-ring"
                    onCloseAutoFocus={(event) => {
                      event.preventDefault();
                      mobileTriggerRef.current?.focus();
                    }}
                  >
                    <SheetTitle className="sr-only">Workspace</SheetTitle>
                    <AppSidebar
                      showLabels
                      reserveCloseSpace
                      onNavigate={() => setMobileOpen(false)}
                    />
                  </SheetContent>
                </Sheet>

                <div className="min-w-0">
                  {/* Top bar */}
                  <NavigationBar
                    className={
                      payments
                        ? "px-2 pt-1 md:hidden print:hidden"
                        : "sticky top-0 z-20 flex min-h-16 items-center gap-0.5 border-b border-border bg-background px-2 sm:gap-3 sm:px-4 lg:px-6"
                    }
                  >
                    <button
                      ref={mobileTriggerRef}
                      type="button"
                      aria-label="Open menu"
                      onClick={() => setMobileOpen(true)}
                      className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-brand-heading transition-[background-color,color,transform] duration-150 ease-out hover:bg-brand-cta-tint active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring motion-reduce:transition-none motion-reduce:active:scale-100 md:hidden"
                    >
                      <Menu className="h-5 w-5" />
                    </button>
                    {!payments && (
                      <>
                        <Logo
                          variant="symbol"
                          tone="navy"
                          href="/dashboard"
                          className="h-11 w-8 md:hidden"
                          sizes="32px"
                        />
                        <div className="flex-1" />
                        <NotificationBell />
                        <LineSwitcher />
                        <ProfileMenu />
                      </>
                    )}
                  </NavigationBar>

                  <main
                    id="dashboard-main-content"
                    tabIndex={-1}
                    className="min-w-0 w-full py-5 sm:py-8"
                  >
                    <DashboardRouteGuard>{children}</DashboardRouteGuard>
                  </main>
                </div>
              </div>
            </NotificationsProvider>
          </LoanCompareProvider>
        </RealEstateProvider>
      </LineProvider>
    </MeProvider>
  );
}
