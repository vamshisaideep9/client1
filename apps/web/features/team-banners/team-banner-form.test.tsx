import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { TeamBanner, TeamBannerKindOption } from "@/lib/team-banners-api";

import { TeamBannerForm } from "./team-banner-form";
import { MyTeamBannerItem } from "./team-banners-view";

vi.stubGlobal("React", React);

// Fictional fixtures only.
const TEAMS = [
  { id: "40000000-0000-4000-8000-000000000001", name: "North desk" },
  { id: "40000000-0000-4000-8000-000000000002", name: "South desk" },
];
const MAIN: TeamBannerKindOption = {
  kind: "main_admin",
  lines: null,
  teams: [],
  audience_roles: ["admin", "sub_admin", "telecaller", "employee", "agent"],
};
const ADMIN: TeamBannerKindOption = { kind: "admin", lines: null, teams: [], audience_roles: [] };
const TM: TeamBannerKindOption = { kind: "team_manager", lines: ["loans"], teams: TEAMS, audience_roles: [] };
const RM: TeamBannerKindOption = { kind: "relationship_manager", lines: ["loans", "real_estate"], teams: [], audience_roles: [] };

function render(kinds: TeamBannerKindOption[], banner?: TeamBanner): string {
  return renderToStaticMarkup(<TeamBannerForm idPrefix="t" kinds={kinds} banner={banner} onSaved={() => {}} />);
}

describe("TeamBannerForm audience controls", () => {
  it("lets the Main Admin narrow by role and department, both optional", () => {
    const markup = render([MAIN]);
    expect(markup).toContain("Roles (optional)");
    for (const label of ["Additional Admins", "Sub Admins", "Telecallers", "Officers", "Agents"]) {
      expect(markup).toContain(label);
    }
    expect(markup).toContain("Department (optional)");
    expect(markup).toContain("All departments");
    expect(markup).not.toContain("Teams (optional)");
    expect(markup).not.toContain("Send this banner as");
    expect(markup).toContain("Goes live at the start time.");
    expect(markup).toContain("Publish banner");
  });

  it("gives an Additional Admin an optional department only", () => {
    const markup = render([ADMIN]);
    expect(markup).toContain("Department (optional)");
    expect(markup).not.toContain("Roles (optional)");
    expect(markup).not.toContain("Teams (optional)");
    expect(markup).toContain("The Sub Admins you supervise");
  });

  it("gives a Team Manager a required department and optional team ticks", () => {
    const markup = render([TM]);
    expect(markup).toMatch(/Department<span aria-hidden="true"> \*<\/span>/);
    expect(markup).toContain("Teams (optional)");
    expect(markup).toContain("North desk");
    expect(markup).toContain("South desk");
    expect(markup).not.toContain("Roles (optional)");
    // A single held department is preselected.
    expect(markup).toMatch(/<option value="loans" selected="">Loans<\/option>/);
    expect(markup).toContain("Sent to your supervising Admin or the Main Admin for approval.");
    expect(markup).toContain("Send for approval");
  });

  it("gives a Relationship Manager a required department and no teams or roles", () => {
    const markup = render([RM]);
    expect(markup).toContain("Choose a department");
    expect(markup).toContain("Real Estate");
    expect(markup).not.toContain("Teams (optional)");
    expect(markup).not.toContain("Roles (optional)");
    expect(markup).toContain("The Agents assigned to you as Relationship Manager");
  });

  it("asks a Sub Admin holding both assignments which one to send as, and waits for it", () => {
    const markup = render([TM, RM]);
    expect(markup).toContain("Send this banner as");
    expect(markup).toContain("Team Manager");
    expect(markup).toContain("Relationship Manager");
    expect(markup).not.toContain("Who sees it");
    expect(markup).toMatch(/type="submit" disabled="">Send for approval</);
  });

  it("labels every input and offers one media source at a time", () => {
    const markup = render([TM]);
    expect(markup).toContain('for="t-title"');
    expect(markup).toContain('maxLength="80"');
    expect(markup).toContain('maxLength="200"');
    expect(markup).toContain('for="t-starts-at"');
    expect(markup).toContain("Schedule (India Standard Time)");
    expect(markup).toContain('id="t-file-image"');
    expect(markup).toContain('accept="image/jpeg,image/png,image/webp"');
    expect(markup).toContain("MP4 video");
    expect(markup).toContain("YouTube link");
    expect(markup).toContain("up to 60 seconds");
  });

  it("explains why a banner from a lost assignment cannot be edited", () => {
    const pending = {
      id: "b1", creator_kind: "relationship_manager", business_line: "loans", audience_roles: null, teams: null,
      title: "Agent meet", body: null, cta_path: null, cta_label: null, media_kind: "youtube", image_media_id: null,
      video_media_id: null, media_url: null, youtube_video_id: "dQw4w9WgXcQ", starts_at: "2026-12-12T04:30:00Z",
      ends_at: "2026-12-19T12:30:00Z", status: "pending_approval", auto_approved: false, decision_note: null,
      decided_at: null, withdrawn_at: null, version: 1, created_at: "2026-12-11T09:00:00Z",
      updated_at: "2026-12-11T09:00:00Z", media_expires_in: 300,
    } satisfies TeamBanner;
    expect(render([TM], pending)).toContain("You no longer hold the Relationship Manager assignment");
    const editable = render([RM], pending);
    expect(editable).toContain("Save changes");
    expect(editable).toContain('value="https://www.youtube.com/watch?v=dQw4w9WgXcQ"');
  });
});

