import type { components } from "@contracts/generated/schema";

import { apiRequest } from "@/lib/api/client";

type Schemas = components["schemas"];

export type RelationshipClient = Schemas["RelationshipClient"];
export type RelationshipClientList = Schemas["RelationshipClientList"];
export type RelationshipClientRecord = Schemas["RelationshipClientRecord"];
export type RelationshipClientRecords = Schemas["RelationshipClientRecords"];
export type RelationshipClientNote = Schemas["RelationshipActivity"];
export type ClientRelationshipManager = Schemas["ClientRelationshipManagerName"];
export type ClientRelationshipManagerRead = Schemas["ClientRelationshipManagerRead"];
export type ClientRelationshipManagerOption = Schemas["ClientRelationshipManagerOption"];
export type ClientRelationshipManagerOptions = Schemas["ClientRelationshipManagerOptions"];
export type MyRelationshipManager = Schemas["MyRelationshipManager"];

export const RELATIONSHIP_CLIENT_PAGE_SIZE = 25;

export const RECORD_KIND_LABELS: Record<RelationshipClientRecord["kind"], string> = {
  lead: "Lead",
  loan_application: "Loan application",
  property_deal: "Property deal",
  service_enquiry: "Card or insurance enquiry",
  property_enquiry: "Property enquiry",
  referral: "Referral",
};

/** "under_review" -> "Under review". Statuses come from several record kinds. */
export function recordStatusText(status: string | null | undefined): string {
  if (!status) return "-";
  const words = status.replaceAll("_", " ").trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : "-";
}

/** Leads, applications, deals and enquiries, as one short line. */
export function clientRecordSummary(client: RelationshipClient): string {
  const parts = [
    [client.lead_count, "lead", "leads"],
    [client.application_count, "application", "applications"],
    [client.deal_count, "deal", "deals"],
    [client.enquiry_count, "enquiry", "enquiries"],
  ] as const;
  const shown = parts
    .filter(([count]) => count > 0)
    .map(([count, one, many]) => `${count} ${count === 1 ? one : many}`);
  return shown.length ? shown.join(" · ") : "No records yet";
}

/** The calling Relationship Manager's Clients, newest activity first. */
export function listRelationshipClients({
  search,
  offset = 0,
  limit = RELATIONSHIP_CLIENT_PAGE_SIZE,
}: { search?: string; offset?: number; limit?: number } = {}) {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (search?.trim()) query.set("search", search.trim());
  return apiRequest<RelationshipClientList>(`/api/v1/relationships/clients?${query}`);
}

export function getRelationshipClientRecords(clientProfileId: string) {
  return apiRequest<RelationshipClientRecords>(
    `/api/v1/relationships/clients/${encodeURIComponent(clientProfileId)}/records`,
  );
}

export function listRelationshipClientNotes(clientProfileId: string) {
  return apiRequest<RelationshipClientNote[]>(
    `/api/v1/relationships/clients/${encodeURIComponent(clientProfileId)}/activity`,
  );
}

export function addRelationshipClientNote(clientProfileId: string, body: Schemas["RelationshipActivityInput"]) {
  return apiRequest<RelationshipClientNote>(
    `/api/v1/relationships/clients/${encodeURIComponent(clientProfileId)}/notes`,
    { method: "POST", body },
  );
}

/** A client profile's Relationship Manager and the eligible ones (Main Admin). */
export function getClientRelationshipManagerOptions(clientProfileId: string) {
  return apiRequest<ClientRelationshipManagerOptions>(
    `/api/v1/admin/clients/${encodeURIComponent(clientProfileId)}/relationship-manager`,
  );
}

/** Give a client profile one Relationship Manager, or none (null). Main Admin only. */
export function setClientRelationshipManager(clientProfileId: string, subAdminProfileId: string | null) {
  return apiRequest<ClientRelationshipManagerRead>(
    `/api/v1/admin/clients/${encodeURIComponent(clientProfileId)}/relationship-manager`,
    { method: "PUT", body: { sub_admin_profile_id: subAdminProfileId } },
  );
}

/** The signed-in Client's Relationship Manager per department (name and staff code). */
export function listMyRelationshipManagers() {
  return apiRequest<MyRelationshipManager[]>("/api/v1/client/relationship-managers");
}
