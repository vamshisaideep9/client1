import type { components } from "@contracts/generated/schema";

import { apiRequest, type ApiResponse } from "@/lib/api/client";

type Schemas = components["schemas"];
export type AdminUser = Schemas["AdminUserRead"];

export type StaffOverview = Schemas["StaffOverview"];

/**
 * One staff member's read-only overview (round 6). Every read is audited, so
 * callers fetch it once per page view rather than polling.
 */
export async function getStaffOverview(staffId: string): Promise<ApiResponse<StaffOverview>> {
  return apiRequest<StaffOverview>(`/api/v1/admin/staff/${encodeURIComponent(staffId)}/overview`);
}

export async function setStaffLoanSpecialty(id: string, body: Schemas["StaffSpecialtyUpdateRequest"]) {
  return apiRequest<Schemas["RoleProfileRead"][]>(`/api/v1/admin/users/${id}/loan-specialty`, { method: "PATCH", body });
}

export type AdminUserQuery = {
  limit?: number;
  offset?: number;
  search?: string;
  status?: "active" | "suspended" | "pending_password_reset" | "soft_deleted";
  role?: "admin" | "sub_admin" | "telecaller" | "employee" | "agent" | "client";
  businessLine?: "loans" | "real_estate";
  /** `YYYY-MM-DD`, widened to the full day server-side by the `<` upper bound. */
  createdFrom?: string;
  createdTo?: string;
  neverLoggedIn?: boolean;
  /** Only accounts with a staff profile (the Teams page's All staff view). */
  staffOnly?: boolean;
  /** A staff profile's department; a dual-line profile matches either. */
  department?: "loans" | "real_estate";
  /** A staff profile's product specialty (a loan type id). */
  productId?: string;
  /** Members of a live team this Sub Admin (staff profile id) manages. */
  teamManager?: string;
};

/**
 * Every filter is applied server-side. Filtering the fetched page in the browser
 * — which is what this surface used to do — hides a match that happens to live
 * on another page.
 */
export async function getOperationalUsers(
  query: AdminUserQuery = {},
): Promise<ApiResponse<Schemas["AdminUserListResponse"]>> {
  const params = new URLSearchParams({
    limit: String(query.limit ?? 25),
    offset: String(query.offset ?? 0),
  });
  if (query.search) params.set("search", query.search);
  if (query.status) params.set("status", query.status);
  if (query.role) params.set("role", query.role);
  if (query.businessLine) params.set("business_line", query.businessLine);
  if (query.createdFrom) params.set("created_from", `${query.createdFrom}T00:00:00Z`);
  // Exclusive upper bound, so the whole of the chosen day is included.
  if (query.createdTo) params.set("created_to", `${query.createdTo}T23:59:59Z`);
  if (query.neverLoggedIn !== undefined) params.set("never_logged_in", String(query.neverLoggedIn));
  if (query.staffOnly) params.set("staff_only", "true");
  if (query.department) params.set("department", query.department);
  if (query.productId) params.set("product_id", query.productId);
  if (query.teamManager) params.set("team_manager", query.teamManager);
  return apiRequest<Schemas["AdminUserListResponse"]>(`/api/v1/admin/users?${params}`);
}

export async function setOperationalUserStatus(
  id: string,
  body: Schemas["AdminUserStatusUpdateRequest"],
): Promise<ApiResponse<AdminUser>> {
  return apiRequest<AdminUser>(`/api/v1/admin/users/${id}/status`, { method: "PATCH", body });
}
