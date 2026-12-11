"use client";

import { useLine } from "@/features/dashboard/line-provider";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

import {
  getAgentLead,
  resubmitAgentLead,
  updateAgentLead,
  type AgentLead,
  type AgentLeadUpdate,
} from "@/lib/agent-api";
import type { ApiResponse } from "@/lib/api/client";

export function useAgentLeadDetail(leadId: string) {
  const { activeLine } = useLine();
  const { data: lead, status, error, errorStatus, retry } = useWorkspaceRead(
    () => getAgentLead(leadId), [activeLine, leadId],
  );

  async function update(payload: AgentLeadUpdate): Promise<ApiResponse<unknown>> {
    const res = await updateAgentLead(leadId, payload);
    if (res.ok) await retry();
    return res;
  }

  async function resubmit(): Promise<ApiResponse<AgentLead>> {
    const res = await resubmitAgentLead(leadId);
    if (res.ok) await retry();
    return res;
  }

  return { lead, status, error, errorStatus, retry, update, resubmit };
}
