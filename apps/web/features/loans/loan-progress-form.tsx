"use client";

// Shared status/deal-terms control for a loan application, used by both the
// Telecaller lead-detail view and the Admin loans list. The server
// (services/loan_applications.py) is the real state-machine validator; the
// allowed-next-status computation here is only a UX hint so the picker
// doesn't offer moves that would just come back as a 409/422.

import * as React from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";

import { loanFieldIssue } from "./loan-field";
import { DisbursementFields, freshDisbursement } from "./disbursement-fields";
import {
  disbursedTotal,
  hasReturn,
  loanIssues,
  type Details,
  type Update,
} from "./loan-information";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { FieldError, RequiredIndicator } from "@/components/ui/field-error";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { getBanks, type Bank } from "@/lib/loans";
import type { ApiResponse } from "@/lib/api/client";
import {
  apiIssuesToFieldErrors,
  focusFirstInvalidField,
  type FieldErrors,
} from "@/lib/form-validation";
import {
  validateLoanProgressTerms,
  type LoanProgressTermsField,
} from "@/features/telecaller/telecaller-lead-detail-validation";

export type LoanStatusValue =
  | "new"
  | "assigned"
  | "contacted"
  | "docs_collected"
  | "submitted_to_bank"
  | "under_review"
  | "sanctioned"
  | "agreement_collected"
  | "agreement_submitted_to_bank"
  | "disbursed"
  | "closed"
  | "rejected"
  | "on_hold";

export type LoanProgressApplication = {
  details?: Details | null;
  product?: string;
  bankName?: string | null;
  id: string;
  loan_type_id: string;
  status: LoanStatusValue;
  status_reason: string | null;
  amount_sanctioned: string | null;
  bank_id: string | null;
  interest_rate: string | null;
  processing_fee: string | null;
  fee_outcome: "waived" | "cashback" | "none" | null;
  closed_at: string | null;
};

export type LoanProgressUpdatePayload = Update;

const ORDER = [
  "new",
  "assigned",
  "contacted",
  "docs_collected",
  "submitted_to_bank",
  "under_review",
  "sanctioned",
  "agreement_collected",
  "agreement_submitted_to_bank",
  "disbursed",
  "closed",
] as const;

const STATUS_LABEL: Record<string, string> = {
  new: "New",
  assigned: "Assigned",
  contacted: "Contacted",
  docs_collected: "Docs collected",
  submitted_to_bank: "Submitted to bank",
  under_review: "Under review",
  sanctioned: "Approved",
  agreement_collected: "Agreement collected",
  agreement_submitted_to_bank: "Agreement submitted to bank",
  disbursed: "Disbursed",
  closed: "Closed",
  rejected: "Rejected",
  on_hold: "On hold",
};

const TERMINAL = new Set(["closed", "rejected"]);
const SANCTION_TERMS_STATUSES = new Set<string>([
  "sanctioned",
  "agreement_collected",
  "agreement_submitted_to_bank",
  "disbursed",
]);
const SUBMITTED_INDEX = ORDER.indexOf("submitted_to_bank");
const SANCTIONED_INDEX = ORDER.indexOf("sanctioned");

function effectiveIndex(status: LoanStatusValue): number {
  const i = ORDER.indexOf(status as (typeof ORDER)[number]);
  return i === -1 ? 0 : i; // on_hold/rejected fall back to the most restrictive gate
}

function nextStatusOptions(status: LoanStatusValue): LoanStatusValue[] {
  if (TERMINAL.has(status)) return [];
  if (status === "on_hold") {
    return [...ORDER.filter((s) => s !== "new"), "rejected"];
  }
  const idx = effectiveIndex(status);
  return [...ORDER.slice(idx + 1), "on_hold", "rejected"];
}

