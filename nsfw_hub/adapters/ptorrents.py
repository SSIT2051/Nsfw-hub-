"""PTorrents adult-game catalogue.

The site publishes a Game category with a direct ``.torrent`` behind
``/dl.php?t=<id>``. The adapter reads the listing, follows the download page,
fetches the torrent file and converts it to a magnet.
"""

from __future__ import annotations

import html
import re

from ..http import BudgetExceeded
from ..magnet import torrent_to_magnet
from ..models import TorrentItem
from ..normalize import clean_title, is_junk_title, normalize_size
from .base import BaseAdapter, FetchContext

BASE = "https://www.ptorrents.com"
ITEM_RE = re.compile(
    r'<a href="(https://www\.ptorrents\.com/[^"]+\.html)" class="overlay"[^>]*>(.*?)</a>',
    re.S | re.I,
)
DL_RE = re.compile(r'href=["\'](/dl\.php\?t=\d+)["\']', re.I)
TORRENT_RE = re.compile(r"https://d\.ptorrents\.com/bt/[^\"'\s<>]+\.torrent", re.I)
SIZE_PREFIX_RE = re.compile(r"^\[([\d.,]+\s*[KMGT]B?)\]\s*", re.I)


class PTorrentsAdapter(BaseAdapter):
    slug = "ptorrents"
    default_limit = 60

    def fetch(self, ctx: FetchContext) -> list[TorrentItem]:
        limit = self.effective_limit(ctx)
        items: list[TorrentItem] = []
        seen: set[str] = set()
        seen_hashes: set[str] = set()
        pages = max(1, ctx.max_pages)

        for page in range(1, pages + 1):
            if limit and len(items) >= limit:
                break
            url = f"{BASE}/catalog/Game" if page == 1 else f"{BASE}/catalog/Game/page/{page}"
            try:
                body = ctx.http.get(url).text
            except BudgetExceeded:
                raise
            except Exception as exc:  # noqa: BLE001
                ctx.log(f"listing page {page} failed: {exc}")
                break
            rows = parse_listing(body)
            if not rows:
                break
            new = 0
            for row in rows:
                if limit and len(items) >= limit:
                    break
                key = row["url"]
                if key in seen:
                    continue
                seen.add(key)

                known = ctx.state.known.get(key)
                if known and not ctx.full:
                    item = TorrentItem.from_dict(known)
                    if item and item.infohash and item.infohash not in seen_hashes:
                        seen_hashes.add(item.infohash)
                        items.append(item)
                    continue

                item = self._resolve(ctx, row)
                if not item or item.infohash in seen_hashes:
                    continue
                seen_hashes.add(item.infohash)
                items.append(item)
                ctx.state.remember(key, item.to_dict())
                new += 1
            ctx.log(f"page {page}: {len(rows)} rows, {new} new")
        if ctx.full:
            ctx.state.prune(seen)
        ctx.log(f"collected {len(items)} unique magnets")
        return self.cap(items, limit)

    def _resolve(self, ctx: FetchContext, row: dict) -> TorrentItem | None:
        title = row["title"]
        if not title or is_junk_title(title):
            return None
        try:
            detail = ctx.http.get(row["url"]).text
            download = DL_RE.search(detail)
            if not download:
                ctx.log(f"{row['url']}: no download link")
                return None
            page = ctx.http.get(BASE + html.unescape(download.group(1))).text
            torrent_url = TORRENT_RE.search(page)
            if not torrent_url:
                ctx.log(f"{row['url']}: no torrent file")
                return None
            data = ctx.http.get_bytes(torrent_url.group(0))
            magnet, infohash, _, trackers = torrent_to_magnet(data, title=title)
        except BudgetExceeded:
            raise
        except Exception as exc:  # noqa: BLE001
            ctx.log(f"{row['url']} failed: {exc}")
            return None

        return TorrentItem(
            title=title,
            page_url=row["url"],
            source="ptorrents",
            magnet=magnet,
            torrent_url=torrent_url.group(0),
            file_size=row["size"],
            category="Adult games",
            infohash=infohash,
            trackers=trackers,
        )


def parse_listing(body: str) -> list[dict]:
    rows: list[dict] = []
    seen: set[str] = set()
    for match in ITEM_RE.finditer(body):
        url = match.group(1)
        if url in seen:
            continue
        seen.add(url)
        raw = html.unescape(re.sub(r"<[^>]+>", "", match.group(2))).strip()
        size_match = SIZE_PREFIX_RE.match(raw)
        size = normalize_size(size_match.group(1)) if size_match else "N/A"
        title = clean_title(SIZE_PREFIX_RE.sub("", raw))
        if title:
            rows.append({"url": url, "title": title, "size": size})
    return rows
