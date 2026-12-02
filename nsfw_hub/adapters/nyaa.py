"""Nyaa (SFW) Games category through its RSS feed.

Nyaa's RSS carries the info-hash, size, seeders and category, so the adapter
never touches ``/download``. The feed is filtered to ``Software - Games`` to
keep the hub focused on games rather than anime.
"""

from __future__ import annotations

import html
import re
from urllib.parse import quote

from ..magnet import build_magnet, normalize_hash
from ..models import TorrentItem
from ..normalize import clean_title, is_junk_title, looks_like_game, normalize_date, normalize_size
from .base import BaseAdapter, FetchContext

BASE = "https://nyaa.si"
QUERIES: tuple[str, ...] = (
    "game",
    "visual novel",
    "dating sim",
    "rpg",
    "simulator",
    "otome game",
)

ITEM_RE = re.compile(r"<item>(.*?)</item>", re.S | re.I)
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
GUID_RE = re.compile(r"<guid[^>]*>(.*?)</guid>", re.S | re.I)
DATE_RE = re.compile(r"<pubDate>(.*?)</pubDate>", re.S | re.I)
SEED_RE = re.compile(r"<nyaa:seeders>\s*(\d+)\s*</nyaa:seeders>", re.I)
LEECH_RE = re.compile(r"<nyaa:leechers>\s*(\d+)\s*</nyaa:leechers>", re.I)
HASH_RE = re.compile(r"<nyaa:infoHash>\s*([0-9a-fA-F]{40})\s*</nyaa:infoHash>", re.I)
CATEGORY_RE = re.compile(r"<nyaa:category>(.*?)</nyaa:category>", re.S | re.I)
SIZE_RE = re.compile(r"<nyaa:size>(.*?)</nyaa:size>", re.S | re.I)


class NyaaAdapter(BaseAdapter):
    slug = "nyaa"
    default_limit = 120

    def fetch(self, ctx: FetchContext) -> list[TorrentItem]:
        limit = self.effective_limit(ctx)
        items: list[TorrentItem] = []
        seen: set[str] = set()
        pages = max(1, ctx.max_pages)
        for query in QUERIES:
            if limit and len(items) >= limit:
                break
            for page in range(1, pages + 1):
                if limit and len(items) >= limit:
                    break
                url = f"{BASE}/?page=rss&c=6_2&q={quote(query)}&p={page}"
                try:
                    body = ctx.http.get(url).text
                except Exception as exc:  # noqa: BLE001
                    ctx.log(f"query {query!r} page {page} failed: {exc}")
                    break
                parsed = parse_nyaa_rss(body)
                new = 0
                for item in parsed:
                    if item.infohash and item.infohash not in seen:
                        seen.add(item.infohash)
                        items.append(item)
                        new += 1
                ctx.log(f"{query!r} page {page}: {len(parsed)} rows, {new} new")
                if not parsed:
                    break
        ctx.log(f"collected {len(items)} unique magnets")
        return self.cap(items, limit)


def parse_nyaa_rss(body: str) -> list[TorrentItem]:
    items: list[TorrentItem] = []
    for block in ITEM_RE.findall(body):
        title_match = TITLE_RE.search(block)
        hash_match = HASH_RE.search(block)
        if not title_match or not hash_match:
            continue

        title = clean_title(html.unescape(_strip_cdata(title_match.group(1))))
        if not title or is_junk_title(title):
            continue

        category_match = CATEGORY_RE.search(block)
        category = html.unescape(_strip_cdata(category_match.group(1))) if category_match else ""
        category_lower = category.lower()
        if category:
            if "game" not in category_lower:
                continue
        elif not looks_like_game(title):
            continue

        try:
            infohash = normalize_hash(hash_match.group(1))
        except Exception:
            continue

        guid_match = GUID_RE.search(block)
        page_url = html.unescape(_strip_cdata(guid_match.group(1))) if guid_match else BASE
        date_match = DATE_RE.search(block)
        seed_match = SEED_RE.search(block)
        leech_match = LEECH_RE.search(block)
        size_match = SIZE_RE.search(block)

        items.append(
            TorrentItem(
                title=title,
                page_url=page_url,
                source="nyaa",
                magnet=build_magnet(infohash, name=title),
                file_size=normalize_size(size_match.group(1) if size_match else None),
                upload_date=normalize_date(date_match.group(1) if date_match else None),
                seeders=int(seed_match.group(1)) if seed_match else None,
                leechers=int(leech_match.group(1)) if leech_match else None,
                category=category or "Games",
                infohash=infohash,
            )
        )
    return items


def _strip_cdata(value: str) -> str:
    return re.sub(r"^\s*<!\[CDATA\[|\]\]>\s*$", "", value).strip()
