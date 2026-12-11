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

export function useTelecallerLeadDetail(leadId: string) {
  const { activeLine } = useLine();
  const { data: lead, status, error, errorStatus, retry } = useWorkspaceRead(
    () => getTelecallerLead(leadId), [activeLine, leadId],
  );

  async function updateStatus(payload: TelecallerLeadUpdate): Promise<ApiResponse<unknown>> {
    const res = await updateTelecallerLead(leadId, payload);
    if (res.ok) await retry();
    return res;
  }

  async function logCall(payload: LeadActivityCreate): Promise<ApiResponse<unknown>> {
    const res = await logCallActivity(leadId, payload);
    if (res.ok) await retry();
    return res;
  }

  async function addTxn(
    applicationId: string,
    payload: LoanTxnCreate,
  ): Promise<ApiResponse<unknown>> {
    const res = await addLoanTxn(applicationId, payload);
    if (res.ok) await retry();
    return res;
  }

  async function raiseTask(payload: TaskCreate): Promise<ApiResponse<unknown>> {
    const res = await raiseFieldTask(leadId, payload);
    if (res.ok) await retry();
    return res;
  }

  async function updateApp(
    applicationId: string,
    payload: LoanApplicationProgressUpdate,
  ): Promise<ApiResponse<unknown>> {
    const res = await updateLoanApplication(applicationId, payload);
    if (res.ok) await retry();
    return res;
  }

  async function createDeal(propertyId: string): Promise<ApiResponse<unknown>> {
    const res = await createPropertyDeal(leadId, { property_id: propertyId });
    if (res.ok) await retry();
    return res;
  }

  async function updateDeal(
    dealId: string,
    payload: PropertyDealProgressUpdate,
  ): Promise<ApiResponse<unknown>> {
    const res = await updatePropertyDealProgress(dealId, payload);
    if (res.ok) await retry();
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
