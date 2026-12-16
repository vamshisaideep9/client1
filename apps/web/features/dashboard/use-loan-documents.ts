"use client";

import * as React from "react";
import { useWorkspaceMediaRead } from "@/lib/use-workspace-media-read";
import { useWorkspaceRead } from "@/lib/use-workspace-read";

import {
  deleteLoanDocument,
  listOwnLoanDocuments,
  uploadLoanDocuments,
  type LoanDocType,
  type LoanDocument,
} from "@/lib/loan-documents";
import { mediaTargetApplications, resolveMediaTarget } from "@/lib/loan-application-rules";
import { validateLoanMediaFile } from "@/lib/loan-media";
import { getLoanApplications } from "@/lib/loans";

export function useLoanDocuments() {
  const docs = useWorkspaceMediaRead(listOwnLoanDocuments);
  const apps = useWorkspaceRead(getLoanApplications, []);
  const documents = docs.data ?? [];
  const applications = React.useMemo(() => apps.data ?? [], [apps.data]);
  // A Client can hold several open applications (one per loan type). New
  // media goes to the one they choose, defaulting to the newest.
  const uploadTargets = React.useMemo(() => mediaTargetApplications(applications), [applications]);
  const [selectedTargetId, setSelectedTargetId] = React.useState<string | null>(null);
  const uploadTarget = resolveMediaTarget(uploadTargets, selectedTargetId);
  const error = docs.error ?? apps.error;
  const status = error ? "error" : docs.status === "ready" && apps.status === "ready" ? "ready" : "loading";
  const retry = () => Promise.all([docs.retry(), apps.retry()]);
  const [uploading, setUploading] = React.useState(false);
  const [deletingId, setDeletingId] = React.useState<string | null>(null);

  async function uploadDocument(
    file: File,
    docType: LoanDocType,
  ): Promise<{ ok: true } | { ok: false; error: string }> {
    if (!uploadTarget) {
      return { ok: false, error: "No active application to attach this document to." };
    }
    const validationError = validateLoanMediaFile(file);
    if (validationError) return { ok: false, error: validationError };
    setUploading(true);
    try {
      const { failed } = await uploadLoanDocuments(uploadTarget.id, [{ docType, file }]);
      if (failed.length > 0) {
        return { ok: false, error: "Upload to storage failed. Please try again." };
      }
      retry();
      return { ok: true };
    } finally {
      setUploading(false);
    }
  }

  async function deleteDocument(
    document: LoanDocument,
  ): Promise<{ ok: true } | { ok: false; error: string }> {
    setDeletingId(document.id);
    try {
      const res = await deleteLoanDocument(document.loan_application_uuid, document.id);
      if (!res.ok) return { ok: false, error: res.error };
      retry();
      return { ok: true };
    } finally {
      setDeletingId(null);
    }
  }

  return {
    documents,
    applications,
    uploadTargets,
    uploadTarget,
    selectUploadTarget: setSelectedTargetId,
    status,
    error,
    retry,
    uploadDocument,
    uploading,
    deleteDocument,
    deletingId,
  };
}
