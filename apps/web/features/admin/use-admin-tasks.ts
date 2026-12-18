"use client";

import { listAdminTasks } from "@/lib/admin-api";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

export function useAdminTasksQueue() {
  const { data, status, error, retry } = useWorkspaceRead(listAdminTasks, []);
  return { tasks: data ?? [], loading: status === "loading", error, reload: retry };
}
