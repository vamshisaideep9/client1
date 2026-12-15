import { getAgentsReport, type ReportBusinessLine } from "@/lib/reports-api";
import { toIsoDateIST } from "@/lib/reports";

import { useCachedOptions } from "./report-cache";

export type AgentOption = { id: string; label: string };

const FIVE_YEARS_MS = 5 * 365 * 24 * 60 * 60 * 1000;
const NO_AGENTS: AgentOption[] = [];

// FR-16.2's "isolate ... a group of agents" is satisfied by a list of ids in
// one query param -- no new search endpoint was added for it. The agents
// report itself already returns {agent_profile_uuid, agent_code, agent_name}
// for every agent active in a date range, so the filter bar's multi-select
// is populated from one wide, fixed 5-year lookback (independent of
// whatever date range the report itself is currently filtered to) rather
// than a bespoke lookup endpoint. The list is read once per department while
// the Analytics page is open and shared by every tab.
export function useAgentOptions(businessLine?: ReportBusinessLine, enabled = true) {
  const { value, loading } = useCachedOptions<AgentOption[]>(enabled ? `agent-options:${businessLine ?? "all"}` : null, async () => {
    const now = new Date();
    const from = new Date(now.getTime() - FIVE_YEARS_MS);
    const res = await getAgentsReport({
      dateFrom: toIsoDateIST(from),
      dateTo: toIsoDateIST(now),
      businessLine,
      sortBy: "agent_code",
      sortDir: "asc",
      limit: 500,
    });
    return res.ok
      ? res.data.rows.map((r) => ({ id: r.agent_profile_uuid, label: `${r.agent_name} (${r.agent_code})` }))
      : null;
  });
  return { options: value ?? NO_AGENTS, loading };
}
