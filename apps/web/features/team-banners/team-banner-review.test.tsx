import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { TeamBannerReviewItem } from "@/lib/team-banners-api";
import { approvalTabFromSearch, CampaignApprovalsView } from "@/features/sub-admin/campaign-approvals-view";

import {
  REJECT_NOTE_REQUIRED,
  TEAM_BANNER_RELOADED,
  TeamBannerReviewCard,
  decisionFailureMessage,
  rejectNoteError,
} from "./team-banner-review";

vi.stubGlobal("React", React);

vi.mock("@/features/sub-admin/banners-view", () => ({ BannersView: () => <div data-tab-body="banners" /> }));
vi.mock("@/features/sub-admin/offers-view", () => ({ OffersView: () => <div data-tab-body="offers" /> }));

const ITEM = {
  id: "20000000-0000-4000-8000-000000000009",
  creator_kind: "team_manager",
  business_line: "loans",
  audience_roles: null,
  teams: [{ id: "t1", name: "North desk" }],
  title: "Quarter close push",
  body: "Finish follow-ups by Friday.",
  cta_path: "/dashboard/leads",
  cta_label: "Open leads",
  media_kind: "youtube",
  image_media_id: null,
  video_media_id: null,
  media_url: null,
  youtube_video_id: "dQw4w9WgXcQ",
  starts_at: "2026-12-12T04:30:00Z",
  ends_at: "2026-12-19T12:30:00Z",
  status: "pending_approval",
  auto_approved: false,
  decision_note: null,
  decided_at: null,
  withdrawn_at: null,
  version: 2,
  created_at: "2026-12-11T09:00:00Z",
  updated_at: "2026-12-11T09:00:00Z",
  media_expires_in: 300,
  creator_name: "Manager Demo",
  creator_code: "SA-0101",
  creator_role_label: "Team Manager",
} satisfies TeamBannerReviewItem;

describe("team banner review", () => {
  it("shows the preview, creator, audience and window with labelled decision controls", () => {
    const markup = renderToStaticMarkup(
      <TeamBannerReviewCard item={ITEM} note="" busy={false} onNote={() => {}} onDecide={() => {}} />,
    );
    expect(markup).toContain('data-banner-video="youtube"');
    expect(markup).toContain("Play video: Quarter close push");
    expect(markup).toContain("Manager Demo · SA-0101 · Team Manager");
    expect(markup).toContain("Teams: North desk · Loans");
    expect(markup).toContain("IST to");
    expect(markup).toContain("Button: Open leads (opens /dashboard/leads)");
    expect(markup).toContain(`for="team-banner-note-${ITEM.id}"`);
    expect(markup).toContain("Note (required to reject)");
    expect(markup).toContain(">Approve<");
    expect(markup).toContain(">Reject<");
  });

  it("links the note error to the note input", () => {
    const markup = renderToStaticMarkup(
      <TeamBannerReviewCard item={ITEM} note="" noteError={REJECT_NOTE_REQUIRED} busy={false} onNote={() => {}} onDecide={() => {}} />,
    );
    expect(markup).toContain('aria-invalid="true"');
    expect(markup).toContain(`aria-describedby="team-banner-note-${ITEM.id}-error"`);
    expect(markup).toContain(REJECT_NOTE_REQUIRED);
  });

  it("requires a note to reject but not to approve", () => {
    expect(rejectNoteError("", false)).toBe(REJECT_NOTE_REQUIRED);
    expect(rejectNoteError("   ", false)).toBe(REJECT_NOTE_REQUIRED);
    expect(rejectNoteError("Use the new logo.", false)).toBeUndefined();
    expect(rejectNoteError("", true)).toBeUndefined();
  });

  it("reloads with a plain message on a version conflict", () => {
    expect(decisionFailureMessage(409, "This banner changed. Refresh and review it again.")).toBe(TEAM_BANNER_RELOADED);
    expect(decisionFailureMessage(409, "This banner has already been decided or withdrawn.")).toBe(TEAM_BANNER_RELOADED);
    expect(decisionFailureMessage(409, "This banner's end time has passed. Ask for a new banner.")).toBe(
      "This banner's end time has passed. Ask for a new banner.",
    );
    expect(decisionFailureMessage(403, "Only the Main Admin or a supervising Admin reviews team banners.")).toBe(
      "Only the Main Admin or a supervising Admin reviews team banners.",
    );
  });
});

describe("Campaign approvals team banner tab", () => {
  const params = (query: string) => new URLSearchParams(query);

  it("opens the tab a notification links to", () => {
    expect(approvalTabFromSearch(params("tab=team-banners"))).toBe("team-banners");
    expect(approvalTabFromSearch(params("type=offers"))).toBe("offers");
    expect(approvalTabFromSearch(params(""))).toBe("banners");
  });

  it("adds a Team banners tab beside the campaign tabs", () => {
    const markup = renderToStaticMarkup(<CampaignApprovalsView initialTab="team-banners" />);
    expect(markup).toContain(">Banners<");
    expect(markup).toContain("Dashboard offers");
    expect(markup).toContain("Team banners");
    expect(markup).toMatch(/aria-selected="true"[^>]*>.*Team banners/);
    expect(markup).toContain("Team banners waiting for approval");
  });

  it("shows only the Team banners tab to an Admin without a campaign grant", () => {
    const markup = renderToStaticMarkup(<CampaignApprovalsView campaignTabs={false} />);
    expect(markup).not.toContain('data-tab-body="banners"');
    expect(markup).not.toContain("Dashboard offers");
    expect(markup).toContain("Team banners");
    expect(markup).toContain("Review team banners from the managers you supervise.");
  });
});
