"""Shared WordPress REST adapter for blog-style torrent sources.

FitGirl Repacks and CroTorrents publish each release as a WordPress post whose
rendered content contains the magnet. The REST API gives us title, date, link
and content in one request per page, so no HTML scraping is needed.
"""

from __future__ import annotations

import html
import re
from typing import Any

from ..magnet import MagnetError, normalize_magnet, parse_magnet
from ..models import TorrentItem
from ..normalize import (
    clean_title,
    is_junk_title,
    match_key,
    normalize_date,
    normalize_size,
)
from .base import BaseAdapter, FetchContext

MAGNET_RE = re.compile(r'magnet:\?[^"\'\s<>]+', re.I)
TAG_RE = re.compile(r"<[^>]+>")
SIZE_PATTERNS = (
    re.compile(r"Repack\s+Size\s*:\s*([\d.,]+\s*(?:[KMGT]i?B|bytes))", re.I),
    re.compile(r"Original\s+Size\s*:\s*([\d.,]+\s*(?:[KMGT]i?B|bytes))", re.I),
    re.compile(r"\bSize\s*:\s*([\d.,]+\s*(?:[KMGT]i?B|bytes))", re.I),
)


class WordPressAdapter(BaseAdapter):
    base_url = ""
    category = "Games"
    per_page = 100

    def fetch(self, ctx: FetchContext) -> list[TorrentItem]:
        items: list[TorrentItem] = []
        seen: set[str] = set()
        pages = max(1, ctx.max_pages)
        for page in range(1, pages + 1):
            if ctx.limit and len(items) >= ctx.limit:
                break
            url = (
                f"{self.base_url}/wp-json/wp/v2/posts"
                f"?per_page={self.per_page}&page={page}"
                "&_fields=id,date,link,title,content"
            )
            try:
                payload = ctx.http.get_json(url)
            except Exception as exc:  # noqa: BLE001
                ctx.log(f"page {page} failed: {exc}")
                break
            if not isinstance(payload, list) or not payload:
                ctx.log(f"page {page}: no posts, stopping")
                break

            new = 0
            for post in payload:
                item = parse_wp_post(post, source=self.slug, category=self.category)
                if not item or item.infohash in seen:
                    continue
                seen.add(item.infohash)
                items.append(item)
                new += 1
            ctx.log(f"page {page}: {len(payload)} posts, {new} with magnets")
            if len(payload) < self.per_page:
                break
        ctx.log(f"collected {len(items)} unique magnets")
        return self.cap(items, ctx.limit)


def parse_wp_post(post: Any, *, source: str, category: str) -> TorrentItem | None:
    if not isinstance(post, dict):
        return None
    title_html = (post.get("title") or {}).get("rendered", "") if isinstance(post.get("title"), dict) else ""
    title = clean_title(html.unescape(title_html))
    if not title or is_junk_title(title):
        return None

    content = (post.get("content") or {}).get("rendered", "") if isinstance(post.get("content"), dict) else ""
    content = html.unescape(content)
    magnets = MAGNET_RE.findall(content)
    if not magnets:
        return None

    chosen = _choose_magnet(magnets, title)
    if not chosen:
        return None
    try:
        magnet, parsed = normalize_magnet(chosen, title=title)
    except MagnetError:
        return None

    text = re.sub(TAG_RE, " ", content)
    size = "N/A"
    for pattern in SIZE_PATTERNS:
        match = pattern.search(text)
        if match:
            size = normalize_size(match.group(1))
            break

    return TorrentItem(
        title=title,
        page_url=str(post.get("link") or ""),
        source=source,
        magnet=magnet,
        file_size=size,
        upload_date=normalize_date(post.get("date")),
        category=category,
        infohash=parsed.infohash,
        trackers=parsed.trackers,
    )


def _choose_magnet(magnets: list[str], title: str) -> str | None:
    wanted = match_key(title)
    fallback = None
    for candidate in magnets:
        try:
            parsed = parse_magnet(candidate)
        except MagnetError:
            continue
        if fallback is None:
            fallback = candidate
        if parsed.display_name and match_key(parsed.display_name) == wanted:
            return candidate
    return fallback


class FitGirlAdapter(WordPressAdapter):
    slug = "fitgirl"
    base_url = "https://fitgirl-repacks.site"
    category = "Repack"


class CroTorrentsAdapter(WordPressAdapter):
    slug = "crotorrents"
    base_url = "https://crotorrents.com"
    category = "Torrent"
