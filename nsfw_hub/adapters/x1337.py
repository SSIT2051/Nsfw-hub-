"""1337x through a working mirror (1337x.pro).

The official ``1337x.to`` domains answer with a Cloudflare challenge from this
environment. ``1337x.pro`` serves the same catalogue without a challenge, allows
``/`` in robots.txt, supports the site's POST search, and exposes the real
``Info Hash`` on each detail page. The adapter builds the magnet from that hash.
"""

from __future__ import annotations

import html
import re
from urllib.parse import unquote

from ..http import BudgetExceeded
from ..magnet import build_magnet, normalize_hash, normalize_magnet
from ..models import TorrentItem
from ..normalize import (
    clean_title,
    is_junk_title,
    normalize_date,
    normalize_size,
    parse_relative_date,
)
from .base import BaseAdapter, FetchContext

BASE = "https://1337x.pro"

QUERIES: tuple[str, ...] = (
    "pc game",
    "repack",
    "fitgirl",
    "gog",
    "codex",
    "plaza",
    "tenoke",
    "rune",
    "skidrow",
    "elamigos",
    "razor1911",
    "multiplayer",
    "vr game",
    "hentai game",
    "adult game",
    "porn game",
    "sex game",
    "visual novel",
    "eroge",
    "dating sim",
    "lewd game",
    "furry game",
)

SEARCH_RE = re.compile(r'href="https://1337x\.pro/torrent/(\d+)/([^"]+)"', re.I)
HASH_RE = re.compile(r"Info Hash\s*:\s*([0-9A-Fa-f]{40})", re.I)
CATEGORY_RE = re.compile(r"<strong>Category</strong>\s*<span>([^<]+)</span>", re.I)
SIZE_RE = re.compile(r"<strong>Total size</strong>\s*<span>([^<]+)</span>", re.I)
SEED_RE = re.compile(r"<strong>Seeders</strong>\s*<span[^>]*>([^<]+)</span>", re.I)
LEECH_RE = re.compile(r"<strong>Leechers</strong>\s*<span[^>]*>([^<]+)</span>", re.I)
DATE_RE = re.compile(r"<strong>Date uploaded</strong>\s*<span>([^<]+)</span>", re.I)
TITLE_RE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S | re.I)


class X1337Adapter(BaseAdapter):
    slug = "1337x"
    default_limit = 120

    def fetch(self, ctx: FetchContext) -> list[TorrentItem]:
        limit = self.effective_limit(ctx)
        items: list[TorrentItem] = []
        seen_ids: set[str] = set()
        seen_hashes: set[str] = set()
        pages = max(1, ctx.max_pages)

        for query in QUERIES:
            if limit and len(items) >= limit:
                break
            for page in range(1, pages + 1):
                if limit and len(items) >= limit:
                    break
                try:
                    response = ctx.http.post_form(
                        f"{BASE}/search/", {"q": query, "page": str(page)}
                    )
                except BudgetExceeded:
                    raise
                except Exception as exc:  # noqa: BLE001
                    ctx.log(f"search {query!r} page {page} failed: {exc}")
                    break
                rows = parse_search(response.text)
                if not rows:
                    break
                new = 0
                for torrent_id, slug, page_url in rows:
                    if limit and len(items) >= limit:
                        break
                    if torrent_id in seen_ids:
                        continue
                    seen_ids.add(torrent_id)

                    known = ctx.state.known.get(torrent_id)
                    if known and not ctx.full:
                        item = TorrentItem.from_dict(known)
                        if item and item.infohash and item.infohash not in seen_hashes:
                            seen_hashes.add(item.infohash)
                            items.append(item)
                        continue

                    try:
                        detail = ctx.http.get(page_url).text
                    except BudgetExceeded:
                        raise
                    except Exception as exc:  # noqa: BLE001
                        ctx.log(f"detail {torrent_id} failed: {exc}")
                        continue
                    item = parse_detail(detail, torrent_id, slug, page_url)
                    if not item:
                        continue
                    if item.infohash in seen_hashes:
                        continue
                    seen_hashes.add(item.infohash)
                    items.append(item)
                    ctx.state.remember(torrent_id, item.to_dict())
                    new += 1
                ctx.log(f"{query!r} page {page}: {len(rows)} rows, {new} new")
        if ctx.full:
            ctx.state.prune(seen_ids)
        ctx.log(f"collected {len(items)} unique magnets")
        return self.cap(items, limit)


def parse_search(body: str) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for match in SEARCH_RE.finditer(body):
        torrent_id, slug = match.group(1), match.group(2)
        if torrent_id in seen:
            continue
        seen.add(torrent_id)
        rows.append((torrent_id, slug, f"{BASE}/torrent/{torrent_id}/{slug}"))
    return rows


def parse_detail(body: str, torrent_id: str, slug: str, page_url: str) -> TorrentItem | None:
    hash_match = HASH_RE.search(body)
    if not hash_match:
        return None
    category_match = CATEGORY_RE.search(body)
    category = html.unescape(category_match.group(1)).strip() if category_match else ""
    if category and category.lower() not in {"games", "pc game"}:
        return None

    title_match = TITLE_RE.search(body)
    title = clean_title(html.unescape(title_match.group(1))) if title_match else ""
    if not title:
        title = clean_title(unquote(slug).replace("-", " "))
    if not title or is_junk_title(title):
        return None

    try:
        infohash = normalize_hash(hash_match.group(1))
    except Exception:
        return None

    size_match = SIZE_RE.search(body)
    seed_match = SEED_RE.search(body)
    leech_match = LEECH_RE.search(body)
    date_match = DATE_RE.search(body)
    date_text = html.unescape(date_match.group(1)) if date_match else ""

    magnet, parsed = normalize_magnet(build_magnet(infohash, name=title), title=title)

    return TorrentItem(
        title=title,
        page_url=page_url,
        source="1337x",
        magnet=magnet,
        file_size=normalize_size(size_match.group(1) if size_match else None),
        upload_date=parse_relative_date(date_text) or normalize_date(date_text),
        seeders=_int(seed_match.group(1)) if seed_match else None,
        leechers=_int(leech_match.group(1)) if leech_match else None,
        category="Games",
        infohash=parsed.infohash,
        trackers=parsed.trackers,
    )


def _int(value: str) -> int | None:
    try:
        return int(value.replace(",", "").strip())
    except (TypeError, ValueError):
        return None
