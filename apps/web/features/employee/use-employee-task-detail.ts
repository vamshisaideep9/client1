"use client";

import { useLine } from "@/features/dashboard/line-provider";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

import type { ApiResponse } from "@/lib/api/client";
import {
  getEmployeeTask,
  updateEmployeeTask,
  type EmployeeTaskUpdate,
} from "@/lib/employee-api";

export function useEmployeeTaskDetail(taskId: string) {
  const { activeLine } = useLine();
  const { data: task, status, error, errorStatus, retry } = useWorkspaceRead(
    () => getEmployeeTask(taskId), [activeLine, taskId],
  );

  async function updateTask(payload: EmployeeTaskUpdate): Promise<ApiResponse<unknown>> {
    const res = await updateEmployeeTask(taskId, payload);
    if (res.ok) await retry();
    return res;
  }

  return { task, status, error, errorStatus, retry, updateTask };
}
