"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { FieldError, RequiredIndicator } from "@/components/ui/field-error";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Textarea } from "@/components/ui/textarea";
import {
  AUDIENCE_ROLE_LABEL,
  BANNER_LINE_LABEL,
  BODY_MAX,
  CREATOR_KIND_LABEL,
  CTA_LABEL_MAX,
  CTA_PATH_MAX,
  TITLE_MAX,
  approvalHelp,
  audienceHelp,
  draftFromBanner,
  draftPayload,
  draftUpdatePayload,
  emptyDraft,
  firstErrorField,
  isSubAdminKind,
  optionFor,
  showsField,
  teamBannerServerErrors,
  validateDraft,
  type DraftErrors,
  type DraftField,
  type TeamBannerDraft,
} from "@/lib/team-banners";
import {
  createTeamBanner,
  updateTeamBanner,
  type BannerLine,
  type CreatorKind,
  type TeamBanner,
  type TeamBannerKindOption,
} from "@/lib/team-banners-api";
import { cn } from "@/lib/utils";

import { TeamBannerMediaField, type UploadedMedia } from "./team-banner-media-field";

const SELECT_CLASS =
  "h-10 w-full min-w-0 rounded-lg border border-input bg-surface px-3 text-base shadow-xs outline-none max-sm:min-h-11 md:text-sm focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 aria-invalid:border-destructive disabled:opacity-50";
const GROUP_CLASS = "min-w-0 space-y-4 rounded-xl border border-border bg-muted/20 p-4 sm:p-5";
const LEGEND_CLASS = "px-1 text-sm font-semibold text-text-primary";

// The element each error field focuses (fieldsets carry tabIndex -1).
const FIELD_TARGET: Record<DraftField, string> = {
  kind: "kind",
  line: "line",
  roles: "roles",
  teams: "teams",
  title: "title",
  body: "body",
  cta_path: "cta-path",
  cta_label: "cta-label",
  media: "media",
  starts_at: "starts-at",
  ends_at: "ends-at",
};

function describedBy(error: string | undefined, id: string, extra?: string): string | undefined {
  return [error ? id : null, extra ?? null].filter(Boolean).join(" ") || undefined;
}

function invalid(error: string | undefined, id: string, extra?: string) {
  return { "aria-invalid": error ? (true as const) : undefined, "aria-describedby": describedBy(error, id, extra) };
}

function toggle<T>(values: readonly T[], value: T, on: boolean): T[] {
  return on ? (values.includes(value) ? [...values] : [...values, value]) : values.filter((item) => item !== value);
}

function initialMedia(banner: TeamBanner | undefined, kind: "image" | "video"): UploadedMedia {
  if (!banner || banner.media_kind !== kind) return { id: "", url: null };
  return { id: (kind === "image" ? banner.image_media_id : banner.video_media_id) ?? "", url: banner.media_url };
}

/**
 * Create a team banner, or edit one still waiting for approval.
 *
 * The audience controls follow the kind the caller holds (GET options): the
 * Main Admin may narrow by role and department, an Additional Admin by
 * department, a Team Manager picks a department and optionally some teams, a
 * Relationship Manager picks a department. The API re-reads the hierarchy and
 * rejects anything outside it.
 */
