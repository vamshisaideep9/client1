from datetime import UTC, datetime

from pydantic import AwareDatetime, BaseModel, model_validator


class MediaWindow(BaseModel):
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def ordered(self) -> "MediaWindow":
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("End must be after start.")
        return self

    def visible(self, now: datetime) -> bool:
        return (self.starts_at is None or self.starts_at <= now) and (
            self.ends_at is None or now < self.ends_at
        )


def placement_visible(windows: dict | None, key: str, now: datetime | None = None) -> bool:
    return MediaWindow.model_validate((windows or {}).get(key, {})).visible(
        now or datetime.now(UTC)
    )
