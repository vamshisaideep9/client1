import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { TelecallerPropertyDealDetail } from "@/lib/telecaller-api";
import type { ReadState } from "@/lib/use-workspace-read";

import { DEAL_UNAVAILABLE_TEXT, DealDetailBody } from "./telecaller-deal-detail-dialog";

// Client feedback round 5 (item 5): the read-only "View full deal" dialog.

// Components compiled with the classic JSX runtime expect a global React.
vi.stubGlobal("React", React);

const DEAL = "71000000-0000-4000-8000-000000000001";
const VISIT = "72000000-0000-4000-8000-000000000001";
const ENQUIRY = "73000000-0000-4000-8000-000000000001";

const DETAIL: TelecallerPropertyDealDetail = {
  id: DEAL,
  deal_ref: "RE-00000042",
  lead_uuid: "60000000-0000-4000-8000-000000000001",
  status: "booked",
  opened_at: "2026-11-01T05:00:00Z",
  closed_at: null,
  price_quoted: "9500000.00",
  booking_amount: "250000.00",
  listing: {
    id: "74000000-0000-4000-8000-000000000001",
    title: "Skyline Heights",
    location: "Kondapur, Hyderabad",
    type: "Apartment",
    price_display: "₹95 L",
    listing_intent: "sale",
    category: "apartments",
    property_subtype: null,
    bhk: 3,
    area_sqft: 1650,
    furnishing: "semi",
    construction_status: "ready",
    developer_name: "Skyline Builders",
    meta: "3 bed · 1,650 sqft",
    cover_image_url: "/images/skyline-cover.jpg",
  },
  enquiries: [
    {
      id: ENQUIRY,
      property_ref: "74000000-0000-4000-8000-000000000001",
      title: "Skyline Heights",
      locality: "Kondapur",
      city: "Hyderabad",
      message: "Is the clubhouse ready?",
      status: "new",
      created_at: "2026-10-28T05:00:00Z",
    },
  ],
  site_visits: [
    {
      id: VISIT,
      property_ref: "74000000-0000-4000-8000-000000000001",
      title: "Skyline Heights",
      locality: "Kondapur",
      city: "Hyderabad",
      preferred_date: "2026-11-05",
      preferred_time_slot: "morning",
      status: "done",
      created_at: "2026-10-30T05:00:00Z",
      pickup: {
        status: "assigned",
        scheduled_at: "2026-11-05T04:00:00Z",
        completed_at: null,
        cancelled_at: null,
      },
    },
  ],
  timeline: [
    { from_status: null, status: "new", at: "2026-11-01T05:00:00Z", actor_role: null, source: "backfill" },
    {
      from_status: "new",
      status: "site_visit_done",
      at: "2026-11-05T09:00:00Z",
      actor_role: "telecaller",
      source: "live",
    },
    {
      from_status: "site_visit_done",
      status: "booked",
      at: "2026-11-09T09:00:00Z",
      actor_role: "admin",
      reason: "Token paid at the site office",
      source: "live",
    },
  ],
  tasks: [
    {
      id: "75000000-0000-4000-8000-000000000001",
      lead_uuid: "60000000-0000-4000-8000-000000000001",
      task_type: "document_collection",
      status: "completed",
      notes: "Collect the booking cheque copy",
      due_at: null,
      assigned_employee_profile_uuid: null,
      assigned_employee_name: "Priya Officer",
      created_at: "2026-11-06T05:00:00Z",
      completed_at: "2026-11-07T05:00:00Z",
    },
  ],
  activities: [
    {
      id: "76000000-0000-4000-8000-000000000001",
      lead_uuid: "60000000-0000-4000-8000-000000000001",
      disposition: "connected",
      interest_level: "hot",
      notes: "Confirmed the booking date",
      follow_up_at: null,
      created_at: "2026-11-09T10:00:00Z",
      request: { kind: "property_deal", id: DEAL },
    },
    {
      id: "76000000-0000-4000-8000-000000000002",
      lead_uuid: "60000000-0000-4000-8000-000000000001",
      disposition: "connected",
      interest_level: "warm",
      notes: "Reminded about the visit",
      follow_up_at: null,
      created_at: "2026-11-04T10:00:00Z",
      request: { kind: "site_visit", id: VISIT },
    },
  ],
};

