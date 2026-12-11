import type { ApiValidationIssue } from "@/lib/api/client";
import { youtubeIdFromLink } from "@/lib/banner-cta";
import { instantFromIST, timeInputIST } from "@/lib/media-time";
import { isSafeLocalHref } from "@/lib/safe-local-href";
import type {
  AudienceRole,
  BannerLine,
  CreatorKind,
  TeamBanner,
  TeamBannerCreate,
  TeamBannerKindOption,
  TeamBannerUpdate,
} from "@/lib/team-banners-api";

// Pure rules for the team banner screens. Every rule here is re-checked by the
// API, which also decides who may author, review and see each banner.

export const CREATOR_KIND_LABEL: Record<CreatorKind, string> = {
  main_admin: "Main Admin",
  admin: "Admin",
  team_manager: "Team Manager",
  relationship_manager: "Relationship Manager",
};

export const AUDIENCE_ROLE_LABEL: Record<AudienceRole, string> = {
  admin: "Additional Admins",
  sub_admin: "Sub Admins",
  telecaller: "Telecallers",
  employee: "Officers",
  agent: "Agents",
};

export const BANNER_LINE_LABEL: Record<BannerLine, string> = {
  loans: "Loans",
  real_estate: "Real Estate",
};

export const TITLE_MAX = 80;
export const BODY_MAX = 200;
export const CTA_PATH_MAX = 300;
export const CTA_LABEL_MAX = 40;
export const NOTE_MAX = 240;
export const MAX_WINDOW_DAYS = 366;

export function isSubAdminKind(kind: CreatorKind | ""): kind is "team_manager" | "relationship_manager" {
  return kind === "team_manager" || kind === "relationship_manager";
}

/** Who sees a banner of this kind, in the creator's words. */
export function audienceHelp(kind: CreatorKind): string {
  switch (kind) {
    case "main_admin":
      return "Everyone in the staff hierarchy and every Agent, unless you narrow it by role or department. Clients never see team banners.";
    case "admin":
      return "The Sub Admins you supervise, the members of their teams and the Agents they look after as Relationship Manager.";
    case "team_manager":
      return "The Telecallers and Officers in the teams you manage in the chosen department.";
    case "relationship_manager":
      return "The Agents assigned to you as Relationship Manager in the chosen department.";
  }
}

/** What happens after saving, shown beside the submit button. */
export function approvalHelp(kind: CreatorKind): string {
  return isSubAdminKind(kind)
    ? "Sent to your supervising Admin or the Main Admin for approval. Once approved it goes live at the start time."
    : "Goes live at the start time. Admin banners do not need approval.";
}

export type StatusTone = "neutral" | "info" | "warning" | "success" | "danger";
export type TeamBannerStatusView = { label: string; tone: StatusTone };

/** A creator's view of where their banner stands right now. */
export function teamBannerStatus(
  banner: Pick<TeamBanner, "status" | "starts_at" | "ends_at">,
  now = Date.now(),
): TeamBannerStatusView {
  switch (banner.status) {
    case "pending_approval":
      return Date.parse(banner.ends_at) <= now
        ? { label: "Expired before approval", tone: "neutral" }
        : { label: "Pending approval", tone: "warning" };
    case "rejected":
      return { label: "Rejected", tone: "danger" };
    case "withdrawn":
      return { label: "Withdrawn", tone: "neutral" };
    case "approved":
      if (Date.parse(banner.ends_at) <= now) return { label: "Ended", tone: "neutral" };
      if (Date.parse(banner.starts_at) > now) return { label: "Scheduled", tone: "info" };
      return { label: "Live", tone: "success" };
  }
}

