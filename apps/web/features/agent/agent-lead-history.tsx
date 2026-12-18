"use client";

import * as React from "react";
import { useWorkspaceRead } from "@/lib/use-workspace-read";
import { Loader2 } from "lucide-react";

import { DashboardPanel } from "@/features/dashboard/dashboard-ui";
import { FetchError } from "@/features/dashboard/fetch-error";
import { RecordRefText } from "@/features/dashboard/record-ref";
import { StatusBadge } from "@/features/dashboard/status-badge";
import { CallLogList } from "@/features/telecaller/telecaller-call-log";
import { formatAppliedAt } from "@/features/telecaller/telecaller-requests";
import { getAgentLeadHistory } from "@/lib/agent-api";
import type { LeadActivity } from "@/lib/telecaller-api";

import { humanizeStatus } from "./agent-earnings-filters";
import {
  HISTORY_KIND_LABEL,
  hiddenFieldsNote,
  historyRequests,
  timelineLabel,
  type HistoryDisbursement,
} from "./agent-history-format";

/** Each disbursed loan of one application: type, bank, date, amounts and cheques. */
function DisbursementList({ title, items }: { title: string; items: HistoryDisbursement[] }) {
  return (
    <div className="mt-2 border-t border-border pt-2">
      <p className="text-xs font-medium text-text-primary">Disbursements</p>
      <ul className="mt-1 space-y-2" aria-label={`Disbursements for ${title}`}>
        {items.map((item) => (
          <li key={item.key} className="text-xs text-text-secondary">
            <p className="font-medium break-words text-text-primary">{item.title}</p>
            {item.detail ? <p className="break-words">{item.detail}</p> : null}
            {item.parts.map((part) => (
              <p key={part.label} className="break-words">
                {part.label}
                {part.amount ? (
                  <>
                    {" "}
                    <span className="font-medium tabular-nums text-text-primary">{part.amount}</span>
                  </>
                ) : null}
                {" · "}
                <span className={part.returned ? "font-medium text-destructive" : undefined}>{part.cheque}</span>
              </p>
            ))}
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Everything that happened to a lead the Agent introduced (CS-022): what the
 * client applied for, the status timeline and the telecaller's calls. The
 * request and call layout follows the Telecaller client history.
 */
export function AgentLeadHistorySection({ leadId }: { leadId: string }) {
  const { state, retry: load } = useWorkspaceRead(() => getAgentLeadHistory(leadId), [leadId]);

  if (state.status === "error") {
    return (
      <DashboardPanel title="History">
        <FetchError status={state.code} message={state.error} onRetry={() => void load()} />
      </DashboardPanel>
    );
  }
  if (state.status === "loading") {
    return (
      <DashboardPanel title="History">
        <p className="flex items-center gap-2 text-sm text-text-secondary" role="status">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          Loading history…
        </p>
      </DashboardPanel>
    );
  }

  const history = state.data;
  const requests = historyRequests(history);
  const staffByCall = new Map(history.calls.map((call) => [call.id, call.staff_name]));
  const activities: LeadActivity[] = history.calls.map((call) => ({
    id: call.id,
    lead_uuid: history.lead_id,
    created_at: call.created_at,
    disposition: call.disposition,
    interest_level: call.interest_level,
    follow_up_at: call.follow_up_at,
    notes: call.notes,
    request: null,
  }));
  const note = hiddenFieldsNote(history.hidden_fields.filter((key) => key !== "deal_amount"));

  return (
    <>
      <DashboardPanel
        title="Applications and deals"
        description="What this client applied for, and where each request stands."
      >
        {requests.length === 0 ? (
          <p className="text-sm text-text-secondary">Nothing applied for yet.</p>
        ) : (
          <ul className="space-y-2" aria-label="Applications and deals">
            {requests.map((request) => (
              <li
                key={request.key}
                className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-border px-3 py-2 text-sm"
              >
                <div className="min-w-0">
                  <p className="font-medium break-words text-text-primary">{request.title}</p>
                  <RecordRefText value={request.reference} className="block" />
                  <p className="text-xs text-text-secondary">
                    {HISTORY_KIND_LABEL[request.kind]} · {formatAppliedAt(request.at)}
                  </p>
                  {request.detail ? (
                    <p className="text-xs break-words text-text-secondary">{request.detail}</p>
                  ) : null}
                  {request.finalAmount ? (
                    <p className="mt-1 text-text-secondary">
                      Final loan amount{" "}
                      <span className="font-semibold tabular-nums text-text-primary">{request.finalAmount}</span>
                    </p>
                  ) : null}
                  {request.finalPending ? (
                    <p className="mt-1 text-xs text-text-secondary">
                      Final loan amount awaiting confirmation
                    </p>
                  ) : null}
                  {request.disbursements.length > 0 ? (
                    <DisbursementList title={request.title} items={request.disbursements} />
                  ) : null}
                </div>
                <StatusBadge>{humanizeStatus(request.status)}</StatusBadge>
              </li>
            ))}
          </ul>
        )}
        {history.hidden_fields.includes("deal_amount") ? (
          <p className="mt-3 text-xs text-text-secondary">Loan and deal amounts are hidden by your Admin.</p>
        ) : null}
      </DashboardPanel>

      <div className="grid gap-4 lg:grid-cols-2">
        <DashboardPanel title="Status timeline" description="Oldest first">
          <ol className="relative space-y-4 border-l border-border pl-6" aria-label="Status timeline">
            {history.timeline.map((event, index) => (
              <li key={`${event.event}-${event.at}-${index}`} className="relative">
                <span
                  className="absolute -left-[29px] top-1 h-3 w-3 rounded-full bg-brand-cta ring-4 ring-card"
                  aria-hidden="true"
                />
                <p className="text-sm font-medium text-text-primary">{timelineLabel(event)}</p>
                <p className="text-xs text-text-secondary">{formatAppliedAt(event.at)}</p>
              </li>
            ))}
          </ol>
        </DashboardPanel>

        <DashboardPanel title="Calls" description="Telecaller call outcomes, newest first">
          <CallLogList
            activities={activities}
            requests={[]}
            emptyText="No calls logged yet."
            byline={(activity) => {
              const name = staffByCall.get(activity.id);
              return name ? `by ${name}` : null;
            }}
          />
          {note ? <p className="mt-3 text-xs text-text-secondary">{note}</p> : null}
        </DashboardPanel>
      </div>
    </>
  );
}
