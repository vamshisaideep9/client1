"use client";

import { useLine } from "@/features/dashboard/line-provider";
import { listTelecallerLeads } from "@/lib/telecaller-api";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

export function useTelecallerLeads() {
  const { activeLine } = useLine();
  const { data, status, error, retry } = useWorkspaceRead(
    () => listTelecallerLeads(), [activeLine],
  );
  return { items: data ?? [], loading: status === "loading", error, reload: retry };
}