function joinNames(names: readonly string[]): string {
  if (names.length <= 1) return names[0] ?? "";
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/** One line describing who a banner is for. */
export function audienceSummary(
  banner: Pick<TeamBanner, "creator_kind" | "business_line" | "audience_roles" | "teams">,
  perspective: "creator" | "reviewer" = "creator",
): string {
  const line = banner.business_line ? ` · ${BANNER_LINE_LABEL[banner.business_line]}` : "";
  const own = perspective === "creator" ? "your" : "their";
  switch (banner.creator_kind) {
    case "main_admin": {
      const roles = banner.audience_roles?.length
        ? joinNames(banner.audience_roles.map((role) => AUDIENCE_ROLE_LABEL[role]))
        : "Everyone";
      return `${roles}${line}`;
    }
    case "admin":
      return `${perspective === "creator" ? "Your" : "Their"} Sub Admins, their teams and their Agents${line}`;
    case "team_manager": {
      const teams = banner.teams?.length
        ? `Teams: ${joinNames(banner.teams.map((team) => team.name))}`
        : `All ${own} teams`;
      return `${teams}${line}`;
    }
    case "relationship_manager":
      return `${perspective === "creator" ? "Your" : "Their"} Agents${line}`;
  }
}

const IST_FORMAT = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Kolkata",
});

export function formatIST(iso: string): string {
  const time = Date.parse(iso);
  return Number.isNaN(time) ? "—" : `${IST_FORMAT.format(time)} IST`;
}

export function windowLabel(banner: Pick<TeamBanner, "starts_at" | "ends_at">): string {
  return `${formatIST(banner.starts_at)} to ${formatIST(banner.ends_at)}`;
}

// ---------------------------------------------------------------------------
// Authoring draft
// ---------------------------------------------------------------------------

export type MediaSource = "image" | "video" | "youtube";

export type TeamBannerDraft = {
  kind: CreatorKind | "";
  line: BannerLine | "";
  roles: AudienceRole[];
  /** Empty means every team the Team Manager manages in the department. */
  teamIds: string[];
  title: string;
  body: string;
  ctaPath: string;
  ctaLabel: string;
  source: MediaSource;
  imageMediaId: string;
  videoMediaId: string;
  youtubeUrl: string;
  /** datetime-local values in India Standard Time. */
  startsAt: string;
  endsAt: string;
};

export type DraftField =
  | "kind"
  | "line"
  | "roles"
  | "teams"
  | "title"
  | "body"
  | "cta_path"
  | "cta_label"
  | "media"
  | "starts_at"
  | "ends_at";
export type DraftErrors = Partial<Record<DraftField | "form", string>>;

export function emptyDraft(kinds: readonly TeamBannerKindOption[]): TeamBannerDraft {
  const only = kinds.length === 1 ? kinds[0] : undefined;
  return {
    kind: only?.kind ?? "",
    line: only?.lines?.length === 1 ? only.lines[0] : "",
    roles: [],
    teamIds: [],
    title: "",
    body: "",
    ctaPath: "",
    ctaLabel: "",
    source: "image",
    imageMediaId: "",
    videoMediaId: "",
    youtubeUrl: "",
    startsAt: "",
    endsAt: "",
  };
}

export function draftFromBanner(banner: TeamBanner): TeamBannerDraft {
  return {
    kind: banner.creator_kind,
    line: banner.business_line ?? "",
    roles: banner.audience_roles ?? [],
    teamIds: banner.teams?.map((team) => team.id) ?? [],
    title: banner.title,
    body: banner.body ?? "",
    ctaPath: banner.cta_path ?? "",
    ctaLabel: banner.cta_label ?? "",
    source: banner.media_kind,
    imageMediaId: banner.image_media_id ?? "",
    videoMediaId: banner.video_media_id ?? "",
    youtubeUrl: banner.youtube_video_id ? `https://www.youtube.com/watch?v=${banner.youtube_video_id}` : "",
    startsAt: timeInputIST(banner.starts_at),
    endsAt: timeInputIST(banner.ends_at),
  };
}

/** The option for the draft's kind, or undefined while none is chosen. */
export function optionFor(
  kinds: readonly TeamBannerKindOption[],
  kind: CreatorKind | "",
): TeamBannerKindOption | undefined {
  return kinds.find((option) => option.kind === kind);
}

