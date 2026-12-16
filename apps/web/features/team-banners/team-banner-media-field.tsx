"use client";

import * as React from "react";
import { CheckCircle2, Loader2, XCircle } from "lucide-react";

import { FieldError, RequiredIndicator } from "@/components/ui/field-error";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { isAllowedAssetUrl } from "@/lib/allowed-asset-url";
import { youtubeIdFromLink } from "@/lib/banner-cta";
import type { MediaSource } from "@/lib/team-banners";
import {
  TEAM_BANNER_IMAGE_ACCEPT,
  TEAM_BANNER_VIDEO_ACCEPT,
  TEAM_BANNER_VIDEO_MAX_SECONDS,
  uploadTeamBannerMedia,
  type UploadStage,
} from "@/lib/team-banners-api";

export type UploadedMedia = { id: string; url: string | null };

type UploadState =
  | { stage: "idle" }
  | { stage: UploadStage; kind: "image" | "video" }
  | { stage: "ready"; kind: "image" | "video" }
  | { stage: "error"; kind: "image" | "video"; message: string; rejected: boolean };

const SOURCES: { value: MediaSource; label: string }[] = [
  { value: "image", label: "Image" },
  { value: "video", label: "MP4 video" },
  { value: "youtube", label: "YouTube link" },
];

export function uploadStatusText(state: UploadState): string {
  switch (state.stage) {
    case "idle":
      return "";
    case "checking":
      return "Checking the video length…";
    case "uploading":
      return "Uploading…";
    case "processing":
      return state.kind === "video"
        ? "Checking and preparing the video. This can take up to a minute…"
        : "Checking the image…";
    case "ready":
      return state.kind === "video" ? "Video uploaded and checked." : "Image uploaded and checked.";
    case "error":
      return state.rejected ? `Rejected: ${state.message}` : state.message;
  }
}

/**
 * One media source for a team banner: an uploaded image, an uploaded MP4 of up
 * to 60 seconds, or a YouTube link. Uploads go to private storage, are checked
 * by the API, and only then become usable (the status says which step is running).
 */