export function LoanProgressForm({
  application,
  onUpdate,
}: {
  application: LoanProgressApplication;
  onUpdate: (
    applicationId: string,
    payload: LoanProgressUpdatePayload,
  ) => Promise<ApiResponse<unknown>>;
}) {
  const saved = application.details?.disbursements;
  const blank = freshDisbursement(application.product ?? "", application.bankName ?? "");
  const [rows, setRows] = React.useState(() => saved ?? [blank]);
  const [issues, setIssues] = React.useState<Record<string, string>>({});
  const [banks, setBanks] = React.useState<Pick<Bank, "id" | "name">[]>([]);
  const [status, setStatus] = React.useState<LoanStatusValue | "">("");
  const [reason, setReason] = React.useState("");
  const [amountSanctioned, setAmountSanctioned] = React.useState(
    application.amount_sanctioned ?? "",
  );
  const [bankId, setBankId] = React.useState(application.bank_id ?? "");
  const [interestRate, setInterestRate] = React.useState(application.interest_rate ?? "");
  const [processingFee, setProcessingFee] = React.useState(application.processing_fee ?? "");
  const [feeOutcome, setFeeOutcome] = React.useState(application.fee_outcome ?? "");
  const [saving, setSaving] = React.useState(false);
  const [reasonError, setReasonError] = React.useState<string>();
  const [termErrors, setTermErrors] = React.useState<FieldErrors<LoanProgressTermsField>>({});
  const formRef = React.useRef<HTMLFormElement>(null);

  React.useEffect(() => {
    let active = true;
    void getBanks(application.loan_type_id).then((res) => {
      if (!active || !res.ok) return;
      // Union in the application's already-assigned bank: if it was excluded
      // for this loan type after assignment, the filtered list would drop it
      // and the Select would render blank -- reading as a silent unset rather
      // than what it is, a bank that's no longer offered going forward.
      const fetched = res.data;
      const assigned = application.bank_id;
      const hasAssigned = assigned !== null && fetched.some((b) => b.id === assigned);
      setBanks(
        !hasAssigned && assigned !== null
          ? [...fetched, { id: assigned, name: "Previously assigned bank" }]
          : fetched,
      );
    });
    return () => {
      active = false;
    };
  }, [application.loan_type_id, application.bank_id]);

  const isTerminal = TERMINAL.has(application.status);
  const targetIndex = status ? ORDER.indexOf(status as (typeof ORDER)[number]) : -1;
  // Terms open at "submitted to bank": either the application is already
  // there, or the selected move takes it there or further in one step.
  const termsEnabled =
    !isTerminal &&
    (effectiveIndex(application.status) >= SUBMITTED_INDEX || targetIndex >= SUBMITTED_INDEX);
  const feeOutcomeEnabled = effectiveIndex(application.status) >= SANCTIONED_INDEX && !isTerminal;
  const options = nextStatusOptions(application.status);
  const requiresReason = status === "rejected" || status === "on_hold";
  // Approval onwards needs the approved amount and bank (mirrors the API).
  const requiresSanctionTerms = SANCTION_TERMS_STATUSES.has(status);

  const pending = application.details?.pending_confirmation;
  const closing = Boolean(pending && status === "closed");
  const showDisbursements = Boolean((status === "disbursed" && !pending) || (saved && pending));
  function showIssues(errors: Record<string, string>) {
    setIssues(errors);
    requestAnimationFrame(() => {
      if (formRef.current) focusFirstInvalidField(formRef.current);
    });
  }

  const [review, setReview] = React.useState<Update | null>(null);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const nextTermErrors = termsEnabled
      ? validateLoanProgressTerms({
          amountSanctioned,
          bankId,
          interestRate,
          processingFee,
          requireSanctionTerms: requiresSanctionTerms,
        })
      : {};
    if (requiresReason && reason.trim().length === 0) {
      setReasonError("A reason is required for this status.");
      setTermErrors(nextTermErrors);
      requestAnimationFrame(() => {
        if (formRef.current) focusFirstInvalidField(formRef.current);
      });
      return;
    }
    setReasonError(undefined);
    setTermErrors(nextTermErrors);
    if (Object.keys(nextTermErrors).length > 0) {
      requestAnimationFrame(() => {
        if (formRef.current) focusFirstInvalidField(formRef.current);
      });
      return;
    }
    const payload: LoanProgressUpdatePayload = {};
    if (status) payload.status = status;
    if (reason.trim()) payload.status_reason = reason.trim();
    if (termsEnabled) {
      if (amountSanctioned.trim()) payload.amount_sanctioned = amountSanctioned.trim();
      if (bankId) payload.bank_id = bankId;
      if (interestRate.trim()) payload.interest_rate = interestRate.trim();
      if (processingFee.trim()) payload.processing_fee = processingFee.trim();
    }
    if (feeOutcomeEnabled && feeOutcome)
      payload.fee_outcome = feeOutcome as "waived" | "cashback" | "none";

    if (showDisbursements) {
      const invalid: Record<string, string> = {};
      for (const el of e.currentTarget.elements) {
        if (
          (el instanceof HTMLInputElement || el instanceof HTMLSelectElement) &&
          el.name.startsWith("disbursements.") &&
          !el.disabled
        ) {
          const message = loanFieldIssue(el);
          if (message) invalid[el.name] = message;
        }
      }
      if (Object.keys(invalid).length) return showIssues(invalid);
      if (!saved || JSON.stringify(rows) !== JSON.stringify(saved)) payload.disbursements = rows;
    }
    if (closing) {
      if (!saved)
        return showIssues({
          final_loan_amount: "The disbursement terms are restricted. Ask an Admin to confirm them.",
        });
      if (hasReturn(rows))
        return showIssues({
          final_loan_amount: "Record each deposited replacement before closing.",
        });
      if (!new FormData(e.currentTarget).has("confirmAmount"))
        return showIssues({
          final_loan_amount: "Confirm the final loan amount to close this application.",
        });
      payload.final_loan_amount = disbursedTotal(rows);
    }
    setIssues({});
    if (Object.keys(payload).length === 0) {
      toast.error("Change something before saving.");
      return;
    }

    if (!saved && payload.disbursements) {
      setReview(payload);
      return;
    }
    await submitUpdate(payload);
  }

  async function submitUpdate(payload: Update) {
    setReview(null);
    setSaving(true);
    const res = await onUpdate(application.id, payload);
    setSaving(false);
    if (res.ok) {
      toast.success("Loan application updated");
      setStatus("");
      setReason("");
      setTermErrors({});
    } else {
      const serverErrors = apiIssuesToFieldErrors(res.issues, {
        amount_sanctioned: "amountSanctioned",
        bank_id: "bankId",
        interest_rate: "interestRate",
        processing_fee: "processingFee",
      });
      if (Object.keys(serverErrors).length > 0) {
        setTermErrors(serverErrors);
        requestAnimationFrame(() => {
          if (formRef.current) focusFirstInvalidField(formRef.current);
        });
      }
      const located = loanIssues(res.issues);
      if (located.status_reason && requiresReason) setReasonError(located.status_reason);
      const unhandled = Object.keys(located).find(
        (key) =>
          !/^(information|disbursements|final_loan_amount|amount_sanctioned|bank_id|interest_rate|processing_fee)(\.|$)/.test(
            key,
          ) && !(key === "status_reason" && requiresReason),
      );
      if (unhandled || !res.issues?.length)
        located.general = unhandled ? located[unhandled] : res.error;
      showIssues(located);
    }
  }

  if (isTerminal) {
    return (
      <div className="rounded-xl border border-border bg-muted/30 p-4 text-sm text-text-secondary">
        This application is {STATUS_LABEL[application.status] ?? application.status}
        {application.status_reason ? `: ${application.status_reason}` : "."}
      </div>
    );
  }

  return (
    <form
      ref={formRef}
      className="space-y-4 rounded-xl border border-border p-4"
      noValidate
      onSubmit={(e) => void onSubmit(e)}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <Label htmlFor={`loan-progress-status-${application.id}`}>Move status to</Label>
          <Select value={status} onValueChange={(v) => setStatus(v as LoanStatusValue)}>
            <SelectTrigger id={`loan-progress-status-${application.id}`} className="w-full">
              <SelectValue placeholder="Keep current status" />
            </SelectTrigger>
            <SelectContent>
              {options.map((o) => (
                <SelectItem key={o} value={o}>
                  {STATUS_LABEL[o] ?? o}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        {requiresReason ? (
          <div>
            <Label htmlFor={`loan-progress-reason-${application.id}`}>
              Reason
              <RequiredIndicator />
            </Label>
            <Textarea
              id={`loan-progress-reason-${application.id}`}
              name="status_reason"
              rows={1}
              maxLength={1000}
              value={reason}
              onChange={(e) => {
                setReason(e.target.value);
                setReasonError(undefined);
              }}
              placeholder="Why is this on hold or rejected?"
              aria-invalid={Boolean(reasonError)}
              aria-required="true"
              aria-describedby={
                reasonError ? `loan-progress-reason-${application.id}-error` : undefined
              }
            />
            <FieldError id={`loan-progress-reason-${application.id}-error`}>
              {reasonError}
            </FieldError>
          </div>
        ) : null}
      </div>

      {termsEnabled ? (
        <div className="grid gap-4 sm:grid-cols-4">
          <div>
            <Label htmlFor={`loan-progress-sanctioned-${application.id}`}>
              Approved amount (₹)
              {requiresSanctionTerms ? <RequiredIndicator /> : null}
            </Label>
            <Input
              id={`loan-progress-sanctioned-${application.id}`}
              name="amount_sanctioned"
              type="number"
              min="0.01"
              max="999999999999.99"
              step="0.01"
              value={amountSanctioned}
              onChange={(e) => {
                setAmountSanctioned(e.target.value);
                setTermErrors((current) => ({ ...current, amountSanctioned: undefined }));
              }}
              placeholder="500000"
              aria-required={requiresSanctionTerms || undefined}
              aria-invalid={Boolean(termErrors.amountSanctioned)}
              aria-describedby={
                termErrors.amountSanctioned
                  ? `loan-progress-sanctioned-${application.id}-error`
                  : undefined
              }
            />
            <FieldError id={`loan-progress-sanctioned-${application.id}-error`}>
              {termErrors.amountSanctioned}
            </FieldError>
          </div>
          <div>
            <Label htmlFor={`loan-progress-bank-${application.id}`}>
              Bank
              {requiresSanctionTerms ? <RequiredIndicator /> : null}
            </Label>
            <Select
              value={bankId}
              onValueChange={(value) => {
                setBankId(value);
                setTermErrors((current) => ({ ...current, bankId: undefined }));
              }}
            >
              <SelectTrigger
                id={`loan-progress-bank-${application.id}`}
                className="w-full"
                aria-required={requiresSanctionTerms || undefined}
                aria-invalid={Boolean(termErrors.bankId)}
                aria-describedby={
                  termErrors.bankId ? `loan-progress-bank-${application.id}-error` : undefined
                }
              >
                <SelectValue
                  placeholder={banks.length ? "Choose a bank" : "No banks configured yet"}
                />
              </SelectTrigger>
              <SelectContent>
                {banks.map((b) => (
                  <SelectItem key={b.id} value={b.id}>
                    {b.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <FieldError id={`loan-progress-bank-${application.id}-error`}>
              {termErrors.bankId}
            </FieldError>
          </div>
          <div>
            <Label htmlFor={`loan-progress-rate-${application.id}`}>Rate (%)</Label>
            <Input
              id={`loan-progress-rate-${application.id}`}
              name="interest_rate"
              type="number"
              min={0}
              max={100}
              step="0.001"
              value={interestRate}
              onChange={(e) => {
                setInterestRate(e.target.value);
                setTermErrors((current) => ({ ...current, interestRate: undefined }));
              }}
              placeholder="8.5"
              aria-invalid={Boolean(termErrors.interestRate)}
              aria-describedby={
                termErrors.interestRate ? `loan-progress-rate-${application.id}-error` : undefined
              }
            />
            <FieldError id={`loan-progress-rate-${application.id}-error`}>
              {termErrors.interestRate}
            </FieldError>
          </div>
          <div>
            <Label htmlFor={`loan-progress-fee-${application.id}`}>Processing fee (₹)</Label>
            <Input
              id={`loan-progress-fee-${application.id}`}
              name="processing_fee"
              type="number"
              min={0}
              max="999999999999.99"
              step="0.01"
              value={processingFee}
              onChange={(e) => {
                setProcessingFee(e.target.value);
                setTermErrors((current) => ({ ...current, processingFee: undefined }));
              }}
              placeholder="5000"
              aria-invalid={Boolean(termErrors.processingFee)}
              aria-describedby={
                termErrors.processingFee ? `loan-progress-fee-${application.id}-error` : undefined
              }
            />
            <FieldError id={`loan-progress-fee-${application.id}-error`}>
              {termErrors.processingFee}
            </FieldError>
          </div>
        </div>
      ) : null}

      {feeOutcomeEnabled ? (
        <div className="sm:w-1/3">
          <Label htmlFor={`loan-progress-fee-outcome-${application.id}`}>Fee outcome</Label>
          <Select
            value={feeOutcome}
            onValueChange={(v) => setFeeOutcome(v as "waived" | "cashback" | "none")}
          >
            <SelectTrigger id={`loan-progress-fee-outcome-${application.id}`} className="w-full">
              <SelectValue placeholder="Not set" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="waived">Waived</SelectItem>
              <SelectItem value="cashback">Cashback</SelectItem>
              <SelectItem value="none">None</SelectItem>
            </SelectContent>
          </Select>
        </div>
      ) : null}

      {showDisbursements && (
        <DisbursementFields
          rows={rows}
          saved={saved}
          onChange={setRows}
          errors={issues}
          blank={{ ...blank, bank: banks.find((b) => b.id === bankId)?.name ?? blank.bank }}
          closing={closing}
        />
      )}
      {["information", "disbursements", "final_loan_amount", "general"].map((name) =>
        issues[name] ? (
          <p
            key={name}
            role="alert"
            tabIndex={-1}
            aria-invalid="true"
            className="text-sm text-destructive"
          >
            {issues[name]}
          </p>
        ) : null,
      )}
      <Dialog
        open={!!review}
        onOpenChange={(open) => {
          if (!open) setReview(null);
        }}
      >
        <DialogContent className="max-h-[85dvh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Review disbursements</DialogTitle>
            <DialogDescription>
              After saving, you can only record replacements for returned cheques.
            </DialogDescription>
          </DialogHeader>
          {review?.disbursements?.map((item, i) => (
            <div className="space-y-1 break-words border-b border-border pb-2 text-sm" key={i}>
              <p className="font-semibold">
                {item.product} · {item.bank}
              </p>
              <p>
                {item.disbursed_on} · {item.rate}% · {item.tenure_months} months
              </p>
              {item.bt_cheque && (
                <p>
                  Balance transfer ₹{item.bt_amount} · {item.bt_cheque}
                </p>
              )}
              {item.direct_cheque && (
                <p>
                  Direct ₹{item.direct_amount} · {item.direct_cheque}
                </p>
              )}
            </div>
          ))}
          <p className="font-semibold">Total ₹{disbursedTotal(rows)}</p>
          <DialogFooter>
            <Button variant="outline" type="button" onClick={() => setReview(null)}>
              Back to editing
            </Button>
            <Button
              type="button"
              onClick={() => {
                if (review) void submitUpdate(review);
              }}
            >
              Save disbursements
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Button type="submit" size="sm" disabled={saving}>
        {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
        Save changes
      </Button>
    </form>
  );
}
