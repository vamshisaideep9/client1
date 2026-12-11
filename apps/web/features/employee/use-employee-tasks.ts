"use client";

import { useLine } from "@/features/dashboard/line-provider";
import { listEmployeeTasks } from "@/lib/employee-api";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

export function useEmployeeTasks(statusFilter?: string, taskTypeFilter?: string) {
  const { activeLine } = useLine();
  const { data, status, error, retry } = useWorkspaceRead(
    () => listEmployeeTasks(statusFilter, taskTypeFilter), [activeLine, statusFilter, taskTypeFilter],
  );
  return { items: data ?? [], loading: status === "loading", error, reload: retry };
}
