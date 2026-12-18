import { describe, expect, it } from "vitest";

import {
  audienceSummary,
  draftFromBanner,
  draftPayload,
  draftUpdatePayload,
  emptyDraft,
  firstErrorField,
  showsField,
  teamBannerServerErrors,
  teamBannerStatus,
  validateDraft,
  type DraftField,
  type TeamBannerDraft,
} from "@/lib/team-banners";
import type { TeamBanner, TeamBannerKindOption } from "@/lib/team-banners-api";

// Fictional fixtures only.
const NOW = Date.parse("2026-12-12T06:00:00Z");
const TEAM_A = { id: "40000000-0000-4000-8000-000000000001", name: "North desk" };
const TEAM_B = { id: "40000000-0000-4000-8000-000000000002", name: "South desk" };

const OPTIONS: Record<TeamBannerKindOption["kind"], TeamBannerKindOption> = {
  main_admin: { kind: "main_admin", lines: null, teams: [], audience_roles: ["admin", "sub_admin", "telecaller", "employee", "agent"] },
  admin: { kind: "admin", lines: null, teams: [], audience_roles: [] },
  team_manager: { kind: "team_manager", lines: ["loans"], teams: [TEAM_A, TEAM_B], audience_roles: [] },
  relationship_manager: { kind: "relationship_manager", lines: ["loans", "real_estate"], teams: [], audience_roles: [] },
};

function banner(overrides: Partial<TeamBanner> = {}): TeamBanner {
  return {
    id: "20000000-0000-4000-8000-000000000001",
    creator_kind: "team_manager",
    business_line: "loans",
    audience_roles: null,
    teams: null,
    title: "Quarter close push",
    body: "Finish follow-ups by Friday.",
    cta_path: "/dashboard/leads",
    cta_label: "Open leads",
    media_kind: "image",
    image_media_id: "30000000-0000-4000-8000-000000000001",
    video_media_id: null,
    media_url: "http://localhost:9000/private/team-banners/a/image.png?X-Amz-Signature=x",
    youtube_video_id: null,
    starts_at: "2026-12-12T04:30:00Z",
    ends_at: "2026-12-19T12:30:00Z",
    status: "pending_approval",
    auto_approved: false,
    decision_note: null,
    decided_at: null,
    withdrawn_at: null,
    version: 3,
    created_at: "2026-12-11T09:00:00Z",
    updated_at: "2026-12-11T09:00:00Z",
    media_expires_in: 300,
    ...overrides,
  };
}

function draft(overrides: Partial<TeamBannerDraft> = {}): TeamBannerDraft {
  return {
    ...emptyDraft([OPTIONS.team_manager]),
    title: "Quarter close push",
    imageMediaId: "30000000-0000-4000-8000-000000000001",
    startsAt: "2026-12-12T10:00",
    endsAt: "2026-12-19T18:00",
    ...overrides,
  };
}

describe("teamBannerStatus", () => {
  it.each([
    [{ status: "pending_approval" }, "Pending approval", "warning"],
    [{ status: "approved", starts_at: "2026-12-13T00:00:00Z" }, "Scheduled", "info"],
    [{ status: "approved" }, "Live", "success"],
    [{ status: "approved", ends_at: "2026-12-12T05:00:00Z" }, "Ended", "neutral"],
    [{ status: "rejected" }, "Rejected", "danger"],
    [{ status: "withdrawn" }, "Withdrawn", "neutral"],
    [{ status: "pending_approval", ends_at: "2026-12-12T05:00:00Z" }, "Expired before approval", "neutral"],
  ] as const)("labels %o as %s", (overrides, label, tone) => {
    expect(teamBannerStatus(banner(overrides), NOW)).toEqual({ label, tone });
  });
});

