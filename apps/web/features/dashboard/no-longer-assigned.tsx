import { UserMinus } from "lucide-react";

import { DashboardBackLink } from "./dashboard-ui";
import { ListEmptyState } from "./list-states";

type AssignedRecord = "lead" | "task";

const COPY: Record<AssignedRecord, { title: string; description: string; back: string }> = {
  lead: {
    title: "This lead is no longer assigned to you.",
    description: "It may have moved to someone else or gone back to the open pool.",
    back: "Back to leads",
  },
  task: {
    title: "This task is no longer assigned to you.",
    description: "It may have moved to someone else.",
    back: "Back to tasks",
  },
};

/**
 * Client feedback round 5 (item 10): a notification about a lead or task opens
 * that record's page, even for someone who has since lost it. The page reads
 * through the viewer's own endpoint, which refuses (403) or does not find
 * (404) a record that is not theirs. Both get this one state, so the page
 * never reveals whether the record exists.
 */
export function isNoLongerAssigned(status: number | null): boolean {
  return status === 403 || status === 404;
}

export function NoLongerAssigned({ record, listHref }: { record: AssignedRecord; listHref: string }) {
  const copy = COPY[record];
  return (
    <ListEmptyState
      titleAs="h1"
      icon={UserMinus}
      title={copy.title}
      description={copy.description}
      action={<DashboardBackLink href={listHref}>{copy.back}</DashboardBackLink>}
    />
  );
}