describe("MyTeamBannerItem", () => {
  const base = {
    id: "b2", creator_kind: "team_manager", business_line: "loans", audience_roles: null, teams: [TEAMS[0]],
    title: "Quarter close push", body: null, cta_path: null, cta_label: null, media_kind: "image",
    image_media_id: "m1", video_media_id: null, media_url: null, youtube_video_id: null,
    starts_at: "2026-12-12T04:30:00Z", ends_at: "2026-12-19T12:30:00Z", status: "pending_approval",
    auto_approved: false, decision_note: null, decided_at: null, withdrawn_at: null, version: 1,
    created_at: "2026-12-11T09:00:00Z", updated_at: "2026-12-11T09:00:00Z", media_expires_in: 300,
  } satisfies TeamBanner;
  const now = Date.parse("2026-12-12T06:00:00Z");
  const item = (banner: TeamBanner) =>
    renderToStaticMarkup(<MyTeamBannerItem banner={banner} busy={false} now={now} onEdit={() => {}} onWithdraw={() => {}} />);

  it("offers edit and withdraw while pending", () => {
    const markup = item(base);
    expect(markup).toContain("Pending approval");
    expect(markup).toContain(">Edit<");
    expect(markup).toContain(">Withdraw<");
    expect(markup).toContain("Teams: North desk · Loans");
    expect(markup).toContain("IST");
  });

  it("shows the reviewer's note on a rejected banner and no actions", () => {
    const markup = item({ ...base, status: "rejected", decision_note: "Use the new logo." });
    expect(markup).toContain("Rejected");
    expect(markup).toContain("Reason: Use the new logo.");
    expect(markup).not.toContain(">Edit<");
    expect(markup).not.toContain(">Withdraw<");
  });

  it("lets a live banner be withdrawn but not edited", () => {
    const markup = item({ ...base, status: "approved" });
    expect(markup).toContain("Live");
    expect(markup).not.toContain(">Edit<");
    expect(markup).toContain(">Withdraw<");
    expect(item({ ...base, status: "approved", starts_at: "2026-12-13T00:00:00Z" })).toContain("Scheduled");
    expect(item({ ...base, status: "withdrawn" })).toContain("Withdrawn");
  });
});
