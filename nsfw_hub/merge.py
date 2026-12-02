"""Deduplicate and combine items from several sources into Hydra feeds."""

from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from .models import TorrentItem
from .normalize import match_key, now_iso


def dedupe_items(items: Iterable[TorrentItem]) -> list[TorrentItem]:
    """One item per (source, info-hash), keeping the most connected copy."""
    best: dict[tuple[str, str], TorrentItem] = {}
    for item in items:
        if not item.infohash:
            continue
        key = (item.source, item.infohash)
        current = best.get(key)
        if current is None or _score(item) > _score(current):
            best[key] = item
    return list(best.values())


def combine_items(items: Iterable[TorrentItem]) -> list[TorrentItem]:
    """One item per info-hash across all sources, with merged source names."""
    groups: dict[str, list[TorrentItem]] = defaultdict(list)
    for item in items:
        if not item.infohash:
            continue
        groups[item.infohash].append(item)

    combined: list[TorrentItem] = []
    for infohash, group in groups.items():
        chosen = max(group, key=_score)
        sources: list[str] = []
        pages: list[str] = []
        for item in group:
            if item.source not in sources:
                sources.append(item.source)
            if item.page_url and item.page_url not in pages:
                pages.append(item.page_url)
        chosen.extra = {
            **chosen.extra,
            "sources": sources,
            "source_pages": pages,
        }
        combined.append(chosen)
    return combined


def to_feed(name: str, items: Iterable[TorrentItem]) -> dict:
    ordered = sorted(
        items,
        key=lambda item: (
            -(item.seeders or -1),
            item.upload_date,
            item.title.lower(),
        ),
        reverse=False,
    )
    downloads = []
    for item in ordered:
        try:
            downloads.append(item.to_download())
        except ValueError:
            continue
    return {"name": name, "downloads": downloads}


def to_labeled_feed(name: str, items: Iterable[TorrentItem], labels: dict[str, str]) -> dict:
    """Combined feed where every title shows which site it came from."""
    downloads = []
    for item in sorted(
        items,
        key=lambda item: (-(item.seeders or -1), item.upload_date, item.title.lower()),
    ):
        try:
            record = item.to_download()
        except ValueError:
            continue
        names = item.extra.get("sources") or [item.source]
        label = ", ".join(labels.get(name, name) for name in names)
        record["title"] = f"{record['title']} [{label}]"
        downloads.append(record)
    return {"name": name, "downloads": downloads}


def to_catalog(items: Iterable[TorrentItem]) -> dict:
    records = []
    for item in sorted(
        items,
        key=lambda item: (-(item.seeders or -1), item.upload_date, item.title.lower()),
    ):
        record = item.to_catalog()
        record["matchKey"] = match_key(item.title)
        record["sources"] = item.extra.get("sources", [item.source])
        record["sourcePages"] = item.extra.get("source_pages", [item.page_url])
        records.append(record)
    return {
        "generatedAt": now_iso(),
        "count": len(records),
        "entries": records,
    }


def _score(item: TorrentItem) -> tuple[int, int, str]:
    return (len(item.trackers), item.seeders or 0, item.upload_date)
