"use client";

import { useLine } from "@/features/dashboard/line-provider";
import { getAdminHome } from "@/lib/admin-api";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

export function useAdminHome() {
  const { activeLine } = useLine();
  const { data: home, status, error, errorStatus, retry } = useWorkspaceRead(
    () => getAdminHome(), [activeLine],
  );
  return { home, status, error, errorStatus, retry };
}
