"""Tokyo Toshokan, Hentai (Games) category (``?cat=14``).

The listing is plain HTML. Each release is a pair of table rows: ``desc-top``
carries the magnet and title, ``desc-bot`` carries size and date, and a
``stats`` cell carries seeders/leechers. Magnets use 32-character base32
info-hashes, which the normaliser converts to 40-character hex.
"""

from __future__ import annotations

import html
import re

from ..magnet import normalize_magnet
from ..models import TorrentItem
from ..normalize import clean_title, is_junk_title, normalize_date, normalize_size
from .base import BaseAdapter, FetchContext

BASE = "https://www.tokyotosho.info"
CATEGORY = 14  # Hentai (Games)

TOP_RE = re.compile(r'<td class="desc-top">(.*?)</td>', re.S)
BOT_RE = re.compile(r'<td class="desc-bot">(.*?)</td>', re.S)
STATS_RE = re.compile(r'<td[^>]*class="stats"[^>]*>(.*?)</td>', re.S)
MAGNET_RE = re.compile(r'href="(magnet:[^"]+)"', re.I)
TITLE_RE = re.compile(
    r'<a[^>]*type="application/x-bittorrent"[^>]*>(.*?)</a>', re.S | re.I
)
DETAIL_RE = re.compile(r'href="(details\.php\?id=(\d+))"', re.I)
SIZE_RE = re.compile(r"Size:\s*([^|<]+)", re.I)
DATE_RE = re.compile(r"Date:\s*([^|<]+)", re.I)
SEED_RE = re.compile(r"S:\s*<span[^>]*>\s*(\d+)\s*</span>", re.S | re.I)
LEECH_RE = re.compile(r"L:\s*<span[^>]*>\s*(\d+)\s*</span>", re.S | re.I)


class TokyoToshoAdapter(BaseAdapter):
    slug = "tokyotosho"

    def fetch(self, ctx: FetchContext) -> list[TorrentItem]:
        items: list[TorrentItem] = []
        seen: set[str] = set()
        pages = max(1, ctx.max_pages)
        for page in range(1, pages + 1):
            if ctx.limit and len(items) >= ctx.limit:
                break
            url = f"{BASE}/?cat={CATEGORY}" if page == 1 else f"{BASE}/?cat={CATEGORY}&page={page}"
            try:
                body = ctx.http.get(url).text
            except Exception as exc:  # noqa: BLE001
                ctx.log(f"page {page} failed: {exc}")
                break
            parsed = parse_tokyotosho(body)
            if not parsed:
                ctx.log(f"page {page}: no rows, stopping")
                break
            new = 0
            for item in parsed:
                if item.infohash and item.infohash not in seen:
                    seen.add(item.infohash)
                    items.append(item)
                    new += 1
            ctx.log(f"page {page}: {len(parsed)} rows, {new} new")
        ctx.log(f"collected {len(items)} unique magnets")
        return self.cap(items, ctx.limit)


def parse_tokyotosho(body: str) -> list[TorrentItem]:
    tops = list(TOP_RE.finditer(body))
    bots = list(BOT_RE.finditer(body))
    stats = list(STATS_RE.finditer(body))

    items: list[TorrentItem] = []
    for top in tops:
        magnet_match = MAGNET_RE.search(top.group(1))
        if not magnet_match:
            continue
        title_match = TITLE_RE.search(top.group(1))
        if not title_match:
            continue
        title = clean_title(html.unescape(title_match.group(1)))
        if not title or is_junk_title(title):
            continue

        bot = next((candidate for candidate in bots if candidate.start() >= top.end()), None)
        if bot is None:
            continue
        stat = next((candidate for candidate in stats if candidate.start() >= bot.end()), None)

        detail = DETAIL_RE.search(body[top.end() : bot.start()])
        page_url = f"{BASE}/{detail.group(1)}" if detail else BASE

        size_match = SIZE_RE.search(html.unescape(bot.group(1)))
        date_match = DATE_RE.search(html.unescape(bot.group(1)))
        seed_match = SEED_RE.search(stat.group(1)) if stat else None
        leech_match = LEECH_RE.search(stat.group(1)) if stat else None

        try:
            magnet, parsed = normalize_magnet(
                html.unescape(magnet_match.group(1)), title=title
            )
        except Exception:
            continue

        items.append(
            TorrentItem(
                title=title,
                page_url=page_url,
                source="tokyotosho",
                magnet=magnet,
                file_size=normalize_size(size_match.group(1) if size_match else None),
                upload_date=normalize_date(date_match.group(1) if date_match else None),
                seeders=int(seed_match.group(1)) if seed_match else None,
                leechers=int(leech_match.group(1)) if leech_match else None,
                category="Hentai games",
                infohash=parsed.infohash,
                trackers=parsed.trackers,
            )
        )
    return items
