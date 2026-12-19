"""Notification deep links: which page opens a record for the person notified.

Round 4 (client feedback): a notification about a lead, task, loan or ticket
opens that record, not just the list it belongs to.  Every producer builds its
link here, so the route each role uses lives in one place:

- Telecaller and Agent: the lead's own page, ``/dashboard/leads/<id>``.
- Admin: the Lead assignments list, which opens the lead's details dialog for
  ``?lead=<id>`` through the Admin details endpoint.
- Team Manager: My team's Work tab for the team, which opens the lead or task
  details dialog for ``?lead=<id>`` / ``?task=<id>`` through the team endpoints.
- Officer: the task's own page, ``/dashboard/tasks/<id>``.

Round 5 (client item 10): every notification about a particular lead opens
that lead's detail page for the recipient's role, including for someone who
has lost it (a Telecaller whose lead was moved, released or expired, an Officer
whose task was moved).  Producers never link a lead or task notification to a
list.

A link is still only a destination.  The page it opens reads the record through
that role's own endpoint, so a link never grants access.  When that endpoint
refuses (403) or does not find (404) the record, the page shows the same "no
longer assigned to you" state for both, so it never reveals whether the record
exists.

Every result is a relative path checked by ``notification_path_or_none`` and is
at most ``MAX_HREF_LENGTH`` characters (the ``notifications.href`` column);
anything else falls back to the list.  Ids are ``UUID`` values, so the path
and query parts can only hold hexadecimal digits and hyphens.
"""

from __future__ import annotations

import enum
from urllib.parse import urlencode
from uuid import UUID

from app.core.navigation import notification_path_or_none

# notifications.href is String(300).
MAX_HREF_LENGTH = 300

LEADS_LIST = "/dashboard/leads"
ADMIN_LEADS_LIST = "/dashboard/admin-leads"
TEAM_PAGE = "/dashboard/team"
TASKS_LIST = "/dashboard/tasks"
SUPPORT_PAGE = "/dashboard/support"
# Clients have no property-deal page (/dashboard/property-deals is Admin-only).
# A deal grows out of a site visit, so the client's Site Visits page is the
# nearest page of their own Real Estate journey.
CLIENT_PROPERTY_DEAL_PAGE = "/dashboard/site-visits"


class LinkAudience(enum.StrEnum):
    """The role whose pages a lead link must open."""

    TELECALLER = "telecaller"
    AGENT = "agent"
    ADMIN = "admin"
    TEAM_MANAGER = "team_manager"


def _checked(href: str, fallback: str) -> str:
    if len(href) > MAX_HREF_LENGTH or notification_path_or_none(href) is None:
        return fallback
    return href


def _id(value: UUID) -> str:
    # Re-parse so a caller passing anything but a real UUID fails loudly here
    # rather than writing an arbitrary string into a stored link.
    return str(UUID(str(value)))


def _team_work_href(team_id: UUID, param: str, record_id: UUID) -> str:
    query = urlencode({"team": _id(team_id), "section": "work", param: _id(record_id)})
    return _checked(f"{TEAM_PAGE}?{query}", TEAM_PAGE)


def lead_href(
    audience: LinkAudience,
    lead_id: UUID,
    *,
    team_id: UUID | None = None,
) -> str:
    """The page that opens ``lead_id`` for ``audience``.

    A Team Manager link needs the team (the Work tab is per team); without it
    the plain My team page is returned.
    """
    if audience in (LinkAudience.TELECALLER, LinkAudience.AGENT):
        return _checked(f"{LEADS_LIST}/{_id(lead_id)}", LEADS_LIST)
    if audience is LinkAudience.ADMIN:
        return _checked(f"{ADMIN_LEADS_LIST}?{urlencode({'lead': _id(lead_id)})}", ADMIN_LEADS_LIST)
    if audience is LinkAudience.TEAM_MANAGER:
        if team_id is None:
            return TEAM_PAGE
        return _team_work_href(team_id, "lead", lead_id)
    raise ValueError(f"unsupported lead link audience: {audience!r}")


def task_href(task_id: UUID) -> str:
    """The Officer's own task page."""
    return _checked(f"{TASKS_LIST}/{_id(task_id)}", TASKS_LIST)


def team_task_href(team_id: UUID, task_id: UUID) -> str:
    """A Team Manager's task details on My team's Work tab."""
    return _team_work_href(team_id, "task", task_id)


def field_work_href(task_id: UUID) -> str:
    """A Team Manager's field-work request (round 6 S8) on My team's Field
    work section: the approval or assignment queue with that request open,
    or its timeline once it has moved on."""
    query = urlencode({"section": "field-work", "task": _id(task_id)})
    return _checked(f"{TEAM_PAGE}?{query}", TEAM_PAGE)


def loan_application_href(application_id: UUID) -> str:
    """The client's loan application page."""
    # There is no /dashboard/loans index page; the client home lists applications.
    return _checked(f"/dashboard/loans/{_id(application_id)}", "/dashboard")


PAYMENTS_PAGE = "/dashboard/payment-runs"
MY_PAY_PAGE = "/dashboard/my-pay"
ADVANCE_LINES = ("loans", "real_estate")


def advance_request_queue_href(line: str) -> str:
    """The Account Manager's (or Admin's) advance requests on the department's
    salary workspace."""
    if line not in ADVANCE_LINES:
        return PAYMENTS_PAGE
    query = urlencode({"line": line, "area": "salary"})
    return _checked(f"{PAYMENTS_PAGE}?{query}#advance-requests", PAYMENTS_PAGE)


def my_advance_requests_href() -> str:
    """The staff member's own advance requests on their Payroll page."""
    return f"{MY_PAY_PAGE}#advance-requests"


CAMPAIGN_APPROVALS_PAGE = "/dashboard/campaign-approvals"
TEAM_BANNERS_PAGE = "/dashboard/team-banners"


def team_banner_review_href() -> str:
    """The reviewer's Team banners tab on Campaign approvals."""
    return _checked(f"{CAMPAIGN_APPROVALS_PAGE}?tab=team-banners", CAMPAIGN_APPROVALS_PAGE)


def my_team_banners_href() -> str:
    """The creator's own Team banners page."""
    return TEAM_BANNERS_PAGE


def support_ticket_href(ticket_id: UUID) -> str:
    """The ticket owner's Support page with that ticket open."""
    return _checked(f"{SUPPORT_PAGE}?{urlencode({'ticket': _id(ticket_id)})}", SUPPORT_PAGE)
