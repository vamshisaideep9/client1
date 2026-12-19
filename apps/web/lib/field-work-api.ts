// Round 6 field-work chain: a Telecaller's request waits for their Team
// Manager's decision, then for an Officers' Team Manager to pick an officer.
// The API and PostgreSQL RLS decide who reads and acts on each request; these
// wrappers carry no authorization.

import type { components } from "@contracts/generated/schema";

import { apiRequest, type ApiResponse } from "@/lib/api/client";

type Schemas = components["schemas"];

export type FieldWorkQueue = Schemas["FieldWorkQueueResponse"];
export type FieldWorkRow = Schemas["FieldWorkRow"];
export type FieldWorkOfficer = Schemas["FieldWorkOfficerChoice"];
export type FieldWorkTimeline = Schemas["FieldWorkTimelineRead"];
type RejectBody = Schemas["FieldWorkRejectRequest"];
type AssignBody = Schemas["FieldWorkAssignRequest"];

export function getFieldWorkQueue(): Promise<ApiResponse<FieldWorkQueue>> {
  return apiRequest<FieldWorkQueue>("/api/v1/manager/field-work");
}

export function getFieldWorkRequest(taskId: string): Promise<ApiResponse<FieldWorkRow>> {
  return apiRequest<FieldWorkRow>(`/api/v1/manager/field-work/${encodeURIComponent(taskId)}`);
}

export function approveFieldWork(taskId: string): Promise<ApiResponse<FieldWorkRow>> {
  return apiRequest<FieldWorkRow>(`/api/v1/manager/field-work/${encodeURIComponent(taskId)}/approve`, {
    method: "POST",
  });
}

export function rejectFieldWork(taskId: string, reason: string): Promise<ApiResponse<FieldWorkRow>> {
  const body: RejectBody = { reason };
  return apiRequest<FieldWorkRow>(`/api/v1/manager/field-work/${encodeURIComponent(taskId)}/reject`, {
    method: "POST",
    body,
  });
}

export function assignFieldWork(taskId: string, officerId: string): Promise<ApiResponse<FieldWorkRow>> {
  const body: AssignBody = { officer_staff_profile_uuid: officerId };
  return apiRequest<FieldWorkRow>(`/api/v1/manager/field-work/${encodeURIComponent(taskId)}/assign`, {
    method: "POST",
    body,
  });
}
