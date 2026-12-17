"use client";

import * as React from "react";
import Image from "next/image";
import { Car, Loader2, ScrollText } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTrigger } from "@/components/ui/dialog";
import { FetchError } from "@/features/dashboard/fetch-error";
import { RecordRefText } from "@/features/dashboard/record-ref";
import { PANEL_DIALOG_CLASS, WorkspaceDialogHeader } from "@/features/dashboard/workspace-dialog";
import { STATUS_LABEL } from "@/features/property-deals/property-deal-progress-controls";
import { formatINR } from "@/lib/format";
import { categoryArtwork, resolvePropertyArtwork } from "@/lib/property-artwork";
import { roleLabel } from "@/lib/role-label";
import {
  getTelecallerPropertyDeal,
  type DealSiteVisit,
  type DealStage,
  type DealTask,
  type TelecallerPropertyDealDetail,
} from "@/lib/telecaller-api";
import { useWorkspaceRead, type ReadState } from "@/lib/use-workspace-read";

import { CallLogList } from "./telecaller-call-log";
import { formatAppliedAt, requestKey, statusLabel, type WorkspaceRequest } from "./telecaller-requests";

// Client feedback round 5 (item 5): a Telecaller sees one property deal from
// start to end in a read-only dialog. Everything comes from
// GET /telecaller/property-deals/{id}, which leaves out commission, payout,
// KYC and driver details and applies the Admin's field rules.

export const DEAL_UNAVAILABLE_TEXT = "This deal is no longer available.";

const PICKUP_LABEL: Record<string, string> = {
  requested: "Pickup requested",
  arranged: "Pickup arranged",
  assigned: "Driver assigned",
  completed: "Pickup completed",
  cancelled: "Pickup cancelled",
};

const TASK_STATUS_LABEL: Record<string, string> = {
  unassigned: "Unassigned",
  awaiting_manager_approval: "Awaiting manager approval",
  awaiting_officer_assignment: "Awaiting an officer",
  rejected: "Rejected",
  assigned: "Assigned",
  in_progress: "In progress",
  completed: "Completed",
  cancelled: "Cancelled",
  blocked: "Blocked",
};

const SLOT_LABEL: Record<string, string> = {
  morning: "Morning",
  afternoon: "Afternoon",
  evening: "Evening",
};

function formatDay(iso: string): string {
  const date = new Date(`${iso}T00:00:00`);
  return Number.isNaN(date.getTime())
    ? "—"
    : date.toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
}

function money(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "Not recorded";
  const amount = Number(value);
  return Number.isFinite(amount) ? formatINR(amount) : "Not recorded";
}

function dealStatusLabel(status: string): string {
  return STATUS_LABEL[status as keyof typeof STATUS_LABEL] ?? statusLabel(status);
}

function Section({
  id,
  title,
  children,
}: {
  id: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="space-y-3 border-t border-border pt-5 first:border-t-0 first:pt-0">
      <h3 id={id} className="text-sm font-semibold text-text-primary">
        {title}
      </h3>
      {children}
    </section>
  );
}

