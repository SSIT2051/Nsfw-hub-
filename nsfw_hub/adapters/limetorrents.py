"""LimeTorrents Games category.

The listing rows carry title, size, seeders and leechers, and link to a detail
page that contains the full magnet. Detail pages are fetched only for torrent
ids that are not already in the incremental state.
"""

from __future__ import annotations

import html
import re
from urllib.parse import quote

from ..magnet import normalize_magnet
from ..models import TorrentItem
from ..normalize import (
    clean_title,
    is_junk_title,
    normalize_date,
    normalize_size,
    parse_relative_date,
)
from .base import BaseAdapter, FetchContext

BASE = "https://www.limetorrents.fun"

ROW_RE = re.compile(r'<tr bgcolor="[^"]*">(.*?)</tr>', re.S | re.I)
DETAIL_RE = re.compile(r'href="(/[^"]+-torrent-(\d+)\.html)"', re.I)
TITLE_RE = re.compile(r'<a href="/[^"]+-torrent-\d+\.html">(.*?)</a>', re.S | re.I)
NORMAL_RE = re.compile(r'<td class="tdnormal">(.*?)</td>', re.S | re.I)
SEED_RE = re.compile(r'<td class="tdseed">\s*(\d+)\s*</td>', re.I)
LEECH_RE = re.compile(r'<td class="tdleech">\s*(\d+)\s*</td>', re.I)
MAGNET_RE = re.compile(r'href="(magnet:[^"]+)"', re.I)
DETAIL_DATE_RE = re.compile(r"Added\s*(?:on)?\s*([0-9]{4}-[0-9]{2}-[0-9]{2}[^<]*)", re.I)


class LimeTorrentsAdapter(BaseAdapter):
    slug = "limetorrents"

    def fetch(self, ctx: FetchContext) -> list[TorrentItem]:
        items: list[TorrentItem] = []
        seen_ids: set[str] = set()
        seen_hashes: set[str] = set()
        pages = max(1, ctx.max_pages)
        for page in range(1, pages + 1):
            if ctx.limit and len(items) >= ctx.limit:
                break
            url = f"{BASE}/browse-torrents/Games/" if page == 1 else f"{BASE}/browse-torrents/Games/date/{page}/"
            try:
                body = ctx.http.get(url).text
            except Exception as exc:  # noqa: BLE001
                ctx.log(f"page {page} failed: {exc}")
                break
            rows = parse_limetorrents_listing(body)
            if not rows:
                ctx.log(f"page {page}: no rows, stopping")
                break
            new = 0
            for row in rows:
                if ctx.limit and len(items) >= ctx.limit:
                    break
                torrent_id = row["id"]
                if torrent_id in seen_ids:
                    continue
                seen_ids.add(torrent_id)

                known = ctx.state.known.get(torrent_id)
                if known and not ctx.full:
                    item = item_from_state(known)
                    if item and item.infohash not in seen_hashes:
                        seen_hashes.add(item.infohash)
                        items.append(item)
                    continue

                try:
                    detail = ctx.http.get(row["page_url"]).text
                except Exception as exc:  # noqa: BLE001
                    ctx.log(f"detail {torrent_id} failed: {exc}")
                    continue
                item = parse_limetorrents_detail(detail, row)
                if not item:
                    continue
                if item.infohash in seen_hashes:
                    continue
                seen_hashes.add(item.infohash)
                items.append(item)
                ctx.state.remember(torrent_id, item_to_state(item))
                new += 1
            ctx.log(f"page {page}: {len(rows)} rows, {new} new detail fetches")
        if ctx.full:
            ctx.state.prune(seen_ids)
        ctx.log(f"collected {len(items)} unique magnets")
        return self.cap(items, ctx.limit)


def parse_limetorrents_listing(body: str) -> list[dict]:
    rows: list[dict] = []
    for match in ROW_RE.finditer(body):
        row = match.group(1)
        detail = DETAIL_RE.search(row)
        title_match = TITLE_RE.search(row)
        if not detail or not title_match:
            continue
        title = clean_title(html.unescape(title_match.group(1)))
        if not title or is_junk_title(title):
            continue
        normals = NORMAL_RE.findall(row)
        date_text = html.unescape(normals[0]).strip() if len(normals) > 0 else ""
        size_text = html.unescape(normals[1]).strip() if len(normals) > 1 else ""
        seed_match = SEED_RE.search(row)
        leech_match = LEECH_RE.search(row)
        rows.append(
            {
                "id": detail.group(2),
                "page_url": BASE + quote(detail.group(1), safe="/-._~"),
                "title": title,
                "date_text": date_text,
                "size_text": size_text,
                "seeders": int(seed_match.group(1)) if seed_match else None,
                "leechers": int(leech_match.group(1)) if leech_match else None,
            }
        )
    return rows


def parse_limetorrents_detail(body: str, row: dict) -> TorrentItem | None:
    magnet_match = MAGNET_RE.search(body)
    if not magnet_match:
        return None
    try:
        magnet, parsed = normalize_magnet(html.unescape(magnet_match.group(1)), title=row["title"])
    except Exception:
        return None

    date_match = DETAIL_DATE_RE.search(html.unescape(body))
    date_text = date_match.group(1) if date_match else row.get("date_text", "")
    upload_date = parse_relative_date(date_text) or normalize_date(date_text)
    return TorrentItem(
        title=row["title"],
        page_url=row["page_url"],
        source="limetorrents",
        magnet=magnet,
        file_size=normalize_size(row.get("size_text")),
        upload_date=upload_date,
        seeders=row.get("seeders"),
        leechers=row.get("leechers"),
        category="Games",
        infohash=parsed.infohash,
        trackers=parsed.trackers,
    )


def item_to_state(item: TorrentItem) -> dict:
    return {
        "title": item.title,
        "page_url": item.page_url,
        "source": item.source,
        "magnet": item.magnet,
        "file_size": item.file_size,
        "upload_date": item.upload_date,
        "seeders": item.seeders,
        "leechers": item.leechers,
        "category": item.category,
        "infohash": item.infohash,
        "trackers": item.trackers,
    }


def item_from_state(payload: dict) -> TorrentItem | None:
    try:
        return TorrentItem(**payload)
    except TypeError:
        return None
