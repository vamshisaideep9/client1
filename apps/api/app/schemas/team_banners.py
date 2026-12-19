"""Team banners (client feedback round 5, items 2 and 3)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.navigation import is_safe_internal_path
from app.core.youtube import extract_youtube_id
from app.schemas.field_issues import FieldIssue, located_errors

CreatorKind = Literal["main_admin", "admin", "team_manager", "relationship_manager"]
SubAdminKind = Literal["team_manager", "relationship_manager"]
AudienceRole = Literal["admin", "sub_admin", "telecaller", "employee", "agent"]
BannerLine = Literal["loans", "real_estate"]
TeamBannerStatus = Literal["pending_approval", "approved", "rejected", "withdrawn"]
MediaContentType = Literal["image/jpeg", "image/png", "image/webp", "video/mp4"]
MediaKind = Literal["image", "video", "youtube"]

IMAGE_MAX_BYTES = 5 * 1024 * 1024
VIDEO_MAX_BYTES = 20 * 1024 * 1024
MAX_WINDOW_DAYS = 366

Title = Annotated[str, Field(min_length=1, max_length=80)]
Body = Annotated[str, Field(max_length=200)]
CtaPath = Annotated[str, Field(max_length=300)]
CtaLabel = Annotated[str, Field(max_length=40)]
Note = Annotated[str, Field(max_length=240)]


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _youtube_id(value: str | None) -> str | None:
    value = _blank_to_none(value)
    return None if value is None else extract_youtube_id(value)


MEDIA_MESSAGE = "Add exactly one image, MP4 video or YouTube link."
BUTTON_MESSAGE = "A button needs both a page path and a label."


def missing_button_field(cta_path: str | None, cta_label: str | None) -> str | None:
    """The half of the button still to fill in, if only one half was given."""
    if (cta_path is None) == (cta_label is None):
        return None
    return "cta_path" if cta_path is None else "cta_label"


def _unique(values: list | None, message: str) -> list | None:
    if values is not None and len(set(values)) != len(values):
        raise ValueError(message)
    return values


class _BannerFields(BaseModel):
    """Shared field rules for creating and editing a banner."""

    model_config = ConfigDict(extra="forbid")

    @field_validator("title", check_fields=False)
    @classmethod
    def _title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Enter a title.")
        return value

    @field_validator("body", "cta_label", check_fields=False)
    @classmethod
    def _optional_text(cls, value: str | None) -> str | None:
        return _blank_to_none(value)

    @field_validator("cta_path", check_fields=False)
    @classmethod
    def _cta_path(cls, value: str | None) -> str | None:
        value = _blank_to_none(value)
        if value is not None and not is_safe_internal_path(value):
            raise ValueError("Use a page path in this app, such as /dashboard/leads.")
        return value

    @field_validator("youtube_url", check_fields=False)
    @classmethod
    def _youtube(cls, value: str | None) -> str | None:
        # Keep the pasted value; the id is read through ``youtube_video_id``.
        _youtube_id(value)
        return _blank_to_none(value)

    @field_validator("audience_roles", check_fields=False)
    @classmethod
    def _roles(cls, value: list[str] | None) -> list[str] | None:
        return _unique(value, "Choose each role once.")

    @field_validator("team_ids", check_fields=False)
    @classmethod
    def _teams(cls, value: list[UUID] | None) -> list[UUID] | None:
        return _unique(value, "Choose each team once.")


class TeamBannerCreate(_BannerFields):
    # A Sub Admin holding both a Team Manager and a Relationship Manager grant
    # chooses which one this banner is from; checked against live grants.
    as_kind: SubAdminKind | None = None
    business_line: BannerLine | None = None
    audience_roles: Annotated[list[AudienceRole], Field(min_length=1, max_length=5)] | None = None
    team_ids: Annotated[list[UUID], Field(min_length=1, max_length=50)] | None = None
    title: Title
    body: Body | None = None
    cta_path: CtaPath | None = None
    cta_label: CtaLabel | None = None
    image_media_id: UUID | None = None
    video_media_id: UUID | None = None
    youtube_url: Annotated[str, Field(max_length=300)] | None = None
    starts_at: AwareDatetime
    ends_at: AwareDatetime

    @property
    def youtube_video_id(self) -> str | None:
        return _youtube_id(self.youtube_url)

    @model_validator(mode="after")
    def _shape(self) -> Self:
        sources = (self.image_media_id, self.video_media_id, self.youtube_url)
        issues = []
        if sum(value is not None for value in sources) != 1:
            issues.append(FieldIssue(("image_media_id",), MEDIA_MESSAGE))
        if missing := missing_button_field(self.cta_path, self.cta_label):
            issues.append(FieldIssue((missing,), BUTTON_MESSAGE))
        if issues:
            raise located_errors(issues)
        return self


class TeamBannerUpdate(_BannerFields):
    """Edit a pending banner. Only the fields sent change; sending any media
    field replaces the media (send exactly one of the three)."""

    expected_version: Annotated[int, Field(ge=1)]
    business_line: BannerLine | None = None
    audience_roles: Annotated[list[AudienceRole], Field(min_length=1, max_length=5)] | None = None
    team_ids: Annotated[list[UUID], Field(min_length=1, max_length=50)] | None = None
    title: Title | None = None
    body: Body | None = None
    cta_path: CtaPath | None = None
    cta_label: CtaLabel | None = None
    image_media_id: UUID | None = None
    video_media_id: UUID | None = None
    youtube_url: Annotated[str, Field(max_length=300)] | None = None
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None

    @property
    def youtube_video_id(self) -> str | None:
        return _youtube_id(self.youtube_url)

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if "title" in self.model_fields_set and self.title is None:
            raise located_errors([FieldIssue(("title",), "Enter a title.")])
        for name in ("starts_at", "ends_at"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise located_errors(
                    [FieldIssue((name,), "Choose when the banner starts and ends.")]
                )
        media = {"image_media_id", "video_media_id", "youtube_url"} & self.model_fields_set
        if media:
            sources = (self.image_media_id, self.video_media_id, self.youtube_url)
            if sum(value is not None for value in sources) != 1:
                raise located_errors([FieldIssue(("image_media_id",), MEDIA_MESSAGE)])
        return self


class TeamBannerVersion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: Annotated[int, Field(ge=1)]


class TeamBannerDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: Annotated[int, Field(ge=1)]
    note: Note | None = None

    @field_validator("note")
    @classmethod
    def _note(cls, value: str | None) -> str | None:
        return _blank_to_none(value)


class TeamBannerUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content_type: MediaContentType
    byte_size: Annotated[int, Field(ge=1, le=VIDEO_MAX_BYTES)]

    @model_validator(mode="after")
    def _size(self) -> Self:
        if self.content_type != "video/mp4" and self.byte_size > IMAGE_MAX_BYTES:
            raise ValueError("Images can be at most 5 MB.")
        return self


class TeamBannerUploadResponse(BaseModel):
    media_id: UUID
    upload_url: str
    # Multipart POST form fields; append the file last.
    fields: dict[str, str]
    max_bytes: int
    expires_in: int


class TeamBannerMediaConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    media_id: UUID


class TeamBannerMediaRead(BaseModel):
    id: UUID
    kind: Literal["image", "video"]
    content_type: MediaContentType
    bytes: int
    duration_seconds: int | None
    width: int | None
    height: int | None
    # Signed, short-lived (``media_expires_in`` seconds) preview link.
    preview_url: str
    media_expires_in: int


class TeamBannerTeam(BaseModel):
    id: UUID
    name: str


class TeamBannerRead(BaseModel):
    """A banner as its creator or a reviewer sees it."""

    id: UUID
    creator_kind: CreatorKind
    business_line: BannerLine | None
    audience_roles: list[AudienceRole] | None
    teams: list[TeamBannerTeam] | None
    title: str
    body: str | None
    cta_path: str | None
    cta_label: str | None
    media_kind: MediaKind
    image_media_id: UUID | None
    video_media_id: UUID | None
    media_url: str | None
    youtube_video_id: str | None
    starts_at: datetime
    ends_at: datetime
    status: TeamBannerStatus
    auto_approved: bool
    decision_note: str | None
    decided_at: datetime | None
    withdrawn_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime
    media_expires_in: int


class TeamBannerReviewItem(TeamBannerRead):
    creator_name: str | None
    creator_code: str
    creator_role_label: str


class TeamBannerFeedItem(BaseModel):
    """Display fields only: never the creator or the audience."""

    id: UUID
    title: str
    body: str | None
    cta_path: str | None
    cta_label: str | None
    media_kind: MediaKind
    # Signed, short-lived link for an image or MP4; null for YouTube.
    media_url: str | None
    youtube_video_id: str | None
    starts_at: datetime
    ends_at: datetime


class TeamBannerFeed(BaseModel):
    items: list[TeamBannerFeedItem]
    media_expires_in: int


class TeamBannerKindOption(BaseModel):
    kind: CreatorKind
    # Departments this kind may target; null means any (or none, for everyone).
    lines: list[BannerLine] | None
    teams: list[TeamBannerTeam]
    audience_roles: list[AudienceRole]


class TeamBannerOptions(BaseModel):
    """What the caller may author and review, from their live hierarchy."""

    kinds: list[TeamBannerKindOption]
    can_review: bool
