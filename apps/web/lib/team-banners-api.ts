import type { components } from "@contracts/generated/schema";

import { uploadFileToPresignedPost } from "@/lib/agent-application";
import { apiRequest, type ApiResponse } from "@/lib/api/client";
import { exceedsBannerVideoLength, readVideoDuration } from "@/lib/campaign-media-api";

// Team banners (round 5, items 2 and 3): hierarchy-targeted internal banners.
// The API (apps/api/app/api/v1/team_banners.py) re-reads the caller's live
// hierarchy on every call; nothing here is an access decision.

type Schemas = components["schemas"];
export type TeamBannerOptions = Schemas["TeamBannerOptions"];
export type TeamBannerKindOption = Schemas["TeamBannerKindOption"];
export type TeamBanner = Schemas["TeamBannerRead"];
export type TeamBannerReviewItem = Schemas["TeamBannerReviewItem"];
export type TeamBannerFeed = Schemas["TeamBannerFeed"];
export type TeamBannerFeedItem = Schemas["TeamBannerFeedItem"];
export type TeamBannerMedia = Schemas["TeamBannerMediaRead"];
export type TeamBannerCreate = Schemas["TeamBannerCreate"];
export type TeamBannerUpdate = Schemas["TeamBannerUpdate"];
export type TeamBannerTeam = Schemas["TeamBannerTeam"];
export type CreatorKind = TeamBannerKindOption["kind"];
export type AudienceRole = TeamBannerKindOption["audience_roles"][number];
export type BannerLine = NonNullable<TeamBannerCreate["business_line"]>;
export type MediaKind = TeamBannerFeedItem["media_kind"];
type UploadContentType = Schemas["TeamBannerUploadRequest"]["content_type"];

const BASE = "/api/v1/team-banners";
const path = (id: string, action = "") => `${BASE}/${encodeURIComponent(id)}${action}`;

export function getTeamBannerOptions(): Promise<ApiResponse<TeamBannerOptions>> {
  return apiRequest(`${BASE}/options`);
}

export function listMyTeamBanners(): Promise<ApiResponse<TeamBanner[]>> {
  return apiRequest(`${BASE}/mine`);
}

export function createTeamBanner(body: TeamBannerCreate): Promise<ApiResponse<TeamBanner>> {
  return apiRequest(BASE, { method: "POST", body });
}

export function updateTeamBanner(id: string, body: TeamBannerUpdate): Promise<ApiResponse<TeamBanner>> {
  return apiRequest(path(id), { method: "PATCH", body });
}

export function withdrawTeamBanner(id: string, expectedVersion: number): Promise<ApiResponse<TeamBanner>> {
  const body: Schemas["TeamBannerVersion"] = { expected_version: expectedVersion };
  return apiRequest(path(id, "/withdraw"), { method: "POST", body });
}

export function listTeamBannerReviews(): Promise<ApiResponse<TeamBannerReviewItem[]>> {
  return apiRequest(`${BASE}/review`);
}

export function decideTeamBanner(
  id: string,
  decision: { approve: boolean; expectedVersion: number; note?: string },
): Promise<ApiResponse<TeamBanner>> {
  const note = decision.note?.trim() ?? "";
  const body: Schemas["TeamBannerDecision"] = {
    expected_version: decision.expectedVersion,
    note: note || null,
  };
  return apiRequest(path(id, decision.approve ? "/approve" : "/reject"), { method: "POST", body });
}

export function getTeamBannerFeed(): Promise<ApiResponse<TeamBannerFeed>> {
  return apiRequest(`${BASE}/feed`);
}

// Upload limits mirror apps/api/app/schemas/team_banners.py; the API re-checks
// type, size, content and (for MP4) the 60-second cap after upload.
export const TEAM_BANNER_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;
export const TEAM_BANNER_IMAGE_ACCEPT = TEAM_BANNER_IMAGE_TYPES.join(",");
export const TEAM_BANNER_IMAGE_MAX_BYTES = 5 * 1024 * 1024;
export const TEAM_BANNER_VIDEO_ACCEPT = "video/mp4";
export const TEAM_BANNER_VIDEO_MAX_BYTES = 20 * 1024 * 1024;
export const TEAM_BANNER_VIDEO_MAX_SECONDS = 60;

