"""Data models for the WordPress plugin fetcher."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class PluginInfo(BaseModel):
    """WordPress plugin information from the API."""

    slug: str
    name: str
    version: str
    author: Optional[str] = None
    author_profile: Optional[str] = None
    requires: Optional[str] = None
    tested: Optional[str] = None
    requires_php: Optional[str] = None
    rating: Optional[int] = None
    num_ratings: Optional[int] = None
    active_installs: Optional[int] = None
    downloaded: Optional[int] = None
    last_updated: Optional[datetime] = None
    added: Optional[datetime] = None
    homepage: Optional[str] = None
    download_link: Optional[str] = None
    donate_link: Optional[str] = None
    short_description: Optional[str] = None
    description: Optional[str] = None
    tags: dict[str, str] = Field(default_factory=dict)
    sections: dict[str, str] = Field(default_factory=dict)

    @field_validator("requires", "tested", "requires_php", mode="before")
    @classmethod
    def coerce_to_string_or_none(cls, v: Any) -> Optional[str]:
        """WordPress API sometimes returns False instead of null for optional string fields."""
        if v is False or v is None:
            return None
        return str(v)

    @field_validator("tags", mode="before")
    @classmethod
    def coerce_tags(cls, v: Any) -> dict[str, str]:
        """WordPress API sometimes returns [] instead of {} for empty tags."""
        if isinstance(v, list):
            return {}
        if v is None:
            return {}
        return v


class DownloadResult(BaseModel):
    """Result of a plugin download operation."""

    slug: str
    version: str
    success: bool
    local_path: Optional[str] = None
    error: Optional[str] = None
    download_time_seconds: float = 0.0
    file_size_bytes: int = 0


class PluginFilters(BaseModel):
    """Plugin selection filters."""

    min_last_updated: str = "2023-01-01"
    min_active_installs: int = 1000
    max_active_installs: Optional[int] = None
    min_downloads: int = 0
    min_rating: int = 0
    min_num_ratings: int = 0
    include_tags: list[str] = Field(default_factory=list)
    exclude_tags: list[str] = Field(default_factory=list)
    include_slugs: list[str] = Field(default_factory=list)
    exclude_slugs: list[str] = Field(default_factory=list)

    @property
    def min_last_updated_date(self) -> datetime:
        """Parse min_last_updated as datetime."""
        return datetime.fromisoformat(self.min_last_updated)
