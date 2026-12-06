"use client";

import * as React from "react";
import Link from "next/link";
import { Loader2, Headset } from "lucide-react";
import { toast } from "sonner";

import { Dialog, DialogContent } from "@/components/ui/dialog";
import { WorkspaceDialogHeader } from "@/features/dashboard/workspace-dialog";
import { DashboardHeader, DashboardPage } from "@/features/dashboard/dashboard-ui";
import { Input } from "@/components/ui/input";
import { FieldError, RequiredIndicator } from "@/components/ui/field-error";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { FetchError } from "@/features/dashboard/fetch-error";
import { useLinkedRecord } from "@/features/dashboard/linked-record";
import { ListPagination } from "@/features/dashboard/list-states";
import { useFilteredPage } from "@/features/dashboard/use-filtered-page";
import { apiIssuesToFieldErrors, focusFirstInvalidField, requiredTextError } from "@/lib/form-validation";
import { cn } from "@/lib/utils";
import {
  CATEGORIES,
  CATEGORY_LABEL,
  createSupportTicket,
  getSupportTickets,
  STATUS_STYLES,
  type SupportCategory,
  type SupportTicket,
} from "@/lib/support-tickets";

// A ticket is a few lines of text, so it opens in a compact panel sized to its
// content rather than the full-viewport workspace used by editors (which left
// a screen-sized window with one short paragraph in it).
const TICKET_DIALOG_CLASS =
  "!grid max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] !max-w-lg grid-rows-[auto_minmax(0,1fr)] gap-4 overflow-hidden rounded-xl p-4 sm:max-h-[80dvh] sm:p-6";

// What the client can expect next. The staff resolution note is internal and
// is deliberately not part of the client ticket view.
const NEXT_STEP: Record<SupportTicket["status"], string> = {
  open: "Our support team will review this and get back to you. Status changes appear here.",
  in_progress: "Our support team is working on this. Status changes appear here.",
  resolved: "This ticket has been resolved. Raise a new ticket if you still need help.",
  closed: "This ticket is closed. Raise a new ticket if you still need help.",
};

