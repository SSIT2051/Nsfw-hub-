"""Dataclasses shared by adapters, the build pipeline and the writers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TorrentItem:
    """One game torrent as published by one source."""

    title: str
    page_url: str
    source: str
    magnet: str | None = None
    torrent_url: str | None = None
    file_size: str = "N/A"
    upload_date: str = ""
    seeders: int | None = None
    leechers: int | None = None
    category: str = ""
    infohash: str | None = None
    trackers: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def to_download(self) -> dict[str, Any]:
        """Strict Hydra download record: exactly the four required fields."""
        if not self.magnet:
            raise ValueError(f"item without magnet: {self.title!r}")
        return {
            "title": self.title,
            "uris": [self.magnet],
            "uploadDate": self.upload_date,
            "fileSize": self.file_size,
        }

    def to_catalog(self) -> dict[str, Any]:
        """Rich record used by the hub UI and for auditing."""
        return {
            "title": self.title,
            "source": self.source,
            "pageUrl": self.page_url,
            "infohash": self.infohash,
            "magnet": self.magnet,
            "fileSize": self.file_size,
            "uploadDate": self.upload_date,
            "seeders": self.seeders,
            "leechers": self.leechers,
            "trackers": self.trackers,
            "category": self.category,
        }


@dataclass
class SourceSpec:
    """Static description of a torrent site and how to reach it."""

    slug: str
    name: str
    homepage: str
    mirrors: list[str]
    kind: str  # general | nsfw | both
    adapter: str | None
    enabled: bool = True
    requires_auth: bool = False
    auth_env: str | None = None
    robots_blocked: bool = False
    notes: str = ""
    priority: int = 50
    rate_limit: float = 0.6
    transport: str = "urllib"  # urllib | curl
    max_pages: int = 4
    budget: int = 400


@dataclass
class SourceResult:
    """Outcome of one source for one run."""

    slug: str
    items: list[TorrentItem] = field(default_factory=list)
    status: str = "ok"  # ok | empty | error | skipped | disabled
    error: str | None = None
    requests: int = 0
    duration: float = 0.0
    active_mirror: str | None = None
    fetched: int = 0
    reused: int = 0
    dropped: int = 0