/** Browser checks before sending; the API re-checks every one. */
export function validateDraft(
  draft: TeamBannerDraft,
  option: TeamBannerKindOption | undefined,
  now = Date.now(),
): DraftErrors {
  const errors: DraftErrors = {};
  if (!option) {
    errors.kind = "Choose whether this banner is from you as Team Manager or as Relationship Manager.";
    return errors;
  }
  if (isSubAdminKind(option.kind) && !draft.line) errors.line = "Choose the department this banner is for.";
  if (!draft.title.trim()) errors.title = "Enter a title.";
  else if (draft.title.trim().length > TITLE_MAX) errors.title = `Keep the title to ${TITLE_MAX} characters.`;
  if (draft.body.trim().length > BODY_MAX) errors.body = `Keep the message to ${BODY_MAX} characters.`;
  const ctaPath = draft.ctaPath.trim();
  const ctaLabel = draft.ctaLabel.trim();
  if (ctaPath && !isSafeLocalHref(ctaPath)) {
    errors.cta_path = "Use a page path in this app, such as /dashboard/leads.";
  } else if (ctaLabel && !ctaPath) {
    errors.cta_path = "A button needs both a page path and a label.";
  }
  if (ctaPath && !ctaLabel) errors.cta_label = "A button needs both a page path and a label.";
  if (draft.source === "image" && !draft.imageMediaId) errors.media = "Upload an image.";
  if (draft.source === "video" && !draft.videoMediaId) errors.media = "Upload an MP4 video.";
  if (draft.source === "youtube" && !youtubeIdFromLink(draft.youtubeUrl)) {
    errors.media = "Paste a YouTube video link, such as https://www.youtube.com/watch?v=…";
  }
  const start = draft.startsAt ? Date.parse(`${draft.startsAt}+05:30`) : Number.NaN;
  const end = draft.endsAt ? Date.parse(`${draft.endsAt}+05:30`) : Number.NaN;
  if (Number.isNaN(start)) errors.starts_at = "Choose when the banner starts.";
  if (Number.isNaN(end)) errors.ends_at = "Choose when the banner ends.";
  else if (!Number.isNaN(start) && end <= start) errors.ends_at = "The end must be after the start.";
  else if (!Number.isNaN(start) && end - start > MAX_WINDOW_DAYS * 86_400_000) {
    errors.ends_at = `A banner can run for at most ${MAX_WINDOW_DAYS} days.`;
  } else if (end <= now) errors.ends_at = "The end must be in the future.";
  return errors;
}

function mediaFields(draft: TeamBannerDraft) {
  return {
    image_media_id: draft.source === "image" ? draft.imageMediaId || null : null,
    video_media_id: draft.source === "video" ? draft.videoMediaId || null : null,
    youtube_url: draft.source === "youtube" ? draft.youtubeUrl.trim() || null : null,
  };
}

function audienceFields(draft: TeamBannerDraft, kind: CreatorKind) {
  return {
    business_line: draft.line || null,
    audience_roles: kind === "main_admin" && draft.roles.length ? draft.roles : null,
    team_ids: kind === "team_manager" && draft.teamIds.length ? draft.teamIds : null,
  };
}

function copyFields(draft: TeamBannerDraft) {
  return {
    title: draft.title.trim(),
    body: draft.body.trim() || null,
    cta_path: draft.ctaPath.trim() || null,
    cta_label: draft.ctaLabel.trim() || null,
  };
}

function scheduleFields(draft: TeamBannerDraft) {
  // instantFromIST returns an ISO instant with its zone (Z); the API needs an
  // aware datetime. validateDraft has already required both values.
  return {
    starts_at: instantFromIST(draft.startsAt) ?? "",
    ends_at: instantFromIST(draft.endsAt) ?? "",
  };
}