describe("audienceSummary", () => {
  it("describes each creator kind's audience", () => {
    expect(audienceSummary(banner({ creator_kind: "main_admin", business_line: null }))).toBe("Everyone");
    expect(
      audienceSummary(banner({ creator_kind: "main_admin", business_line: "real_estate", audience_roles: ["telecaller", "agent"] })),
    ).toBe("Telecallers and Agents · Real Estate");
    expect(audienceSummary(banner({ creator_kind: "admin", business_line: null }))).toBe(
      "Your Sub Admins, their teams and their Agents",
    );
    expect(audienceSummary(banner())).toBe("All your teams · Loans");
    expect(audienceSummary(banner({ teams: [TEAM_A, TEAM_B] }), "reviewer")).toBe("Teams: North desk and South desk · Loans");
    expect(audienceSummary(banner({ creator_kind: "relationship_manager" }), "reviewer")).toBe("Their Agents · Loans");
  });
});

describe("validateDraft", () => {
  it("accepts a complete Team Manager draft", () => {
    expect(validateDraft(draft(), OPTIONS.team_manager, NOW)).toEqual({});
  });

  it("asks a Sub Admin holding two assignments which one the banner is from", () => {
    const both = [OPTIONS.team_manager, OPTIONS.relationship_manager];
    const errors = validateDraft(emptyDraft(both), undefined, NOW);
    expect(errors.kind).toMatch(/Team Manager or as Relationship Manager/);
    expect(firstErrorField(errors)).toBe("kind");
  });

  it("requires a department for Team Manager and RM banners but not for Admins", () => {
    expect(validateDraft(draft({ line: "" }), OPTIONS.relationship_manager, NOW).line).toBe(
      "Choose the department this banner is for.",
    );
    expect(validateDraft(draft({ line: "" }), OPTIONS.admin, NOW).line).toBeUndefined();
  });

  it("checks the button, media and schedule like the API", () => {
    const errors = validateDraft(
      draft({
        title: " ",
        ctaPath: "https://example.com",
        ctaLabel: "",
        source: "youtube",
        youtubeUrl: "https://example.com/watch",
        endsAt: "2026-12-12T09:00",
      }),
      OPTIONS.team_manager,
      NOW,
    );
    expect(errors).toMatchObject({
      title: "Enter a title.",
      cta_path: "Use a page path in this app, such as /dashboard/leads.",
      cta_label: "A button needs both a page path and a label.",
      media: expect.stringMatching(/YouTube video link/),
      ends_at: "The end must be after the start.",
    });
    expect(validateDraft(draft({ source: "video" }), OPTIONS.team_manager, NOW).media).toBe("Upload an MP4 video.");
    expect(
      validateDraft(draft({ startsAt: "2026-01-01T10:00", endsAt: "2027-02-01T10:00" }), OPTIONS.team_manager, NOW).ends_at,
    ).toBe("A banner can run for at most 366 days.");
    expect(
      validateDraft(draft({ startsAt: "2026-12-01T10:00", endsAt: "2026-12-02T10:00" }), OPTIONS.team_manager, NOW).ends_at,
    ).toBe("The end must be in the future.");
  });
});

describe("draftPayload", () => {
  it("sends IST times as ISO instants with a zone and exactly one media source", () => {
    const payload = draftPayload(
      draft({ youtubeUrl: "https://youtu.be/dQw4w9WgXcQ", videoMediaId: "v1", teamIds: [TEAM_B.id] }),
      "team_manager",
    );
    expect(payload).toEqual({
      as_kind: "team_manager",
      business_line: "loans",
      audience_roles: null,
      team_ids: [TEAM_B.id],
      title: "Quarter close push",
      body: null,
      cta_path: null,
      cta_label: null,
      image_media_id: "30000000-0000-4000-8000-000000000001",
      video_media_id: null,
      youtube_url: null,
      starts_at: "2026-12-12T04:30:00.000Z",
      ends_at: "2026-12-19T12:30:00.000Z",
    });
    expect(payload.starts_at).toMatch(/Z$/);
    const sources = [payload.image_media_id, payload.video_media_id, payload.youtube_url].filter(Boolean);
    expect(sources).toHaveLength(1);
  });

  it("sends only the audience fields each kind may use", () => {
    const wide = draft({ line: "real_estate", roles: ["agent"], teamIds: [TEAM_A.id], source: "youtube", youtubeUrl: " https://youtu.be/dQw4w9WgXcQ " });
    expect(draftPayload(wide, "main_admin")).toMatchObject({
      as_kind: null,
      business_line: "real_estate",
      audience_roles: ["agent"],
      team_ids: null,
      image_media_id: null,
      youtube_url: "https://youtu.be/dQw4w9WgXcQ",
    });
    expect(draftPayload({ ...wide, line: "" }, "admin")).toMatchObject({
      as_kind: null,
      business_line: null,
      audience_roles: null,
      team_ids: null,
    });
    expect(draftPayload(wide, "relationship_manager")).toMatchObject({
      as_kind: "relationship_manager",
      audience_roles: null,
      team_ids: null,
    });
    // No roles ticked means everyone: the API takes null, never an empty list.
    expect(draftPayload(draft({ roles: [] }), "main_admin").audience_roles).toBeNull();
  });
});