export function TeamBannerMediaField({
  idPrefix,
  source,
  onSourceChange,
  image,
  video,
  onUploaded,
  youtubeUrl,
  onYoutubeUrlChange,
  onBusyChange,
  error,
  disabled = false,
}: {
  idPrefix: string;
  source: MediaSource;
  onSourceChange: (source: MediaSource) => void;
  image: UploadedMedia;
  video: UploadedMedia;
  onUploaded: (kind: "image" | "video", media: UploadedMedia) => void;
  youtubeUrl: string;
  onYoutubeUrlChange: (value: string) => void;
  onBusyChange?: (busy: boolean) => void;
  error?: string;
  disabled?: boolean;
}) {
  const [upload, setUpload] = React.useState<UploadState>({ stage: "idle" });
  const mounted = React.useRef(true);
  React.useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const busy = upload.stage === "checking" || upload.stage === "uploading" || upload.stage === "processing";
  const errorId = `${idPrefix}-media-error`;
  const statusId = `${idPrefix}-upload-status`;
  const helpId = `${idPrefix}-media-help`;

  async function choose(kind: "image" | "video", event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    // Clear the input so choosing the same file again retries it.
    event.target.value = "";
    if (!file) return;
    onBusyChange?.(true);
    const result = await uploadTeamBannerMedia(file, kind, {
      onStage: (stage) => {
        if (mounted.current) setUpload({ stage, kind });
      },
    });
    if (!mounted.current) return;
    onBusyChange?.(false);
    if (result.ok) {
      setUpload({ stage: "ready", kind });
      onUploaded(kind, { id: result.media.id, url: result.media.preview_url });
    } else {
      setUpload({ stage: "error", kind, message: result.error, rejected: Boolean(result.rejected) });
    }
  }

  const describedBy = [helpId, error ? errorId : null].filter(Boolean).join(" ");
  const youtubeId = youtubeIdFromLink(youtubeUrl);
  const status = upload.stage !== "idle" && upload.kind === source ? uploadStatusText(upload) : "";
  const current = source === "image" ? image : source === "video" ? video : null;
  const previewUrl = current?.url && isAllowedAssetUrl(current.url) ? current.url : null;

  return (
    <fieldset
      id={`${idPrefix}-media`}
      tabIndex={-1}
      aria-describedby={describedBy}
      className="min-w-0 space-y-3 rounded-xl border border-border p-4 focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <legend className="px-1 text-sm font-semibold text-text-primary">
        Media
        <RequiredIndicator />
      </legend>
      <p id={helpId} className="text-xs leading-5 text-text-secondary">
        One image, one MP4 of up to {TEAM_BANNER_VIDEO_MAX_SECONDS} seconds, or one YouTube link. Videos fill the
        banner and play to the end before the next banner shows. Images: JPEG, PNG or WebP up to 5 MB; a 16:9 image
        fills the frame. MP4s up to 20 MB.
      </p>
      <RadioGroup
        value={source}
        onValueChange={(value) => onSourceChange(value as MediaSource)}
        disabled={disabled || busy}
        aria-label="Media type"
        className="flex flex-wrap gap-2"
      >
        {SOURCES.map((option) => (
          <Label
            key={option.value}
            htmlFor={`${idPrefix}-source-${option.value}`}
            className="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-border px-3 font-normal has-[[data-state=checked]]:border-brand-blue has-[[data-state=checked]]:bg-loans-soft"
          >
            <RadioGroupItem id={`${idPrefix}-source-${option.value}`} value={option.value} />
            {option.label}
          </Label>
        ))}
      </RadioGroup>

      {source === "youtube" ? (
        <div className="grid gap-1.5">
          <Label htmlFor={`${idPrefix}-youtube`}>YouTube link</Label>
          <Input
            id={`${idPrefix}-youtube`}
            type="url"
            inputMode="url"
            maxLength={300}
            value={youtubeUrl}
            disabled={disabled}
            placeholder="https://www.youtube.com/watch?v=..."
            onChange={(event) => onYoutubeUrlChange(event.target.value)}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? errorId : undefined}
          />
          <p className="text-xs text-text-secondary">
            {youtubeId
              ? "Video found. It loads from YouTube only when someone presses play."
              : "Paste the link from the YouTube Share button."}
          </p>
        </div>
      ) : (
        <div className="grid gap-1.5">
          <Label htmlFor={`${idPrefix}-file-${source}`}>{source === "image" ? "Image file" : "MP4 file"}</Label>
          <Input
            key={source}
            id={`${idPrefix}-file-${source}`}
            type="file"
            accept={source === "image" ? TEAM_BANNER_IMAGE_ACCEPT : TEAM_BANNER_VIDEO_ACCEPT}
            disabled={disabled || busy}
            onChange={(event) => void choose(source, event)}
            aria-invalid={error ? true : undefined}
            aria-describedby={[statusId, error ? errorId : null].filter(Boolean).join(" ")}
          />
          <p id={statusId} role="status" aria-live="polite" className="flex min-h-5 items-center gap-1.5 text-sm">
            {busy ? <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" /> : null}
            {upload.stage === "ready" && upload.kind === source ? (
              <CheckCircle2 className="h-4 w-4 text-success" aria-hidden="true" />
            ) : null}
            {upload.stage === "error" && upload.kind === source ? (
              <XCircle className="h-4 w-4 text-destructive" aria-hidden="true" />
            ) : null}
            <span className={upload.stage === "error" ? "text-destructive" : "text-text-secondary"}>
              {status || (current?.id ? (source === "image" ? "Current image." : "Current video.") : "")}
            </span>
          </p>
          {previewUrl ? (
            <div className="relative aspect-video w-full max-w-md overflow-hidden rounded-lg border border-border bg-muted">
              {source === "image" ? (
                // Short-lived signed preview on the asset origin.
                // eslint-disable-next-line @next/next/no-img-element
                <img src={previewUrl} alt="Preview of the banner image" className="absolute inset-0 h-full w-full object-contain" />
              ) : (
                <video
                  src={previewUrl}
                  controls
                  muted
                  playsInline
                  preload="metadata"
                  aria-label="Preview of the banner video"
                  className="absolute inset-0 h-full w-full bg-black object-cover"
                />
              )}
            </div>
          ) : null}
        </div>
      )}
      <FieldError id={errorId}>{error}</FieldError>
    </fieldset>
  );
}