export type UploadStage = "checking" | "uploading" | "processing";
export type UploadResult =
  | { ok: true; media: TeamBannerMedia }
  | { ok: false; error: string; rejected?: boolean };

/** Picks the problem with a chosen file before anything is uploaded. */
export function teamBannerFileError(file: File, kind: "image" | "video"): string | null {
  if (kind === "image") {
    if (!(TEAM_BANNER_IMAGE_TYPES as readonly string[]).includes(file.type)) {
      return "Choose a JPEG, PNG or WebP image.";
    }
    if (file.size > TEAM_BANNER_IMAGE_MAX_BYTES) return "Images can be at most 5 MB.";
  } else {
    if (file.type !== TEAM_BANNER_VIDEO_ACCEPT) return "Choose an MP4 video.";
    if (file.size > TEAM_BANNER_VIDEO_MAX_BYTES) return "Videos can be at most 20 MB.";
  }
  if (file.size < 1) return "This file is empty.";
  return null;
}

// Confirming an MP4 runs it through the isolated video processor inside the
// request, which can outlast the client's 15-second request timeout. A timeout
// (status 0) or "already being checked" (409) means the check is still running,
// so the confirmation is retried; it is idempotent once the media is active.
export const CONFIRM_ATTEMPTS = 10;
export const CONFIRM_RETRY_MS = 4000;
const STILL_CHECKING = "The file is still being checked. Wait a minute, then choose it again.";

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

export async function confirmTeamBannerMedia(
  mediaId: string,
  { wait = sleep, attempts = CONFIRM_ATTEMPTS }: { wait?: (ms: number) => Promise<void>; attempts?: number } = {},
): Promise<UploadResult> {
  const body: Schemas["TeamBannerMediaConfirm"] = { media_id: mediaId };
  for (let attempt = 1; ; attempt += 1) {
    const result = await apiRequest<TeamBannerMedia>(`${BASE}/media`, { method: "POST", body });
    if (result.ok) return { ok: true, media: result.data };
    const checking = result.status === 0 || result.status === 409;
    if (!checking) return { ok: false, error: result.error, rejected: result.status === 422 };
    if (attempt >= attempts) return { ok: false, error: STILL_CHECKING };
    await wait(CONFIRM_RETRY_MS);
  }
}

/**
 * Presign, upload, then confirm one banner image or MP4.
 *
 * An MP4 is first measured in the browser with the same 60-second pre-check
 * the campaign banner forms use, so an over-long video is never uploaded.
 */
export async function uploadTeamBannerMedia(
  file: File,
  kind: "image" | "video",
  {
    onStage,
    wait,
    readDuration = readVideoDuration,
  }: {
    onStage?: (stage: UploadStage) => void;
    wait?: (ms: number) => Promise<void>;
    readDuration?: (file: File) => Promise<number | null>;
  } = {},
): Promise<UploadResult> {
  const invalid = teamBannerFileError(file, kind);
  if (invalid) return { ok: false, error: invalid };
  if (kind === "video") {
    onStage?.("checking");
    if (exceedsBannerVideoLength(await readDuration(file))) {
      return {
        ok: false,
        error: `Videos can be up to ${TEAM_BANNER_VIDEO_MAX_SECONDS} seconds. Trim it or use a YouTube link instead.`,
      };
    }
  }
  onStage?.("uploading");
  const request: Schemas["TeamBannerUploadRequest"] = {
    content_type: file.type as UploadContentType,
    byte_size: file.size,
  };
  const presign = await apiRequest<Schemas["TeamBannerUploadResponse"]>(`${BASE}/media/upload-url`, {
    method: "POST",
    body: request,
  });
  if (!presign.ok) return { ok: false, error: presign.error };
  const uploaded = await uploadFileToPresignedPost(presign.data.upload_url, presign.data.fields, file);
  if (!uploaded.ok) {
    return { ok: false, error: "The upload did not finish. Check your connection and try again." };
  }
  onStage?.("processing");
  return confirmTeamBannerMedia(presign.data.media_id, { wait });
}
