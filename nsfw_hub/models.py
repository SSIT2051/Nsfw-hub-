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
    ddl_uri: str | None = None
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
        uri = self.magnet or self.ddl_uri
        if not uri:
            raise ValueError(f"item without magnet or DDL uri: {self.title!r}")
        return {
            "title": self.title,
            "uris": [uri],
            "uploadDate": self.upload_date,
            "fileSize": self.file_size,
        }

    def to_dict(self) -> dict[str, Any]:
        """Full record persisted under data/meta for incremental runs."""
        return {
            "title": self.title,
            "page_url": self.page_url,
            "source": self.source,
            "magnet": self.magnet,
            "ddl_uri": self.ddl_uri,
            "torrent_url": self.torrent_url,
            "file_size": self.file_size,
            "upload_date": self.upload_date,
            "seeders": self.seeders,
            "leechers": self.leechers,
            "category": self.category,
            "infohash": self.infohash,
            "trackers": self.trackers,
            "extra": self.extra,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> "TorrentItem | None":
        if not isinstance(payload, dict):
            return None
        try:
            return cls(
                title=str(payload.get("title") or ""),
                page_url=str(payload.get("page_url") or ""),
                source=str(payload.get("source") or ""),
                magnet=payload.get("magnet"),
                ddl_uri=payload.get("ddl_uri"),
                torrent_url=payload.get("torrent_url"),
                file_size=str(payload.get("file_size") or "N/A"),
                upload_date=str(payload.get("upload_date") or ""),
                seeders=payload.get("seeders"),
                leechers=payload.get("leechers"),
                category=str(payload.get("category") or ""),
                infohash=payload.get("infohash"),
                trackers=list(payload.get("trackers") or []),
                extra=dict(payload.get("extra") or {}),
            )
        except (TypeError, ValueError):
            return None

    def to_catalog(self) -> dict[str, Any]:
        """Rich record used by the hub UI and for auditing."""
        return {
            "title": self.title,
            "source": self.source,
            "pageUrl": self.page_url,
            "infohash": self.infohash,
            "magnet": self.magnet,
            "ddlUri": self.ddl_uri,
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
    robots_override: bool = False
    requires_browser: bool = False
    ddl: bool = False
    permission_note: str = ""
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