function Fields({ rows }: { rows: { label: string; value: React.ReactNode }[] }) {
  return (
    <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
      {rows.map((row) => (
        <div key={row.label} className="min-w-0">
          <dt className="text-xs text-text-secondary">{row.label}</dt>
          <dd className="mt-0.5 break-words text-sm text-text-primary">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="text-sm text-text-secondary">{children}</p>;
}

function ListingArtwork({ listing }: { listing: NonNullable<TelecallerPropertyDealDetail["listing"]> }) {
  const preferred = resolvePropertyArtwork({
    image: listing.cover_image_url ?? undefined,
    propertySubtype: listing.property_subtype ?? undefined,
    category: listing.category,
  });
  const fallback = categoryArtwork(listing.category);
  const [src, setSrc] = React.useState<string>(preferred.src);
  React.useEffect(() => setSrc(preferred.src), [preferred.src]);
  return (
    <div className="relative h-28 w-full shrink-0 overflow-hidden rounded-lg bg-muted sm:w-44">
      <Image
        src={src}
        alt=""
        aria-hidden
        fill
        sizes="(min-width: 640px) 176px, 100vw"
        className="object-cover"
        onError={() => {
          if (src !== fallback) setSrc(fallback);
        }}
      />
    </div>
  );
}

function PropertySection({ deal }: { deal: TelecallerPropertyDealDetail }) {
  const listing = deal.listing;
  if (!listing) {
    return (
      <Section id="deal-detail-property" title="Property">
        <Empty>This listing is no longer on the catalogue.</Empty>
      </Section>
    );
  }
  const facts = [
    listing.type,
    listing.bhk > 0 ? `${listing.bhk} BHK` : null,
    listing.area_sqft > 0 ? `${new Intl.NumberFormat("en-IN").format(listing.area_sqft)} sq ft` : null,
  ].filter(Boolean);
  return (
    <Section id="deal-detail-property" title="Property">
      <div className="flex flex-col gap-4 sm:flex-row">
        <ListingArtwork listing={listing} />
        <div className="min-w-0 flex-1 space-y-3">
          <div>
            <p className="font-medium text-text-primary">{listing.title}</p>
            <p className="text-sm text-text-secondary">{listing.location}</p>
          </div>
          <Fields
            rows={[
              { label: "Listed price", value: listing.price_display },
              { label: "Type", value: facts.join(" · ") || "—" },
              {
                label: "Furnishing",
                value: listing.furnishing ? statusLabel(listing.furnishing) : "—",
              },
              {
                label: "Construction",
                value: listing.construction_status ? statusLabel(listing.construction_status) : "—",
              },
              ...(listing.developer_name ? [{ label: "Developer", value: listing.developer_name }] : []),
            ]}
          />
        </div>
      </div>
    </Section>
  );
}

function Pickup({ visit }: { visit: DealSiteVisit }) {
  const pickup = visit.pickup;
  if (!pickup) return <p className="text-xs text-text-secondary">No pickup requested.</p>;
  const times = [
    `Scheduled ${formatAppliedAt(pickup.scheduled_at)}`,
    pickup.completed_at ? `completed ${formatAppliedAt(pickup.completed_at)}` : null,
    pickup.cancelled_at ? `cancelled ${formatAppliedAt(pickup.cancelled_at)}` : null,
  ].filter(Boolean);
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-text-secondary">
      <Car className="h-3.5 w-3.5" aria-hidden="true" />
      <span className="font-medium text-text-primary">{PICKUP_LABEL[pickup.status] ?? statusLabel(pickup.status)}</span>
      <span>{times.join(" · ")}</span>
    </p>
  );
}

function RequestsSection({ deal }: { deal: TelecallerPropertyDealDetail }) {
  const enquiries = deal.enquiries ?? [];
  const visits = deal.site_visits ?? [];
  return (
    <Section id="deal-detail-requests" title="Enquiry & site visits">
      {enquiries.length === 0 && visits.length === 0 ? (
        <Empty>No enquiry or site visit for this property on this lead.</Empty>
      ) : (
        <ul className="space-y-3">
          {enquiries.map((enquiry) => (
            <li key={enquiry.id} className="rounded-lg border border-border p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-medium text-text-primary">Enquiry</p>
                <Badge variant="secondary">{statusLabel(enquiry.status)}</Badge>
              </div>
              <p className="text-xs text-text-secondary">Submitted {formatAppliedAt(enquiry.created_at)}</p>
              {enquiry.message ? (
                <p className="mt-1 whitespace-pre-line break-words text-sm text-text-secondary">{enquiry.message}</p>
              ) : null}
            </li>
          ))}
          {visits.map((visit) => (
            <li key={visit.id} className="rounded-lg border border-border p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-medium text-text-primary">
                  Site visit · {formatDay(visit.preferred_date)} ·{" "}
                  {SLOT_LABEL[visit.preferred_time_slot] ?? visit.preferred_time_slot}
                </p>
                <Badge variant="secondary">{statusLabel(visit.status)}</Badge>
              </div>
              <p className="mb-1 text-xs text-text-secondary">Requested {formatAppliedAt(visit.created_at)}</p>
              <Pickup visit={visit} />
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function stageActor(stage: DealStage): string {
  if (stage.source === "backfill") return "Rebuilt from earlier records";
  return stage.actor_role ? `By ${roleLabel(stage.actor_role)}` : "By the system";
}

function TimelineSection({ timeline }: { timeline: DealStage[] }) {
  return (
    <Section id="deal-detail-timeline" title="Stage timeline">
      {timeline.length === 0 ? (
        <Empty>No stage changes recorded yet.</Empty>
      ) : (
        <ol aria-labelledby="deal-detail-timeline" className="relative space-y-4 border-l border-border pl-6">
          {timeline.map((stage, index) => (
            <li key={`${stage.status}-${stage.at}-${index}`} className="relative">
              <span
                className="absolute -left-[29px] top-1 h-3 w-3 rounded-full bg-brand-link ring-4 ring-card"
                aria-hidden="true"
              />
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium text-text-primary">{dealStatusLabel(stage.status)}</span>
                <span className="text-xs text-text-secondary">{formatAppliedAt(stage.at)}</span>
              </div>
              <p className="text-xs text-text-secondary">
                {stage.from_status ? `From ${dealStatusLabel(stage.from_status)} · ` : "Opened · "}
                {stageActor(stage)}
              </p>
              {stage.reason ? (
                <p className="mt-1 whitespace-pre-line break-words text-sm text-text-secondary">
                  Reason: {stage.reason}
                </p>
              ) : null}
            </li>
          ))}
        </ol>
      )}
    </Section>
  );
}

function MoneySection({ deal }: { deal: TelecallerPropertyDealDetail }) {
  return (
    <Section id="deal-detail-money" title="Money">
      <Fields
        rows={[
          { label: "Quoted price", value: money(deal.price_quoted) },
          { label: "Booking amount", value: money(deal.booking_amount) },
        ]}
      />
    </Section>
  );
}

function TasksSection({ tasks }: { tasks: DealTask[] }) {
  return (
    <Section id="deal-detail-tasks" title="Tasks">
      {tasks.length === 0 ? (
        <Empty>No field tasks raised on this lead.</Empty>
      ) : (
        <ul className="space-y-3">
          {tasks.map((task) => (
            <li key={task.id} className="rounded-lg border border-border p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-medium text-text-primary">{statusLabel(task.task_type)}</p>
                <Badge variant={task.status === "completed" ? "default" : "secondary"}>
                  {TASK_STATUS_LABEL[task.status] ?? statusLabel(task.status)}
                </Badge>
              </div>
              {task.notes ? (
                <p className="mt-1 whitespace-pre-line break-words text-sm text-text-secondary">{task.notes}</p>
              ) : null}
              <p className="mt-1 text-xs text-text-secondary">
                Raised {formatAppliedAt(task.created_at)}
                {task.due_at ? ` · due ${formatAppliedAt(task.due_at)}` : ""}
                {task.completed_at ? ` · completed ${formatAppliedAt(task.completed_at)}` : ""}
                {task.assigned_employee_name ? ` · Officer ${task.assigned_employee_name}` : ""}
              </p>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

/** Requests the calls can be filed against, so each call names what it was about. */
function callRequests(deal: TelecallerPropertyDealDetail): WorkspaceRequest[] {
  const title = deal.listing?.title ?? "Property deal";
  const base = { finished: false, detail: null, reference: null } as const;
  return [
    {
      ...base,
      kind: "property_deal" as const,
      id: deal.id,
      title: `Deal · ${title}`,
      status: deal.status,
      applied_at: deal.opened_at,
      key: requestKey({ kind: "property_deal", id: deal.id }),
    },
    ...(deal.site_visits ?? []).map((visit) => ({
      ...base,
      kind: "site_visit" as const,
      id: visit.id,
      title: `Site visit · ${formatDay(visit.preferred_date)}`,
      status: visit.status,
      applied_at: visit.created_at,
      key: requestKey({ kind: "site_visit", id: visit.id }),
    })),
    ...(deal.enquiries ?? []).map((enquiry) => ({
      ...base,
      kind: "property_enquiry" as const,
      id: enquiry.id,
      title: "Enquiry",
      status: enquiry.status,
      applied_at: enquiry.created_at,
      key: requestKey({ kind: "property_enquiry", id: enquiry.id }),
    })),
  ];
}

/** The dialog body for one read state: loading, gone, failed or the deal. */
export function DealDetailBody({
  state,
  onRetry,
}: {
  state: ReadState<TelecallerPropertyDealDetail>;
  onRetry: () => void;
}) {
  if (state.status === "loading") {
    return (
      <p className="flex items-center gap-2 text-sm text-text-secondary" role="status">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        Loading deal…
      </p>
    );
  }
  if (state.status === "error") {
    if (state.code === 404 || state.code === 403) {
      return (
        <p role="status" className="rounded-xl border border-border bg-card p-6 text-center text-sm text-text-secondary">
          {DEAL_UNAVAILABLE_TEXT}
        </p>
      );
    }
    return <FetchError status={state.code} message={state.error} onRetry={onRetry} />;
  }
  const deal = state.data;
  return (
    <div className="space-y-5">
      <PropertySection deal={deal} />
      <RequestsSection deal={deal} />
      <TimelineSection timeline={deal.timeline ?? []} />
      <MoneySection deal={deal} />
      <TasksSection tasks={deal.tasks ?? []} />
      <Section id="deal-detail-calls" title="Calls">
        <CallLogList
          activities={deal.activities ?? []}
          requests={callRequests(deal)}
          showRequest
          emptyText="No calls about this deal, its visits or its enquiry yet."
        />
      </Section>
    </div>
  );
}

/** "View full deal": the read-only start-to-end picture of one deal. */
export function DealDetailButton({
  dealId,
  dealRef,
  title,
}: {
  dealId: string;
  dealRef?: string | null;
  title: string;
}) {
  const [open, setOpen] = React.useState(false);
  const { state, retry } = useWorkspaceRead(() => getTelecallerPropertyDeal(dealId), [dealId], {
    enabled: open,
  });
  const status = state.status === "ready" ? state.data.status : null;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button type="button" variant="outline" size="sm">
          <ScrollText className="h-4 w-4" aria-hidden="true" />
          View full deal
        </Button>
      </DialogTrigger>
      <DialogContent showCloseButton={false} className={PANEL_DIALOG_CLASS}>
        <WorkspaceDialogHeader
          title={`${title} · full deal`}
          description="Everything on this deal from start to end. Read-only."
          closeLabel="Close full deal"
          actions={
            <>
              {dealRef ? <RecordRefText value={dealRef} className="text-xs" /> : null}
              {status ? <Badge variant="secondary">{dealStatusLabel(status)}</Badge> : null}
            </>
          }
        />
        <div className="min-h-0 overflow-y-auto overscroll-contain py-4 pr-1">
          <DealDetailBody state={state} onRetry={() => void retry()} />
        </div>
      </DialogContent>
    </Dialog>
  );
}
