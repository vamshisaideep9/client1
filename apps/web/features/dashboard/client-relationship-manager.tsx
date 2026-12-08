"use client";

import * as React from "react";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

import { DashboardPage, DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { listMyRelationshipManagers, type MyRelationshipManager } from "@/lib/client-relationships";

/**
 * The signed-in Client's Relationship Manager on the active department: name
 * and staff code only. Supplementary, so it renders nothing while loading,
 * when no Relationship Manager is assigned, or when the request fails. Placed
 * after the home content so its arrival never shifts the page.
 */
export function ClientRelationshipManagerCard({ line }: { line: MyRelationshipManager["business_line"] }) {
  const { data: managers } = useWorkspaceRead(listMyRelationshipManagers, [line]);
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
