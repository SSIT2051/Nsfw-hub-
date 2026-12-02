"""Shared adapter contract."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..http import HttpClient, log
from ..models import SourceSpec, TorrentItem
from ..state import SourceState


@dataclass
class FetchContext:
    http: HttpClient
    spec: SourceSpec
    limit: int = 0
    max_pages: int = 4
    full: bool = False
    state: SourceState = field(default_factory=SourceState)
    logger: Callable[[str], None] = log
    active_mirror: str | None = None

    def log(self, message: str) -> None:
        self.logger(f"[{self.spec.slug}] {message}")


class BaseAdapter:
    slug = ""
    default_limit = 0

    def fetch(self, ctx: FetchContext) -> list[TorrentItem]:
        raise NotImplementedError

    def effective_limit(self, ctx: FetchContext) -> int:
        """Respect an explicit --limit, but never exceed the adapter's cap."""
        if ctx.limit and ctx.limit > 0:
            return min(ctx.limit, self.default_limit) if self.default_limit else ctx.limit
        return self.default_limit

    @staticmethod
    def cap(items: list[TorrentItem], limit: int) -> list[TorrentItem]:
        return items[:limit] if limit and limit > 0 else items
