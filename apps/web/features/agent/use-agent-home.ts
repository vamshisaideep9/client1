"use client";

import { useLine } from "@/features/dashboard/line-provider";
import { getAgentHome } from "@/lib/agent-api";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

export function useAgentHome() {
  const { activeLine } = useLine();
  const { data: home, status, error, errorStatus, retry } = useWorkspaceRead(
    () => getAgentHome(), [activeLine],
  );
  return { home, status, error, errorStatus, retry };
}