function formatDate(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? "—"
    : d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

type Status = "loading" | "ready" | "error";

export default function SupportPage() {
  const ticketTriggerRef = React.useRef<HTMLButtonElement | null>(null);
  const [activeTicket, setActiveTicket] = React.useState<SupportTicket | null>(null);
  const [tickets, setTickets] = React.useState<SupportTicket[]>([]);
  const [status, setStatus] = React.useState<Status>("loading");
  const [error, setError] = React.useState<string | null>(null);
  const [errorStatus, setErrorStatus] = React.useState<number | null>(null);
  const [reloadKey, setReloadKey] = React.useState(0);
  const { page, pageRows: pageItems, setPage, total } = useFilteredPage(tickets, null);
  // A notification opens one ticket with `?ticket=<id>` (round 4). Only the
  // tickets this person's own list returned can open.
  const [linkedTicketId, clearLinkedTicket] = useLinkedRecord("ticket");
  React.useEffect(() => {
    if (!linkedTicketId || status !== "ready") return;
    const linked = tickets.find((ticket) => ticket.id === linkedTicketId);
    if (linked) {
      setActiveTicket(linked);
      return;
    }
    toast.error("This ticket is not available", { description: "It may have been removed from your account." });
    clearLinkedTicket();
  }, [linkedTicketId, status, tickets, clearLinkedTicket]);
  const closeTicket = () => {
    setActiveTicket(null);
    if (linkedTicketId) clearLinkedTicket();
  };

  const retry = React.useCallback(() => {
    setStatus("loading");
    setError(null);
    setErrorStatus(null);
    setReloadKey((k) => k + 1);
  }, []);

  React.useEffect(() => {
    let active = true;
    const run = async () => {
      const res = await getSupportTickets();
      if (!active) return;
      if (res.ok) {
        setTickets(res.data);
        setStatus("ready");
        return;
      }
      setError(res.error);
      setErrorStatus(res.status);
      setStatus("error");
    };
    void run();
    return () => {
      active = false;
    };
  }, [reloadKey]);

  return (
    <DashboardPage>
      <DashboardHeader title="Support" description="Raise a ticket or open an existing request to see its complete details." />

      <NewTicketForm onCreated={(t) => setTickets((prev) => [t, ...prev])} />

      <section className="flex flex-col gap-4 rounded-2xl border border-brand-cta/25 bg-brand-cta-tint/40 p-6 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="font-medium text-text-primary">Need a new login number?</h2>
          <p className="mt-1 text-sm text-text-secondary">
            Verify the replacement number, then support will complete a two-person identity review.
          </p>
        </div>
        <Link
          href="/change-mobile"
          className="inline-flex shrink-0 items-center justify-center rounded-lg bg-brand-cta px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-brand-cta/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          Start number change
        </Link>
      </section>

      <section className="space-y-3">
        <h2 className="text-sm font-medium text-text-secondary">Your tickets</h2>
        {status === "loading" ? (
          <Skeleton className="h-32 rounded-xl" />
        ) : status === "error" ? (
          <FetchError status={errorStatus} message={error} onRetry={retry} />
        ) : tickets.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border bg-card px-6 py-12 text-center">
            <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl text-brand-link">
              <Headset className="h-5 w-5" />
            </span>
            <p className="mt-4 text-sm text-text-secondary">
              You have not raised any tickets yet. Use the form above if you need a hand.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
          <ul className="space-y-3">
            {pageItems.map((t) => {
              const s = STATUS_STYLES[t.status];
              return (
                <li key={t.id} className="rounded-xl border border-border bg-card p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <button type="button" onClick={(event) => { ticketTriggerRef.current = event.currentTarget; setActiveTicket(t); }} className="min-h-11 max-w-full break-words text-left font-semibold text-brand-link underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">{t.subject}</button>
                      <p className="mt-0.5 text-xs text-text-secondary">
                        {CATEGORY_LABEL[t.category]} · {formatDate(t.createdOn)}
                      </p>
                    </div>
                    <span
                      className={cn(
                        "shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium",
                        s.className,
                      )}
                    >
                      {s.label}
                    </span>
                  </div>
                  <p className="mt-2 line-clamp-2 text-sm text-text-secondary">{t.body}</p>
                </li>
              );
            })}
          </ul>
          <ListPagination page={page} total={total} onPageChange={setPage} />
          </div>
        )}
      </section>
      <Dialog open={activeTicket !== null} onOpenChange={(open) => !open && closeTicket()}>
        <DialogContent className={TICKET_DIALOG_CLASS} showCloseButton={false}
          onCloseAutoFocus={(event) => {
            if (ticketTriggerRef.current?.isConnected) {
              event.preventDefault();
              ticketTriggerRef.current.focus();
            }
          }}>
          {activeTicket && (
            <>
              <WorkspaceDialogHeader
                title={activeTicket.subject}
                description={`Raised on ${formatDate(activeTicket.createdOn)}`}
                closeLabel="Close ticket"
              />
              <div className="min-h-0 space-y-4 overflow-y-auto overscroll-contain">
                <dl className="grid grid-cols-2 gap-3 rounded-lg border border-border bg-muted/40 p-3 text-sm">
                  <div className="min-w-0">
                    <dt className="text-xs text-text-secondary">Status</dt>
                    <dd className="mt-1">
                      <span className={cn("inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium", STATUS_STYLES[activeTicket.status].className)}>
                        {STATUS_STYLES[activeTicket.status].label}
                      </span>
                    </dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-xs text-text-secondary">Topic</dt>
                    <dd className="mt-1 break-words font-medium text-text-primary">{CATEGORY_LABEL[activeTicket.category]}</dd>
                  </div>
                </dl>
                <div>
                  <h3 className="text-xs font-medium text-text-secondary">Your message</h3>
                  <p className="mt-1 whitespace-pre-wrap break-words text-sm leading-6 text-text-primary">{activeTicket.body}</p>
                </div>
                <p className="rounded-lg bg-brand-cta-tint/50 px-3 py-2 text-sm text-text-secondary">{NEXT_STEP[activeTicket.status]}</p>
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>
    </DashboardPage>
  );
}

function NewTicketForm({ onCreated }: { onCreated: (ticket: SupportTicket) => void }) {
  const [category, setCategory] = React.useState<SupportCategory | "">("");
  const [subject, setSubject] = React.useState("");
  const [body, setBody] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [fieldErrors, setFieldErrors] = React.useState<Record<string, string>>({});
  const formRef = React.useRef<HTMLFormElement>(null);

  function validate() {
    const next: Record<string, string> = {};
    if (!category) next.category = "Choose a support topic.";
    const subjectError = requiredTextError(subject, "Subject", 200);
    const bodyError = requiredTextError(body, "Details", 4000);
    if (subjectError) next.subject = subjectError;
    if (bodyError) next.body = bodyError;
    setFieldErrors(next);
    if (Object.keys(next).length > 0) {
      requestAnimationFrame(() => {
        if (formRef.current) focusFirstInvalidField(formRef.current);
      });
    }
    return Object.keys(next).length === 0;
  }

  function clearError(field: string) {
    setFieldErrors((current) => {
      if (!current[field]) return current;
      const next = { ...current };
      delete next[field];
      return next;
    });
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (submitting || !validate() || !category) return;
    setSubmitting(true);
    const res = await createSupportTicket({
      category,
      subject: subject.trim(),
      body: body.trim(),
    });
    setSubmitting(false);
    if (res.ok) {
      onCreated(res.data);
      setCategory("");
      setSubject("");
      setBody("");
      toast.success("Ticket raised.", {
        description: "Our team will get back to you soon.",
      });
    } else {
      const serverErrors = apiIssuesToFieldErrors(res.issues, {
        category: "category",
        subject: "subject",
        body: "body",
      });
      if (Object.keys(serverErrors).length > 0) setFieldErrors(serverErrors);
      toast.error(res.error || "Couldn't raise your ticket.", {
        description: "Please try again in a moment.",
      });
    }
  }

  return (
    <form ref={formRef} onSubmit={handleSubmit} noValidate className="space-y-5 rounded-2xl border border-border bg-card p-6">
      <div className="space-y-2">
        <Label htmlFor="category">What do you need help with?<RequiredIndicator /></Label>
        <Select value={category} onValueChange={(v) => { setCategory(v as SupportCategory); clearError("category"); }}>
          <SelectTrigger id="category" className="w-full" aria-required="true" aria-invalid={Boolean(fieldErrors.category)} aria-describedby={fieldErrors.category ? "category-error" : undefined}>
            <SelectValue placeholder="Choose a topic" />
          </SelectTrigger>
          <SelectContent>
            {CATEGORIES.map((c) => (
              <SelectItem key={c} value={c}>
                {CATEGORY_LABEL[c]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <FieldError id="category-error">{fieldErrors.category}</FieldError>
      </div>

      <div className="space-y-2">
        <Label htmlFor="subject">Subject<RequiredIndicator /></Label>
        <Input
          id="subject"
          value={subject}
          onChange={(e) => { setSubject(e.target.value); clearError("subject"); }}
          onBlur={() => {
            const error = requiredTextError(subject, "Subject", 200);
            setFieldErrors((current) => ({ ...current, subject: error ?? "" }));
          }}
          maxLength={200}
          aria-invalid={Boolean(fieldErrors.subject)}
          aria-describedby={fieldErrors.subject ? "subject-error" : undefined}
          placeholder="A short summary"
        />
        <FieldError id="subject-error">{fieldErrors.subject}</FieldError>
      </div>

      <div className="space-y-2">
        <Label htmlFor="body">Details<RequiredIndicator /></Label>
        <Textarea
          id="body"
          rows={4}
          value={body}
          onChange={(e) => { setBody(e.target.value); clearError("body"); }}
          onBlur={() => {
            const error = requiredTextError(body, "Details", 4000);
            setFieldErrors((current) => ({ ...current, body: error ?? "" }));
          }}
          maxLength={4000}
          aria-invalid={Boolean(fieldErrors.body)}
          aria-describedby={fieldErrors.body ? "body-error" : undefined}
          placeholder="Tell us what happened so we can help."
        />
        <FieldError id="body-error">{fieldErrors.body}</FieldError>
      </div>

      <div className="flex justify-end">
        <button
          type="submit"
          disabled={submitting}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-loans-accent px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-loans-accent/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
          {submitting ? "Sending..." : "Raise ticket"}
        </button>
      </div>
    </form>
  );
}
