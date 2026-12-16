"use client";

import { useLine } from "@/features/dashboard/line-provider";
import { listAgentLeads } from "@/lib/agent-api";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

export function useAgentLeads() {
  const { activeLine } = useLine();
  const { data, status, error, retry } = useWorkspaceRead(
    () => listAgentLeads(), [activeLine],
  );
  return { items: data ?? [], loading: status === "loading", error, reload: retry };
}
