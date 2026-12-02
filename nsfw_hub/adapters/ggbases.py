"""GGBases (galgame torrent/magnet database).

The site's robots.txt disallows ``/magnet.so`` and ``/down.so``. The site owner
granted permission for this hub, so the source is enabled with an explicit
``robots_override`` (recorded in the registry). The adapter resolves a magnet in
three steps: ``view.so`` for metadata, ``magnet.so`` for a one-time ``downid``,
then the JSON endpoint on the redirected host for the info-hash.
"""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit

from ..http import BudgetExceeded
from ..magnet import build_magnet, normalize_hash, normalize_magnet
from ..models import TorrentItem
from ..normalize import clean_title, is_junk_title, normalize_size
from .base import BaseAdapter, FetchContext

BASE = "https://www.ggbases.com"

QUERIES: tuple[str, ...] = (
    "RPG",
    "SLG",
    "ADV",
    "ACT",
    "English",
    "3d",
    "uncen",
    "doujin",
    "galgame",
    "FapForFun",
    "girlcelly",
)

ROW_RE = re.compile(r"<tr class=['\"]dtr['\"].*?</tr>", re.S | re.I)
VIEW_RE = re.compile(r'href="(//www\.ggbases\.com/view\.so\?id=(\d+))"', re.I)
TITLE_RE = re.compile(r'<a[^>]*id="bid\d+"[^>]*>(.*?)</a>', re.S | re.I)
SIZE_RE = re.compile(r"<span class=['\"][^'\"]*bc\d+ newf['\"]>([^<]+)</span>", re.I)
DATE_RE = re.compile(r"<td class=['\"]d['\"] v=\"(\d+)\"", re.I)
PUB_RE = re.compile(r"pub=['\"]([^'\"]+)['\"]", re.I)
ATITLE_RE = re.compile(r'id="atitle"[^>]*>(.*?)</td>', re.S | re.I)
DOWNID_RE = re.compile(r"downid=([0-9a-f\-]{36})", re.I)
HASH_JSON_RE = re.compile(r'"hash"\s*:\s*"([0-9a-fA-F]{40})"', re.I)


class GGBasesAdapter(BaseAdapter):
    slug = "ggbases"
    default_limit = 60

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
                url = f"{BASE}/search.so?qq=t&p={page - 1}&title={quote(query)}"
                try:
                    body = ctx.http.get(url).text
                except BudgetExceeded:
                    raise
                except Exception as exc:  # noqa: BLE001
                    ctx.log(f"search {query!r} page {page} failed: {exc}")
                    break
                rows = parse_listing(body)
                if not rows:
                    break
                new = 0
                for row in rows:
                    if limit and len(items) >= limit:
                        break
                    torrent_id = row["id"]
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

                    item = self._resolve(ctx, row)
                    if not item or item.infohash in seen_hashes:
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

    def _resolve(self, ctx: FetchContext, row: dict) -> TorrentItem | None:
        torrent_id = row["id"]
        page_url = f"{BASE}/view.so?id={torrent_id}"
        try:
            detail = ctx.http.get(page_url).text
        except BudgetExceeded:
            raise
        except Exception as exc:  # noqa: BLE001
            ctx.log(f"view {torrent_id} failed: {exc}")
            return None

        title = row.get("title") or ""
        atitle = ATITLE_RE.search(detail)
        if atitle:
            title = html.unescape(re.sub(r"<[^>]+>", "", atitle.group(1))).strip()
        title = clean_title(title)
        if not title or is_junk_title(title):
            return None

        try:
            magnet_page = ctx.http.get(f"{BASE}/magnet.so?id={torrent_id}")
        except BudgetExceeded:
            raise
        except Exception as exc:  # noqa: BLE001
            ctx.log(f"magnet page {torrent_id} failed: {exc}")
            return None
        downid = DOWNID_RE.search(magnet_page.text)
        if not downid:
            ctx.log(f"magnet page {torrent_id}: no downid")
            return None

        parts = urlsplit(magnet_page.url)
        origin = f"{parts.scheme}://{parts.netloc}"
        json_url = f"{origin}/magnet.so?downid={downid.group(1)}&json=1&id={torrent_id}"
        try:
            response = ctx.http.post_form(
                json_url,
                {},
                headers={
                    "X-Requested-With": "XMLHttpRequest",
                    "Accept": "application/json, text/javascript, */*; q=0.01",
                    "Referer": magnet_page.url,
                },
            )
            hash_match = HASH_JSON_RE.search(response.text)
            if not hash_match:
                ctx.log(f"magnet json {torrent_id}: no hash")
                return None
            infohash = normalize_hash(hash_match.group(1))
        except BudgetExceeded:
            raise
        except Exception as exc:  # noqa: BLE001
            ctx.log(f"magnet json {torrent_id} failed: {exc}")
            return None

        magnet, parsed = normalize_magnet(build_magnet(infohash, name=title), title=title)
        return TorrentItem(
            title=title,
            page_url=page_url,
            source="ggbases",
            magnet=magnet,
            file_size=_size(row.get("size", "")),
            upload_date=_timestamp(row.get("date_ms")),
            category="Adult games",
            infohash=parsed.infohash,
            trackers=parsed.trackers,
            extra={"publisher": row.get("publisher", "")},
        )


def parse_listing(body: str) -> list[dict]:
    rows: list[dict] = []
    for block in ROW_RE.findall(body):
        view = VIEW_RE.search(block)
        if not view:
            continue
        title_match = TITLE_RE.search(block)
        title = html.unescape(re.sub(r"<[^>]+>", "", title_match.group(1))).strip() if title_match else ""
        size_match = SIZE_RE.search(block)
        date_match = DATE_RE.search(block)
        pub_match = PUB_RE.search(block)
        rows.append(
            {
                "id": view.group(2),
                "title": title,
                "size": html.unescape(size_match.group(1)).strip() if size_match else "",
                "date_ms": date_match.group(1) if date_match else "",
                "publisher": html.unescape(pub_match.group(1)).strip() if pub_match else "",
            }
        )
    return rows


def _size(text: str) -> str:
    match = re.match(r"([\d.,]+)\s*([KMGT])\b", text or "", re.I)
    if match:
        return normalize_size(f"{match.group(1)} {match.group(2).upper()}B")
    return normalize_size(text)


def _timestamp(value: str) -> str:
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
    except (TypeError, ValueError, OSError):
        return ""
