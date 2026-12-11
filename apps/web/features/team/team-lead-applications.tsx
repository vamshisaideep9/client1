"use client";

import * as React from "react";

import { CallLogList } from "@/features/telecaller/telecaller-call-log";
import { TelecallerLoanAppsSection } from "@/features/telecaller/telecaller-loan-apps-section";
import { TelecallerPropertyDealsSection } from "@/features/telecaller/telecaller-property-deals-section";
import { TelecallerRequestDetails } from "@/features/telecaller/telecaller-request-details";
import { buildWorkspaceRequests } from "@/features/telecaller/telecaller-requests";
import { TelecallerTasksSection } from "@/features/telecaller/telecaller-tasks-section";
import { personName, type TeamLeadDetail } from "@/lib/staff-teams-api";

// A Team Manager's read-only copy of the Telecaller's lead workspace (round 5,
// item 13). The dialog title is the h2, these sections are h3 and the reused
// Telecaller panels sit at h4. No progress, transaction, deal or task control
// is rendered: the manager has no write path for any of them.

/**
 * Everything the client asked for on a team lead: loan applications with
 * their terms and transaction history, card and insurance requests, property
 * enquiries, site visits, property deals and field tasks.
 */
export function TeamLeadApplications({ lead }: { lead: TeamLeadDetail }) {
  const headingId = React.useId();
  const isLoans = lead.lead.business_line === "loans";
  return (
    <section aria-labelledby={headingId} className="space-y-3">
      <div>
        <h3 id={headingId} className="text-sm font-medium text-text-primary">
          Applications
        </h3>
        <p className="mt-0.5 text-xs text-text-secondary">
          What the client asked for, as {personName(lead.assigned_to)} sees it. View only.
        </p>
      </div>
      {isLoans ? (
        <>
          <TelecallerLoanAppsSection
            applications={lead.loan_applications ?? []}
            readOnly
            showTerms
            headingLevel={4}
            description="Terms and transaction history recorded by the Telecaller."
          />
          {(lead.financial_enquiries ?? []).map((item) => (
            <TelecallerRequestDetails
              key={item.id}
              request={{ kind: "financial_enquiry", item }}
              headingLevel={4}
            />
          ))}
        </>
      ) : (
        <>
          <TelecallerPropertyDealsSection
            leadId={lead.lead.id}
            deals={lead.property_deals ?? []}
            readOnly
            showCreate={false}
            headingLevel={4}
          />
          {(lead.property_enquiries ?? []).map((item) => (
            <TelecallerRequestDetails
              key={item.id}
              request={{ kind: "property_enquiry", item }}
              headingLevel={4}
            />
          ))}
          {(lead.site_visits ?? []).map((item) => (
            <TelecallerRequestDetails
              key={item.id}
              request={{ kind: "site_visit", item }}
              headingLevel={4}
            />
          ))}
        </>
      )}
      <TelecallerTasksSection tasks={lead.tasks ?? []} readOnly headingLevel={4} />
    </section>
  );
}

/** Every call the team logged on the lead, newest first, with what it was about and who called. */
export function TeamLeadCallStatus({ lead }: { lead: TeamLeadDetail }) {
  const headingId = React.useId();
  const requests = React.useMemo(() => buildWorkspaceRequests(lead), [lead]);
  const callers = React.useMemo(
    () => new Map(lead.activities.map((activity) => [activity.id, activity.caller ?? null])),
    [lead.activities],
  );
  const count = lead.activities.length;
  return (
    <section aria-labelledby={headingId} className="space-y-3">
      <div>
        <h3 id={headingId} className="text-sm font-medium text-text-primary">
          Call status
        </h3>
        <p className="mt-0.5 text-xs text-text-secondary">
          {count === 1 ? "1 call" : `${count} calls`} by your team on this lead, newest first.
        </p>
      </div>
      <CallLogList
        activities={lead.activities}
        requests={requests}
        showRequest
        emptyText="No calls logged on this lead yet."
        byline={(activity) => {
          const caller = callers.get(activity.id);
          return caller ? `By ${personName(caller)}` : "By someone outside this team";
        }}
      />
    </section>
  );
}
