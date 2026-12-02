"""The Pirate Bay through the public APIBay JSON API.

APIBay returns one JSON object per torrent with a ready-made info-hash, size,
seeders and category. The API is search-based, so the adapter runs a set of
game/repack/hentai queries across the Games (400) and Porn (500) categories.
"""

from __future__ import annotations

import json
from urllib.parse import quote

from ..magnet import build_magnet, normalize_hash
from ..models import TorrentItem
from ..normalize import clean_title, is_junk_title, looks_like_game, normalize_date, normalize_size
from .base import BaseAdapter, FetchContext

BASE = "https://apibay.org"

# (query, category). 400 = Games, 500 = Porn.
QUERIES: tuple[tuple[str, str], ...] = (
    ("game", "400"),
    ("pc game", "400"),
    ("repack", "400"),
    ("fitgirl", "400"),
    ("gog", "400"),
    ("codex", "400"),
    ("plaza", "400"),
    ("tenoke", "400"),
    ("rune", "400"),
    ("skidrow", "400"),
    ("elamigos", "400"),
    ("razor1911", "400"),
    ("multiplayer", "400"),
    ("vr game", "400"),
    ("hentai game", "500"),
    ("adult game", "500"),
    ("porn game", "500"),
    ("sex game", "500"),
    ("visual novel", "500"),
    ("eroge", "500"),
    ("dating sim", "500"),
    ("lewd game", "500"),
    ("furry game", "500"),
)


class APIBayAdapter(BaseAdapter):
    slug = "apibay"

    def fetch(self, ctx: FetchContext) -> list[TorrentItem]:
        items: list[TorrentItem] = []
        seen: set[str] = set()
        for query, category in QUERIES:
            if ctx.limit and len(items) >= ctx.limit:
                break
            url = f"{BASE}/q.php?q={quote(query)}&cat={category}"
            try:
                payload = ctx.http.get_json(url)
            except Exception as exc:  # noqa: BLE001 - one query must not kill the source
                ctx.log(f"query {query!r} failed: {exc}")
                continue
            parsed = parse_apibay(payload, category=category)
            for item in parsed:
                if item.infohash and item.infohash not in seen:
                    seen.add(item.infohash)
                    items.append(item)
            ctx.log(f"{query!r} cat={category}: {len(parsed)} rows")
        ctx.log(f"collected {len(items)} unique magnets")
        return self.cap(items, ctx.limit)


def parse_apibay(payload: object, *, category: str = "400") -> list[TorrentItem]:
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return []
    if not isinstance(payload, list):
        return []

    items: list[TorrentItem] = []
    for row in payload:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name") or "").strip()
        if not name or name.lower() == "no results returned":
            continue
        if str(row.get("id") or "0") == "0":
            continue
        try:
            infohash = normalize_hash(str(row.get("info_hash") or ""))
        except Exception:
            continue

        title = clean_title(name)
        if not title or is_junk_title(title):
            continue
        if category == "500" and not looks_like_game(title):
            continue

        try:
            size_bytes = int(row.get("size") or 0)
        except (TypeError, ValueError):
            size_bytes = 0

        item = TorrentItem(
            title=title,
            page_url=f"https://thepiratebay.org/description.php?id={row.get('id', '')}",
            source="apibay",
            magnet=build_magnet(infohash, name=title),
            file_size=normalize_size(size_bytes),
            upload_date=normalize_date(row.get("added")),
            seeders=_int(row.get("seeders")),
            leechers=_int(row.get("leechers")),
            category="Games" if category == "400" else "Porn games",
            infohash=infohash,
        )
        items.append(item)
    return items


def _int(value: object) -> int | None:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