function render(state: ReadState<TelecallerPropertyDealDetail>): string {
  return renderToStaticMarkup(<DealDetailBody state={state} onRetry={() => {}} />);
}

function between(html: string, start: string, end: string): string {
  const from = html.indexOf(start);
  expect(from).toBeGreaterThanOrEqual(0);
  const to = html.indexOf(end, from + start.length);
  return html.slice(from, to < 0 ? undefined : to);
}

describe("DealDetailBody", () => {
  it("renders every section in order", () => {
    const html = render({ status: "ready", data: DETAIL });
    const headings = [...html.matchAll(/<h3[^>]*>([^<]+)<\/h3>/g)].map((match) => match[1]);
    expect(headings).toEqual([
      "Property",
      "Enquiry &amp; site visits",
      "Stage timeline",
      "Money",
      "Tasks",
      "Calls",
    ]);
    expect(html).toContain("Skyline Heights");
    expect(html).toContain("Kondapur, Hyderabad");
    expect(html).toContain("₹95 L");
    expect(html).toContain("3 BHK");
    expect(html).toContain("Is the clubhouse ready?");
    expect(html).toContain("Driver assigned");
    expect(html).toContain("Collect the booking cheque copy");
    expect(html).toContain("Officer Priya Officer");
    expect(html).toContain("Confirmed the booking date");
    expect(html).toContain("Reminded about the visit");
  });

  it("lists the stage timeline oldest first with who moved it and why", () => {
    const html = render({ status: "ready", data: DETAIL });
    const timeline = between(html, '<ol aria-labelledby="deal-detail-timeline"', "</ol>");
    const opened = timeline.indexOf(">New<");
    const visited = timeline.indexOf(">Site visit done<");
    const booked = timeline.indexOf(">Booked<");
    expect(opened).toBeGreaterThan(-1);
    expect(visited).toBeGreaterThan(opened);
    expect(booked).toBeGreaterThan(visited);
    expect(timeline).toContain("Rebuilt from earlier records");
    expect(timeline).toContain("By Telecaller");
    expect(timeline).toContain("By Admin");
    expect(timeline).toContain("Reason: Token paid at the site office");
  });

  it("shows only the quoted price and booking amount as money", () => {
    const html = render({ status: "ready", data: DETAIL });
    const money = between(html, ">Money</h3>", "</section>");
    const labels = [...money.matchAll(/<dt[^>]*>([^<]+)<\/dt>/g)].map((match) => match[1]);
    expect(labels).toEqual(["Quoted price", "Booking amount"]);
    expect(money).toContain("₹95,00,000");
    expect(money).toContain("₹2,50,000");
    expect(html.toLowerCase()).not.toMatch(/commission|payout|kyc|driver name|vehicle/);
  });

  it("says Not recorded for terms the Admin hides or nobody entered", () => {
    const hidden: TelecallerPropertyDealDetail = { ...DETAIL, price_quoted: null };
    delete hidden.booking_amount;
    const money = between(render({ status: "ready", data: hidden }), ">Money</h3>", "</section>");
    expect(money.match(/Not recorded/g)).toHaveLength(2);
  });

  it("renders the empty states", () => {
    const html = render({
      status: "ready",
      data: { ...DETAIL, listing: null, enquiries: [], site_visits: [], timeline: [], tasks: [], activities: [] },
    });
    expect(html).toContain("This listing is no longer on the catalogue.");
    expect(html).toContain("No enquiry or site visit for this property on this lead.");
    expect(html).toContain("No stage changes recorded yet.");
    expect(html).toContain("No field tasks raised on this lead.");
    expect(html).toContain("No calls about this deal, its visits or its enquiry yet.");
  });

  it.each([404, 403])("says the deal is no longer available on %i", (code) => {
    const html = render({ status: "error", error: "Property deal not found.", code });
    expect(html).toContain(DEAL_UNAVAILABLE_TEXT);
    expect(html).not.toContain("<h3");
    expect(html).not.toContain("Try again");
  });

  it("offers a retry for other failures and a status while loading", () => {
    expect(render({ status: "error", error: "Server error", code: 500 })).toContain("Try again");
    const loading = render({ status: "loading" });
    expect(loading).toContain('role="status"');
    expect(loading).toContain("Loading deal…");
  });
});