describe("draftUpdatePayload", () => {
  it("keeps the current media unless it changed, and carries the version", () => {
    const pending = banner();
    const initial = draftFromBanner(pending);
    const edited = { ...initial, title: "Quarter close push (updated)" };
    const unchanged = draftUpdatePayload(edited, initial, "team_manager", pending.version);
    expect(unchanged.expected_version).toBe(3);
    expect(unchanged.title).toBe("Quarter close push (updated)");
    expect(unchanged).not.toHaveProperty("image_media_id");
    expect(unchanged).not.toHaveProperty("youtube_url");

    const replaced = draftUpdatePayload(
      { ...edited, source: "youtube", youtubeUrl: "https://www.youtube.com/watch?v=dQw4w9WgXcQ" },
      initial,
      "team_manager",
      pending.version,
    );
    expect(replaced).toMatchObject({
      image_media_id: null,
      video_media_id: null,
      youtube_url: "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    });
  });

  it("round-trips a stored window through the IST inputs", () => {
    const initial = draftFromBanner(banner());
    expect(initial.startsAt).toBe("2026-12-12T10:00:00");
    expect(draftUpdatePayload(initial, initial, "team_manager", 3).ends_at).toBe("2026-12-19T12:30:00.000Z");
  });
});

describe("teamBannerServerErrors", () => {
  const path = "Use a page path in this app, such as /dashboard/leads.";
  const issues = [
    { field: "cta_path", message: path },
    { field: "team_ids.0", message: "Input should be a valid UUID" },
    { field: "video_media_id", message: "Choose a video you uploaded and that passed checks." },
    { field: "unknown", message: "Something else." },
    { field: "expected_version", message: "Input should be a valid integer" },
  ];

  it("puts located 422 issues under their inputs and keeps every other one", () => {
    expect(teamBannerServerErrors({ error: path, issues }, () => true)).toEqual({
      cta_path: path,
      teams: "Input should be a valid UUID",
      media: "Choose a video you uploaded and that passed checks.",
      form: "Something else. Input should be a valid integer",
    });
  });

  it("keeps an issue for a hidden control in the form message", () => {
    const shown = (option: TeamBannerKindOption | undefined, choosesKind = false) => (field: DraftField) =>
      showsField(field, option, { choosesKind });
    const teams = { error: "Choose teams you manage in this department.", issues: [{ field: "team_ids", message: "Choose teams you manage in this department." }] };
    expect(teamBannerServerErrors(teams, shown(OPTIONS.team_manager))).toEqual({ teams: teams.error });
    expect(teamBannerServerErrors(teams, shown(OPTIONS.relationship_manager))).toEqual({ form: teams.error });
    const kind = { error: "Choose one.", issues: [{ field: "as_kind", message: "Choose one." }] };
    expect(teamBannerServerErrors(kind, shown(OPTIONS.team_manager, true))).toEqual({ kind: "Choose one." });
    expect(teamBannerServerErrors(kind, shown(OPTIONS.team_manager))).toEqual({ form: "Choose one." });
  });

  it("keeps a refusal without a field, such as a lost assignment, as the form message", () => {
    expect(teamBannerServerErrors({ error: "You do not hold that assignment." }, () => true)).toEqual({
      form: "You do not hold that assignment.",
    });
  });
});
