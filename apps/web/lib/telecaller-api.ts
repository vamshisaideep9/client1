// Telecaller client — assigned-lead list/detail, status update, call log, home.
//
// Thin typed wrapper over /api/v1/telecaller via lib/api/client.ts, same pattern
// as lib/admin-api.ts. Wire shape (snake_case, generated) is surfaced as-is.

import type { components } from "@contracts/generated/schema";

import { apiRequest, type ApiResponse } from "@/lib/api/client";

type Schemas = components["schemas"];
export type TelecallerLead = Schemas["TelecallerLeadRead"];
export type TelecallerLeadDetail = Schemas["TelecallerLeadDetailRead"];
export type TelecallerLeadUpdate = Schemas["TelecallerLeadUpdate"];
export type LeadLifecycle = Schemas["LeadLifecycleRead"];
export type LeadStatusChoice = Schemas["LeadStatusChoice"];
export type LeadActivity = Schemas["LeadActivityRead"];
export type LeadActivityCreate = Schemas["LeadActivityCreate"];
export type TelecallerHome = Schemas["TelecallerHomeResponse"];
export type TelecallerLoanApplication = Schemas["TelecallerLoanApplicationRead"];
export type LoanTxn = Schemas["LoanTxnRead"];
export type LoanTxnCreate = Schemas["LoanTxnCreate"];
export type LoanApplicationProgressUpdate = Schemas["LoanApplicationProgressUpdate"];
export type Task = Schemas["TaskRead"];
export type TaskCreate = Schemas["TaskCreate"];
export type TelecallerPropertyDeal = Schemas["TelecallerPropertyDealRead"];
export type TelecallerPropertyDealDetail = Schemas["TelecallerPropertyDealDetailRead"];
export type DealStage = Schemas["DealStageRead"];
export type DealSiteVisit = Schemas["DealSiteVisitRead"];
export type DealTask = Schemas["DealTaskRead"];
export type PropertyDealCreate = Schemas["PropertyDealCreate"];
export type PropertyDealProgressUpdate = Schemas["PropertyDealProgressUpdate"];
export type LeadRequestSummary = Schemas["LeadRequestSummary"];
export type RequestRef = Schemas["RequestRef"];
export type RequestKind = RequestRef["kind"];
export type TelecallerFinancialEnquiry = Schemas["TelecallerFinancialEnquiryRead"];
export type TelecallerPropertyEnquiry = Schemas["TelecallerPropertyEnquiryRead"];
export type TelecallerSiteVisit = Schemas["TelecallerSiteVisitRead"];
export type TelecallerClientHistory = Schemas["TelecallerClientHistoryResponse"];
export type ClientHistoryLead = Schemas["ClientHistoryLead"];

export async function listTelecallerLeads(
  statusFilter?: string,
): Promise<ApiResponse<TelecallerLead[]>> {
  const query = statusFilter ? `?status_filter=${encodeURIComponent(statusFilter)}` : "";
  return apiRequest<TelecallerLead[]>(`/api/v1/telecaller/leads${query}`);
}

export async function getTelecallerLead(
  leadId: string,
): Promise<ApiResponse<TelecallerLeadDetail>> {
  return apiRequest<TelecallerLeadDetail>(`/api/v1/telecaller/leads/${leadId}`);
}

export async function updateTelecallerLead(
  leadId: string,
  payload: TelecallerLeadUpdate,
): Promise<ApiResponse<TelecallerLead>> {
  return apiRequest<TelecallerLead>(`/api/v1/telecaller/leads/${leadId}`, {
    method: "PATCH",
    body: payload,
  });
}

export async function logCallActivity(
  leadId: string,
  payload: LeadActivityCreate,
): Promise<ApiResponse<LeadActivity>> {
  return apiRequest<LeadActivity>(`/api/v1/telecaller/leads/${leadId}/activities`, {
    method: "POST",
    body: payload,
  });
}

export async function getTelecallerHome(): Promise<ApiResponse<TelecallerHome>> {
  return apiRequest<TelecallerHome>("/api/v1/telecaller/home");
}

export async function addLoanTxn(
  applicationId: string,
  payload: LoanTxnCreate,
): Promise<ApiResponse<LoanTxn>> {
  return apiRequest<LoanTxn>(`/api/v1/telecaller/loan-applications/${applicationId}/txn-history`, {
    method: "POST",
    body: payload,
  });
}

export async function updateLoanApplication(
  applicationId: string,
  payload: LoanApplicationProgressUpdate,
): Promise<ApiResponse<TelecallerLoanApplication>> {
  return apiRequest<TelecallerLoanApplication>(
    `/api/v1/telecaller/loan-applications/${applicationId}`,
    { method: "PATCH", body: payload },
  );
}

export async function raiseFieldTask(
  leadId: string,
  payload: TaskCreate,
): Promise<ApiResponse<Task>> {
  return apiRequest<Task>(`/api/v1/telecaller/leads/${leadId}/tasks`, {
    method: "POST",
    body: payload,
  });
}

export async function createPropertyDeal(
  leadId: string,
  payload: PropertyDealCreate,
): Promise<ApiResponse<TelecallerPropertyDeal>> {
  return apiRequest<TelecallerPropertyDeal>(`/api/v1/telecaller/leads/${leadId}/property-deals`, {
    method: "POST",
    body: payload,
  });
}

/** One deal from start to end (read-only; 404 when the lead is no longer yours). */
export async function getTelecallerPropertyDeal(
  dealId: string,
): Promise<ApiResponse<TelecallerPropertyDealDetail>> {
  return apiRequest<TelecallerPropertyDealDetail>(`/api/v1/telecaller/property-deals/${dealId}`);
}

export async function updatePropertyDealProgress(
  dealId: string,
  payload: PropertyDealProgressUpdate,
): Promise<ApiResponse<TelecallerPropertyDeal>> {
  return apiRequest<TelecallerPropertyDeal>(`/api/v1/telecaller/property-deals/${dealId}`, {
    method: "PATCH",
    body: payload,
  });
}

export async function getClientHistory(
  leadId: string,
): Promise<ApiResponse<TelecallerClientHistory>> {
  return apiRequest<TelecallerClientHistory>(
    `/api/v1/telecaller/leads/${leadId}/client-history`,
  );
}
