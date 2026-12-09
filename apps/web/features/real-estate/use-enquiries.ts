"use client";

import { getEnquiries } from "@/lib/enquiries";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

export function useEnquiries() {
  const { data, status, error, errorStatus, retry } = useWorkspaceRead(getEnquiries, []);
  return { enquiries: data ?? [], status, error, errorStatus, retry };
}