export function TeamBannerForm({
  idPrefix,
  kinds,
  banner,
  onSaved,
  onConflict,
  onCancel,
}: {
  idPrefix: string;
  kinds: readonly TeamBannerKindOption[];
  /** A pending banner to edit; omitted to create one. */
  banner?: TeamBanner;
  onSaved: (banner: TeamBanner, mode: "created" | "updated") => void;
  /** Edit only: the banner changed since it was opened (409). */
  onConflict?: (message: string) => void;
  onCancel?: () => void;
}) {
  const initial = React.useMemo(() => (banner ? draftFromBanner(banner) : emptyDraft(kinds)), [banner, kinds]);
  const [draft, setDraft] = React.useState<TeamBannerDraft>(initial);
  const [errors, setErrors] = React.useState<DraftErrors>({});
  const [busy, setBusy] = React.useState(false);
  const [uploading, setUploading] = React.useState(false);
  const [image, setImage] = React.useState<UploadedMedia>(() => initialMedia(banner, "image"));
  const [video, setVideo] = React.useState<UploadedMedia>(() => initialMedia(banner, "video"));
  const [focusField, setFocusField] = React.useState<DraftField | undefined>();
  const [formKey, setFormKey] = React.useState(0);

  const option = optionFor(kinds, draft.kind);
  const choosesKind = !banner && kinds.length > 1;
  const id = (name: string) => `${idPrefix}-${name}`;

  // Focus the first invalid field once its error has rendered.
  React.useEffect(() => {
    if (!focusField) return;
    document.getElementById(id(FIELD_TARGET[focusField]))?.focus();
    setFocusField(undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusField]);

  function update<K extends keyof TeamBannerDraft>(key: K, value: TeamBannerDraft[K], field?: DraftField) {
    setDraft((current) => ({ ...current, [key]: value }));
    if (field) setErrors((current) => ({ ...current, [field]: undefined, form: undefined }));
  }

  function chooseKind(kind: CreatorKind) {
    const next = optionFor(kinds, kind);
    setDraft((current) => ({
      ...current,
      kind,
      line: next?.lines?.length === 1 ? next.lines[0] : "",
      roles: [],
      teamIds: [],
    }));
    setErrors((current) => ({ ...current, kind: undefined, line: undefined, roles: undefined, teams: undefined }));
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || uploading) return;
    const found = validateDraft(draft, option);
    setErrors(found);
    const first = firstErrorField(found);
    if (first || !option) {
      setFocusField(first);
      return;
    }
    setBusy(true);
    const result = banner
      ? await updateTeamBanner(banner.id, draftUpdatePayload(draft, initial, option.kind, banner.version))
      : await createTeamBanner(draftPayload(draft, option.kind));
    setBusy(false);
    if (!result.ok) {
      if (banner && result.status === 409) {
        onConflict?.(result.error);
        return;
      }
      const mapped = teamBannerServerErrors(result, (field) => showsField(field, option, { choosesKind }));
      setErrors(mapped);
      setFocusField(firstErrorField(mapped));
      return;
    }
    if (!banner) {
      setDraft(emptyDraft(kinds));
      setImage({ id: "", url: null });
      setVideo({ id: "", url: null });
      setFormKey((key) => key + 1);
    }
    onSaved(result.data, banner ? "updated" : "created");
  }

  if (banner && !option) {
    return (
      <p role="note" className="rounded-lg border border-border bg-muted/40 px-3 py-2 text-sm">
        You no longer hold the {CREATOR_KIND_LABEL[banner.creator_kind]} assignment this banner is from, so it cannot be
        edited. You can still withdraw it.
      </p>
    );
  }

  const lines: readonly BannerLine[] = option?.lines ?? ["loans", "real_estate"];
  const lineRequired = option ? isSubAdminKind(option.kind) : false;
  // Team Manager and RM banners wait for approval (before a kind is chosen, a
  // Sub Admin holds only those kinds).
  const sendsForApproval = option ? isSubAdminKind(option.kind) : kinds.every((kind) => isSubAdminKind(kind.kind));

  return (
    <form key={formKey} noValidate onSubmit={(event) => void submit(event)} className="grid gap-5" aria-label={banner ? "Edit team banner" : "New team banner"}>
      {choosesKind ? (
        <fieldset id={id("kind")} tabIndex={-1} className={cn(GROUP_CLASS, "focus:outline-none")} aria-describedby={errors.kind ? id("kind-error") : undefined}>
          <legend className={LEGEND_CLASS}>
            Send this banner as
            <RequiredIndicator />
          </legend>
          <RadioGroup
            value={draft.kind}
            onValueChange={(value) => chooseKind(value as CreatorKind)}
            aria-label="Send this banner as"
            {...invalid(errors.kind, id("kind-error"))}
            className="flex flex-wrap gap-2"
          >
            {kinds.map((kindOption) => (
              <Label
                key={kindOption.kind}
                htmlFor={id(`kind-${kindOption.kind}`)}
                className="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-border bg-card px-3 font-normal has-[[data-state=checked]]:border-brand-blue has-[[data-state=checked]]:bg-loans-soft"
              >
                <RadioGroupItem id={id(`kind-${kindOption.kind}`)} value={kindOption.kind} />
                {CREATOR_KIND_LABEL[kindOption.kind]}
              </Label>
            ))}
          </RadioGroup>
          <FieldError id={id("kind-error")}>{errors.kind}</FieldError>
        </fieldset>
      ) : null}

      {option ? (
        <fieldset className={GROUP_CLASS} aria-describedby={id("audience-help")}>
          <legend className={LEGEND_CLASS}>Who sees it</legend>
          <p id={id("audience-help")} className="text-xs leading-5 text-text-secondary">
            {audienceHelp(option.kind)}
          </p>
          <div className="grid gap-1.5 sm:max-w-sm">
            <Label htmlFor={id("line")}>
              Department{lineRequired ? <RequiredIndicator /> : " (optional)"}
            </Label>
            <select
              id={id("line")}
              className={SELECT_CLASS}
              value={draft.line}
              onChange={(event) => update("line", event.target.value as BannerLine | "", "line")}
              {...invalid(errors.line, id("line-error"))}
            >
              <option value="">{lineRequired ? "Choose a department" : "All departments"}</option>
              {lines.map((line) => (
                <option key={line} value={line}>
                  {BANNER_LINE_LABEL[line]}
                </option>
              ))}
            </select>
            <FieldError id={id("line-error")}>{errors.line}</FieldError>
          </div>

          {option.kind === "main_admin" && option.audience_roles.length ? (
            <fieldset id={id("roles")} tabIndex={-1} className="space-y-2 focus:outline-none" aria-describedby={describedBy(errors.roles, id("roles-error"), id("roles-help"))}>
              <legend className="text-sm font-medium text-text-primary">Roles (optional)</legend>
              <p id={id("roles-help")} className="text-xs text-text-secondary">
                Leave every role unticked to reach everyone.
              </p>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {option.audience_roles.map((role) => (
                  <Label key={role} className="flex min-h-9 cursor-pointer items-center gap-2 font-normal">
                    <Checkbox
                      checked={draft.roles.includes(role)}
                      aria-invalid={errors.roles ? true : undefined}
                      onCheckedChange={(checked) => update("roles", toggle(draft.roles, role, checked === true), "roles")}
                    />
                    {AUDIENCE_ROLE_LABEL[role]}
                  </Label>
                ))}
              </div>
              <FieldError id={id("roles-error")}>{errors.roles}</FieldError>
            </fieldset>
          ) : null}

          {option.kind === "team_manager" ? (
            <fieldset id={id("teams")} tabIndex={-1} className="space-y-2 focus:outline-none" aria-describedby={describedBy(errors.teams, id("teams-error"), id("teams-help"))}>
              <legend className="text-sm font-medium text-text-primary">Teams (optional)</legend>
              <p id={id("teams-help")} className="text-xs text-text-secondary">
                {option.teams.length
                  ? `Leave every team unticked to reach all the teams you manage in this department.${
                      lines.length > 1 ? " Tick only teams in the department chosen above." : ""
                    }`
                  : "You do not manage a team yet, so this banner reaches nobody until you do."}
              </p>
              {option.teams.length ? (
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {option.teams.map((team) => (
                    <Label key={team.id} className="flex min-h-9 cursor-pointer items-center gap-2 font-normal [overflow-wrap:anywhere]">
                      <Checkbox
                        checked={draft.teamIds.includes(team.id)}
                        aria-invalid={errors.teams ? true : undefined}
                        onCheckedChange={(checked) => update("teamIds", toggle(draft.teamIds, team.id, checked === true), "teams")}
                      />
                      {team.name}
                    </Label>
                  ))}
                </div>
              ) : null}
              <FieldError id={id("teams-error")}>{errors.teams}</FieldError>
            </fieldset>
          ) : null}
        </fieldset>
      ) : null}

      <fieldset className={GROUP_CLASS} disabled={!option}>
        <legend className={LEGEND_CLASS}>Banner</legend>
        <div className="grid gap-1.5">
          <Label htmlFor={id("title")}>
            Title
            <RequiredIndicator />
          </Label>
          <Input
            id={id("title")}
            value={draft.title}
            maxLength={TITLE_MAX}
            onChange={(event) => update("title", event.target.value, "title")}
            {...invalid(errors.title, id("title-error"), id("title-count"))}
          />
          <p id={id("title-count")} className="text-xs text-text-secondary">
            {draft.title.length}/{TITLE_MAX} characters
          </p>
          <FieldError id={id("title-error")}>{errors.title}</FieldError>
        </div>
        <div className="grid gap-1.5">
          <Label htmlFor={id("body")}>Message (optional)</Label>
          <Textarea
            id={id("body")}
            rows={3}
            value={draft.body}
            maxLength={BODY_MAX}
            onChange={(event) => update("body", event.target.value, "body")}
            {...invalid(errors.body, id("body-error"), id("body-count"))}
          />
          <p id={id("body-count")} className="text-xs text-text-secondary">
            {draft.body.length}/{BODY_MAX} characters
          </p>
          <FieldError id={id("body-error")}>{errors.body}</FieldError>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="grid content-start gap-1.5">
            <Label htmlFor={id("cta-label")}>Button label (optional)</Label>
            <Input
              id={id("cta-label")}
              value={draft.ctaLabel}
              maxLength={CTA_LABEL_MAX}
              placeholder="Open leads"
              onChange={(event) => update("ctaLabel", event.target.value, "cta_label")}
              {...invalid(errors.cta_label, id("cta-label-error"))}
            />
            <FieldError id={id("cta-label-error")}>{errors.cta_label}</FieldError>
          </div>
          <div className="grid content-start gap-1.5">
            <Label htmlFor={id("cta-path")}>Button page (optional)</Label>
            <Input
              id={id("cta-path")}
              value={draft.ctaPath}
              maxLength={CTA_PATH_MAX}
              placeholder="/dashboard/leads"
              onChange={(event) => update("ctaPath", event.target.value, "cta_path")}
              {...invalid(errors.cta_path, id("cta-path-error"), id("cta-path-help"))}
            />
            <p id={id("cta-path-help")} className="text-xs text-text-secondary">
              A page in this app, starting with /.
            </p>
            <FieldError id={id("cta-path-error")}>{errors.cta_path}</FieldError>
          </div>
        </div>
      </fieldset>

      <TeamBannerMediaField
        idPrefix={idPrefix}
        source={draft.source}
        onSourceChange={(source) => update("source", source, "media")}
        image={image}
        video={video}
        onUploaded={(kind, media) => {
          if (kind === "image") {
            setImage(media);
            update("imageMediaId", media.id, "media");
          } else {
            setVideo(media);
            update("videoMediaId", media.id, "media");
          }
        }}
        youtubeUrl={draft.youtubeUrl}
        onYoutubeUrlChange={(value) => update("youtubeUrl", value, "media")}
        onBusyChange={setUploading}
        error={errors.media}
        disabled={!option}
      />

      <fieldset className={GROUP_CLASS} disabled={!option}>
        <legend className={LEGEND_CLASS}>Schedule (India Standard Time)</legend>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="grid content-start gap-1.5">
            <Label htmlFor={id("starts-at")}>
              Starts
              <RequiredIndicator />
            </Label>
            <Input
              id={id("starts-at")}
              type="datetime-local"
              value={draft.startsAt}
              onChange={(event) => update("startsAt", event.target.value, "starts_at")}
              {...invalid(errors.starts_at, id("starts-at-error"))}
            />
            <FieldError id={id("starts-at-error")}>{errors.starts_at}</FieldError>
          </div>
          <div className="grid content-start gap-1.5">
            <Label htmlFor={id("ends-at")}>
              Ends
              <RequiredIndicator />
            </Label>
            <Input
              id={id("ends-at")}
              type="datetime-local"
              value={draft.endsAt}
              onChange={(event) => update("endsAt", event.target.value, "ends_at")}
              {...invalid(errors.ends_at, id("ends-at-error"))}
            />
            <FieldError id={id("ends-at-error")}>{errors.ends_at}</FieldError>
          </div>
        </div>
        <p className="text-xs text-text-secondary">A banner can run for up to 366 days.</p>
      </fieldset>

      {errors.form ? (
        <p role="alert" className="text-sm text-destructive">
          {errors.form}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={!option || busy || uploading}>
          {busy ? "Saving…" : banner ? "Save changes" : sendsForApproval ? "Send for approval" : "Publish banner"}
        </Button>
        {onCancel ? (
          <Button type="button" variant="outline" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
        ) : null}
        {option ? <p className="min-w-0 flex-1 text-sm text-text-secondary">{approvalHelp(option.kind)}</p> : null}
      </div>
    </form>
  );
}
