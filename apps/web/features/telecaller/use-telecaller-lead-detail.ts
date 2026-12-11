"use client";

import { useLine } from "@/features/dashboard/line-provider";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

import {
  addLoanTxn,
  createPropertyDeal,
  getTelecallerLead,
  logCallActivity,
  raiseFieldTask,
  updateLoanApplication,
  updatePropertyDealProgress,
  updateTelecallerLead,
  type LeadActivityCreate,
  type LoanApplicationProgressUpdate,
  type LoanTxnCreate,
  type PropertyDealProgressUpdate,
  type TaskCreate,
  type TelecallerLeadUpdate,
} from "@/lib/telecaller-api";
import type { ApiResponse } from "@/lib/api/client";

/**
 * Reload after a success, and after a 409: the lead may have been closed, or
 * a newer call or open application may now block the change (round 5), so
 * the page picks up the server's current lifecycle rules.
 */
function shouldReload(res: ApiResponse<unknown>): boolean {
  return res.ok || res.status === 409;
}

export function useTelecallerLeadDetail(leadId: string) {
  const { activeLine } = useLine();
  const { data: lead, status, error, errorStatus, retry } = useWorkspaceRead(
    () => getTelecallerLead(leadId), [activeLine, leadId],
  );

  async function updateStatus(payload: TelecallerLeadUpdate): Promise<ApiResponse<unknown>> {
    const res = await updateTelecallerLead(leadId, payload);
    if (shouldReload(res)) await retry();
    return res;
  }

  async function logCall(payload: LeadActivityCreate): Promise<ApiResponse<unknown>> {
    const res = await logCallActivity(leadId, payload);
    if (shouldReload(res)) await retry();
    return res;
  }

  async function addTxn(
    applicationId: string,
    payload: LoanTxnCreate,
  ): Promise<ApiResponse<unknown>> {
    const res = await addLoanTxn(applicationId, payload);
    if (shouldReload(res)) await retry();
    return res;
  }

  async function raiseTask(payload: TaskCreate): Promise<ApiResponse<unknown>> {
    const res = await raiseFieldTask(leadId, payload);
    if (shouldReload(res)) await retry();
    return res;
  }

  async function updateApp(
    applicationId: string,
    payload: LoanApplicationProgressUpdate,
  ): Promise<ApiResponse<unknown>> {
    const res = await updateLoanApplication(applicationId, payload);
    if (shouldReload(res)) await retry();
    return res;
  }

  async function createDeal(propertyId: string): Promise<ApiResponse<unknown>> {
    const res = await createPropertyDeal(leadId, { property_id: propertyId });
    if (shouldReload(res)) await retry();
    return res;
  }

  async function updateDeal(
    dealId: string,
    payload: PropertyDealProgressUpdate,
  ): Promise<ApiResponse<unknown>> {
    const res = await updatePropertyDealProgress(dealId, payload);
    if (shouldReload(res)) await retry();
    return res;
  }

  return {
    lead,
    status,
    error,
    errorStatus,
    retry,
    updateStatus,
    logCall,
    addTxn,
    raiseTask,
    updateApp,
    createDeal,
    updateDeal,
  };
}
