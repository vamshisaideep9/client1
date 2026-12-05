"use client";

import * as React from "react";

import { DashboardPage, DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { listMyRelationshipManagers, type MyRelationshipManager } from "@/lib/client-relationships";

/**
 * The signed-in Client's Relationship Manager on the active department: name
 * and staff code only. Supplementary, so it renders nothing while loading,
 * when no Relationship Manager is assigned, or when the request fails. Placed
 * after the home content so its arrival never shifts the page.
 */
export function ClientRelationshipManagerCard({ line }: { line: MyRelationshipManager["business_line"] }) {
  const [managers, setManagers] = React.useState<MyRelationshipManager[]>();
  React.useEffect(() => {
    let live = true;
    void listMyRelationshipManagers().then((result) => {
      if (live && result.ok) setManagers(result.data);
    });
    return () => { live = false; };
  }, []);
  const manager = managers?.find((item) => item.business_line === line);
  if (!manager) return null;
  return <DashboardPage className="mt-5 sm:mt-6"><RelationshipManagerCard manager={manager} /></DashboardPage>;
}

export function RelationshipManagerCard({ manager }: { manager: MyRelationshipManager }) {
  return (
    <DashboardPanel
      id="client-relationship-manager"
      title="Your Relationship Manager"
      description="Your point of contact for this department"
    >
      <RelationshipManagerLine manager={manager} />
    </DashboardPanel>
  );
}

/** Name (or staff code) and staff code; never a phone number or email. */
export function RelationshipManagerLine({ manager }: { manager: MyRelationshipManager }) {
  return (
    <p className="text-sm">
      <span className="font-medium text-text-primary">{manager.name ?? manager.staff_code}</span>
      <span className="text-text-secondary"> · Staff code {manager.staff_code}</span>
    </p>
  );
}
