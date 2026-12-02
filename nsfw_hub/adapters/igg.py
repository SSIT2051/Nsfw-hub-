"""IGG Games direct-download links.

IGG publishes games as WordPress posts. Each post links to a ``bluemediafiles``
generator for GoFile, 1Fichier and other hosts. The generator is a five-second
JavaScript countdown, so a headless browser resolves it to the final host URL;
the resulting link is emitted as a Hydra DDL URI rather than a magnet.
"""

from __future__ import annotations

import html
import re
from ..browser import BrowserError, BrowserUnavailable, resolve_href
from ..models import TorrentItem
from ..normalize import clean_title, is_junk_title, normalize_date, normalize_size
from ..validate import is_supported_ddl_uri
from .base import BaseAdapter, FetchContext

BASE = "https://igg-games.com"
POST_RE = re.compile(
    r'href="(https://igg-games\.com/[^"#?]+-free-download\.html)"', re.I
)
TITLE_RE = re.compile(
    r'<h1[^>]*class="[^"]*uk-article-title[^"]*"[^>]*>(.*?)</h1>', re.S | re.I
)
DATE_RE = re.compile(r'<time[^>]+datetime="([^"]+)"', re.I)
SIZE_RE = re.compile(
    r'(?:Game Size|Release Size|Size)\s*[:\-]?\s*([0-9][0-9.,]*\s*(?:GB|MB|GiB|MiB))',
    re.I,
)
DDL_RE = re.compile(
    r'<b[^>]*class="[^"]*uk-heading-bullet[^"]*"[^>]*>\s*Link\s+([^:<]+):</b>'
    r'\s*(?:<br\s*/?>)?\s*<a[^>]+href="(https://bluemediafiles\.com/url-generator\.php\?url=[^"]+)"',
    re.S | re.I,
)

SUPPORTED_LABELS = {
    "gofile",
    "1fichier",
    "pixeldrain",
    "mediafire",
    "datanodes",
    "fuckingfast",
    "vikingfile",
    "rootz",
    "filekeeper",
}


class IGGAdapter(BaseAdapter):
    slug = "igg"
    default_limit = 15

    def fetch(self, ctx: FetchContext) -> list[TorrentItem]:
        limit = self.effective_limit(ctx)
        posts = self._list_posts(ctx)
        items: list[TorrentItem] = []
        seen_posts: set[str] = set()

        for post_url in posts:
            if limit and len(items) >= limit:
                break
            if post_url in seen_posts:
                continue
            seen_posts.add(post_url)

            cached = ctx.state.known.get(post_url)
            if cached and not ctx.full:
                item = TorrentItem.from_dict(cached)
                if item and item.ddl_uri:
                    items.append(item)
                    continue

            try:
                page = ctx.http.get(post_url).text
            except Exception as exc:  # noqa: BLE001
                ctx.log(f"post failed {post_url}: {exc}")
                continue

            item = self._parse_post(ctx, post_url, page)
            if item is None:
                continue
            items.append(item)
            ctx.state.remember(post_url, item.to_dict())

        if ctx.full:
            ctx.state.prune(seen_posts)
        ctx.log(f"collected {len(items)} direct-download entries")
        return self.cap(items, limit)

    def _list_posts(self, ctx: FetchContext) -> list[str]:
        posts: list[str] = []
        seen: set[str] = set()
        pages = max(1, ctx.max_pages)
        for page in range(1, pages + 1):
            url = f"{BASE}/" if page == 1 else f"{BASE}/page/{page}/"
            try:
                body = ctx.http.get(url).text
            except Exception as exc:  # noqa: BLE001
                ctx.log(f"listing failed {url}: {exc}")
                break
            for link in POST_RE.findall(body):
                if link not in seen:
                    seen.add(link)
                    posts.append(link)
            if not POST_RE.search(body):
                break
        ctx.log(f"found {len(posts)} game posts")
        return posts

    def _parse_post(
        self, ctx: FetchContext, post_url: str, page: str
    ) -> TorrentItem | None:
        title = self._title(page)
        if not title or is_junk_title(title):
            return None

        for label, generator in parse_igg_ddl(page):
            key = re.sub(r"\s+", "", label).lower()
            if key not in SUPPORTED_LABELS:
                continue
            try:
                href = resolve_href(
                    generator,
                    "#btn-download:not(.disabled)",
                    timeout_ms=25_000,
                    wait_ms=1_000,
                )
                response = ctx.http.get(href)
                final_url = response.url
            except BrowserUnavailable:
                raise
            except BrowserError as exc:
                ctx.log(f"{title!r}: {label} generator failed: {exc}")
                continue
            except Exception as exc:  # noqa: BLE001
                ctx.log(f"{title!r}: {label} generator failed: {exc}")
                continue
            if not is_supported_ddl_uri(final_url):
                ctx.log(f"{title!r}: {label} resolved to unsupported {final_url}")
                continue

            text = _text(page)
            size_match = SIZE_RE.search(text)
            date_match = DATE_RE.search(page)
            return TorrentItem(
                title=title,
                page_url=post_url,
                source="igg",
                ddl_uri=final_url,
                file_size=normalize_size(size_match.group(1) if size_match else None),
                upload_date=normalize_date(date_match.group(1) if date_match else None),
                category="DDL games",
                extra={"host": label.strip(), "generator": generator},
            )
        ctx.log(f"{title!r}: no supported DDL link")
        return None

    @staticmethod
    def _title(page: str) -> str:
        match = TITLE_RE.search(page)
        if not match:
            match = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
        if not match:
            return ""
        title = html.unescape(re.sub(r"<[^>]+>", "", match.group(1)))
        title = re.sub(r"\s+Free Download\b.*$", "", title, flags=re.I)
        return clean_title(title)


def parse_igg_ddl(page: str) -> list[tuple[str, str]]:
    """Return supported host labels and their generator URLs."""
    return [
        (label.strip(), generator)
        for label, generator in DDL_RE.findall(page)
        if re.sub(r"\s+", "", label).lower() in SUPPORTED_LABELS
    ]


def _text(page: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page))
