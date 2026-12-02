"""PCGamesTorrents.

Posts are available through the WordPress REST API. Each post links to an
obfuscated ``url-generator.php`` page; the real magnet only appears after the
page's JavaScript countdown runs. A headless Chromium (Playwright) resolves the
button, then the resulting ``get-url.php`` page exposes the magnet.
"""

from __future__ import annotations

import html
import re

from ..browser import BrowserError, BrowserUnavailable, resolve_href
from ..http import BudgetExceeded
from ..magnet import normalize_magnet
from ..models import TorrentItem
from ..normalize import clean_title, is_junk_title, normalize_size
from .base import BaseAdapter, FetchContext

BASE = "https://pcgamestorrents.com"
GENERATOR_RE = re.compile(r'https?://[^"\'\s<>]+url-generator\.php[^"\'\s<>]+', re.I)
MAGNET_RE = re.compile(r'magnet:\?[^"\'\s<>]+', re.I)
SIZE_RE = re.compile(
    r"(?:Release Size|Total size|Size)\s*:?\s*([\d.,]+\s*[KMGT]B?)", re.I
)


class PCGamesTorrentsAdapter(BaseAdapter):
    slug = "pcgamestorrents"
    default_limit = 30

    def fetch(self, ctx: FetchContext) -> list[TorrentItem]:
        limit = self.effective_limit(ctx)
        items: list[TorrentItem] = []
        seen: set[str] = set()
        seen_hashes: set[str] = set()
        pages = max(1, ctx.max_pages)

        for page in range(1, pages + 1):
            if limit and len(items) >= limit:
                break
            posts = self._posts(ctx, page)
            if not posts:
                break
            new = 0
            for post in posts:
                if limit and len(items) >= limit:
                    break
                key = post["id"]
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

                item = self._resolve(ctx, post)
                if not item or item.infohash in seen_hashes:
                    continue
                seen_hashes.add(item.infohash)
                items.append(item)
                ctx.state.remember(key, item.to_dict())
                new += 1
            ctx.log(f"page {page}: {len(posts)} posts, {new} new")
        if ctx.full:
            ctx.state.prune(seen)
        ctx.log(f"collected {len(items)} unique magnets")
        return self.cap(items, limit)

    def _posts(self, ctx: FetchContext, page: int) -> list[dict]:
        url = (
            f"{BASE}/wp-json/wp/v2/posts?per_page=100&page={page}"
            "&_fields=id,date,link,title,content"
        )
        try:
            payload = ctx.http.get_json(url)
        except BudgetExceeded:
            raise
        except Exception as exc:  # noqa: BLE001
            ctx.log(f"wp-json page {page} failed: {exc}")
            return []
        if not isinstance(payload, list):
            return []
        posts: list[dict] = []
        for raw in payload:
            content = html.unescape(raw.get("content", {}).get("rendered", ""))
            generator = GENERATOR_RE.search(content)
            if not generator:
                continue
            posts.append(
                {
                    "id": str(raw.get("id", "")),
                    "title": clean_title(
                        html.unescape(re.sub(r"<[^>]+>", "", raw.get("title", {}).get("rendered", "")))
                    ),
                    "date": str(raw.get("date", "")),
                    "link": str(raw.get("link", "")),
                    "generator": generator.group(0),
                    "size": _size(content),
                }
            )
        return posts

    def _resolve(self, ctx: FetchContext, post: dict) -> TorrentItem | None:
        title = post["title"]
        if not title or is_junk_title(title):
            return None
        try:
            href = resolve_href(post["generator"], ".btn-download:not(.disabled)")
            page = ctx.http.get(href).text
        except BrowserUnavailable:
            raise
        except BrowserError as exc:
            ctx.log(f"generator {post['id']} failed: {exc}")
            return None
        except BudgetExceeded:
            raise
        except Exception as exc:  # noqa: BLE001
            ctx.log(f"generator {post['id']} failed: {exc}")
            return None

        magnet_match = MAGNET_RE.search(page)
        if not magnet_match:
            ctx.log(f"generator {post['id']}: no magnet")
            return None
        magnet, parsed = normalize_magnet(html.unescape(magnet_match.group(0)), title=title)
        return TorrentItem(
            title=title,
            page_url=post["link"],
            source="pcgamestorrents",
            magnet=magnet,
            file_size=post.get("size") or "N/A",
            upload_date=_date(post.get("date", "")),
            category="Games",
            infohash=parsed.infohash,
            trackers=parsed.trackers,
        )


def parse_wp_posts(payload: list[dict]) -> list[dict]:
    posts: list[dict] = []
    for raw in payload:
        content = html.unescape(raw.get("content", {}).get("rendered", ""))
        generator = GENERATOR_RE.search(content)
        if not generator:
            continue
        posts.append(
            {
                "id": str(raw.get("id", "")),
                "title": clean_title(
                    html.unescape(re.sub(r"<[^>]+>", "", raw.get("title", {}).get("rendered", "")))
                ),
                "date": str(raw.get("date", "")),
                "link": str(raw.get("link", "")),
                "generator": generator.group(0),
                "size": _size(content),
            }
        )
    return posts


def _size(content: str) -> str:
    text = re.sub(r"<[^>]+>", " ", content)
    match = SIZE_RE.search(text)
    return normalize_size(match.group(1)) if match else "N/A"


def _date(value: str) -> str:
    return f"{value}Z" if value and not value.endswith("Z") else value