/** The create body: exactly one media source and the audience fields this kind may send. */
export function draftPayload(draft: TeamBannerDraft, kind: CreatorKind): TeamBannerCreate {
  return {
    as_kind: isSubAdminKind(kind) ? kind : null,
    ...audienceFields(draft, kind),
    ...copyFields(draft),
    ...mediaFields(draft),
    ...scheduleFields(draft),
  };
}

export function mediaChanged(draft: TeamBannerDraft, initial: TeamBannerDraft): boolean {
  if (draft.source !== initial.source) return true;
  if (draft.source === "image") return draft.imageMediaId !== initial.imageMediaId;
  if (draft.source === "video") return draft.videoMediaId !== initial.videoMediaId;
  return youtubeIdFromLink(draft.youtubeUrl) !== youtubeIdFromLink(initial.youtubeUrl);
}

/**
 * The edit body for a pending banner. Media fields are sent only when the
 * media changed (the API keeps the current media otherwise, and replaces it
 * with exactly one source when any media field is sent).
 */
export function draftUpdatePayload(
  draft: TeamBannerDraft,
  initial: TeamBannerDraft,
  kind: CreatorKind,
  expectedVersion: number,
): TeamBannerUpdate {
  return {
    expected_version: expectedVersion,
    ...audienceFields(draft, kind),
    ...copyFields(draft),
    ...(mediaChanged(draft, initial) ? mediaFields(draft) : {}),
    ...scheduleFields(draft),
  };
}

// 422 issues located at a request field go under that input. The service's
// own rule messages arrive as a plain detail string, so the known ones are
// matched by their text; anything else stays a form-level message.
const SERVER_FIELDS: Record<string, DraftField> = {
  as_kind: "kind",
  business_line: "line",
  audience_roles: "roles",
  team_ids: "teams",
  title: "title",
  body: "body",
  cta_path: "cta_path",
  cta_label: "cta_label",
  image_media_id: "media",
  video_media_id: "media",
  youtube_url: "media",
  starts_at: "starts_at",
  ends_at: "ends_at",
};

const MESSAGE_FIELDS: readonly [RegExp, DraftField][] = [
  [/^Choose whether this banner is from you/, "kind"],
  [/^You do not hold that assignment/, "kind"],
  [/^Choose the department this banner is for/, "line"],
  [/^You do not hold this assignment in that department/, "line"],
  [/^Choose teams you manage in this department/, "teams"],
  [/^Choose each team once/, "teams"],
  [/^Choose each role once/, "roles"],
  [/^Add exactly one image, MP4 video or YouTube link/, "media"],
  [/^Choose an? (image|video) you uploaded/, "media"],
  [/^A button needs both a page path and a label/, "cta_label"],
  [/^The end must be/, "ends_at"],
  [/^A banner can run for at most/, "ends_at"],
  [/^Choose when the banner starts and ends/, "starts_at"],
  [/^Enter a title/, "title"],
];

export function teamBannerServerErrors(
  issues: readonly ApiValidationIssue[] | undefined,
  message: string,
): DraftErrors {
  const errors: DraftErrors = {};
  for (const issue of issues ?? []) {
    const field = SERVER_FIELDS[issue.field.split(".")[0] ?? ""];
    if (field) errors[field] ??= issue.message;
    else errors.form ??= issue.message;
  }
  if (!issues?.length) {
    const field = MESSAGE_FIELDS.find(([pattern]) => pattern.test(message))?.[1];
    if (field) errors[field] = message;
    else errors.form = message;
  }
  return errors;
}

/** The first field with an error, in the form's visual order. */
export const DRAFT_FIELD_ORDER: readonly DraftField[] = [
  "kind",
  "line",
  "roles",
  "teams",
  "title",
  "body",
  "cta_path",
  "cta_label",
  "media",
  "starts_at",
  "ends_at",
];

export function firstErrorField(errors: DraftErrors): DraftField | undefined {
  return DRAFT_FIELD_ORDER.find((field) => errors[field]);
}
