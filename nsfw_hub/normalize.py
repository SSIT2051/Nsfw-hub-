"""Normalise titles, file sizes and dates into Hydra-friendly values."""

from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

SIZE_UNITS = {
    "b": 1,
    "byte": 1,
    "bytes": 1,
    "кб": 1024,
    "kb": 1024,
    "kib": 1024,
    "мб": 1024**2,
    "mb": 1024**2,
    "mib": 1024**2,
    "гб": 1024**3,
    "gb": 1024**3,
    "gib": 1024**3,
    "тб": 1024**4,
    "tb": 1024**4,
    "tib": 1024**4,
    "пб": 1024**5,
    "pb": 1024**5,
    "pib": 1024**5,
}

SIZE_RE = re.compile(r"([0-9][0-9\s.,]*)\s*([A-Za-zА-Яа-я]+)")

TITLE_TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")

TRAILING_SITE_RE = re.compile(
    r"(?:\s*[-–—|:]\s*)?\s*(?:torrent\s*)?(?:free\s*)?(?:download|torrent)\s*$",
    re.IGNORECASE,
)
TRAILING_PLATFORM_RE = re.compile(
    r"\s*[-–—|]\s*(?:pc|windows|mac|linux|android|ios)\s*(?:game|games)?\s*$",
    re.IGNORECASE,
)
LEADING_LABEL_RE = re.compile(
    r"^\s*\[(?:pc\s*game|game|torrent|download)\]\s*",
    re.IGNORECASE,
)

# Titles that are not a game release. Applied to listing/blog titles.
JUNK_RE = re.compile(
    r"(?:^|\b)(?:"
    r"soundtrack|ost|original\s+soundtrack|"
    r"artbook|art\s*book|wallpaper|"
    r"walkthrough|cheat|trainer|"
    r"patch|hotfix|update\s*only|"
    r"mod\s*(?:pack|only)?|"
    r"save\s*(?:file|game)?|gallery|"
    r"request|requests|giveaway|"
    r"upcoming\s+repacks?|"
    r"all\s+my\s+repacks?|"
    r"troubleshooting|faq|support|"
    r"how\s+to|tutorial|guide|"
    r"news|announcement|weekly|"
    r"donat(?:e|ion)|advert"
    r")(?:\b|$)",
    re.IGNORECASE,
)

GAME_KEYWORDS_RE = re.compile(
    r"(?:"
    r"game|gaming|eroge|visual\s+novel|dating\s+sim|"
    r"rpg|simulator|simulation|platformer|puzzle|"
    r"hentai|adult|nsfw|porn|sex|lewd|ecchi|"
    r"galgame|doujin|dōjin|"
    r"repack|gog|steam|"
    r"pc|windows|android|linux|mac"
    r")",
    re.IGNORECASE,
)


def format_bytes(value: int | float | None) -> str:
    if value is None:
        return "N/A"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "N/A"
    if number <= 0:
        return "N/A"

    tb = number / 1024**4
    if tb >= 1:
        return f"{tb:.2f} TB" if tb < 10 else f"{tb:.1f} TB"
    gb = number / 1024**3
    if gb >= 1:
        return f"{gb:.2f} GB" if gb < 10 else f"{gb:.1f} GB"
    mb = number / 1024**2
    if mb >= 1:
        return f"{mb:.2f} MB" if mb < 10 else f"{mb:.1f} MB"
    kb = number / 1024
    if kb >= 1:
        return f"{kb:.0f} KB"
    return f"{int(number)} B"


def parse_size_to_bytes(value: str) -> int | None:
    text = html.unescape(value or "").strip()
    if not text or text.upper() in {"N/A", "NA", "UNKNOWN", "-", "?"}:
        return None
    match = SIZE_RE.search(text)
    if not match:
        if text.isdigit():
            return int(text)
        return None

    raw_number, raw_unit = match.group(1), match.group(2).lower()
    number = raw_number.replace(" ", "")
    if "," in number and "." in number:
        number = number.replace(",", "")
    elif "," in number:
        head, _, tail = number.rpartition(",")
        number = f"{head.replace(',', '')}.{tail}" if len(tail) != 3 else number.replace(",", "")
    try:
        amount = float(number)
    except ValueError:
        return None

    multiplier = SIZE_UNITS.get(raw_unit)
    if multiplier is None:
        return None
    return int(amount * multiplier)


def normalize_size(value: str | int | float | None) -> str:
    """Return a Hydra-friendly size such as ``1.50 GB`` or ``N/A``."""
    if value is None:
        return "N/A"
    if isinstance(value, (int, float)):
        return format_bytes(value)
    text = str(value).strip()
    if not text:
        return "N/A"
    parsed = parse_size_to_bytes(text)
    if parsed is None:
        return "N/A"
    return format_bytes(parsed)


DATE_FORMATS = (
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d %b %Y %H:%M:%S",
    "%d %B %Y %H:%M:%S",
    "%d %b %Y",
    "%d %B, %Y",
    "%B %d, %Y",
    "%B %d %Y",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
)


def normalize_date(value: str | int | float | datetime | None) -> str:
    """Return an ISO-8601 UTC timestamp (``...Z``). Falls back to now."""
    if value is None or value == "":
        return now_iso()
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, (int, float)):
        dt = _from_epoch(value)
    else:
        text = html.unescape(str(value)).strip()
        if not text:
            return now_iso()
        if text.isdigit():
            dt = _from_epoch(int(text))
        else:
            text = re.sub(r"(\d+)(?:st|nd|rd|th)\b", r"\1", text, flags=re.IGNORECASE)
            text = re.sub(r"\s+", " ", text)
            dt = _parse_text_date(text)
            if dt is None:
                return now_iso()

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _from_epoch(value: int | float) -> datetime:
    number = float(value)
    if number > 10_000_000_000:  # milliseconds
        number /= 1000.0
    return datetime.fromtimestamp(number, tz=timezone.utc)


def _parse_text_date(text: str) -> datetime | None:
    # ISO-8601 dates from WordPress, JSON-LD and <time datetime="...">.
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        pass
    # RFC 2822 / RSS dates.
    try:
        return parsedate_to_datetime(text)
    except (TypeError, ValueError, OverflowError):
        pass
    # "2026-12-02 17:37 UTC" -> "2026-12-02 17:37"
    stripped = re.sub(r"\s+(?:UTC|GMT)$", "", text, flags=re.IGNORECASE)
    for candidate in (text, stripped):
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(candidate, fmt)
            except ValueError:
                continue
    return None


RELATIVE_RE = re.compile(
    r"(\d+)\s+(second|minute|hour|day|week|month|year)s?\s+ago", re.IGNORECASE
)
_RELATIVE_SECONDS = {
    "second": 1,
    "minute": 60,
    "hour": 3600,
    "day": 86400,
    "week": 604800,
    "month": 2592000,
    "year": 31536000,
}


def parse_relative_date(text: str, *, now: datetime | None = None) -> str | None:
    """Turn "48 minutes ago" / "3 days ago" into an ISO-8601 UTC timestamp."""
    match = RELATIVE_RE.search(text or "")
    if not match:
        return None
    amount = int(match.group(1))
    unit = match.group(2).lower()
    base = now or datetime.now(timezone.utc)
    moment = base - timedelta(seconds=amount * _RELATIVE_SECONDS[unit])
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def clean_title(raw: str) -> str:
    title = html.unescape(TITLE_TAG_RE.sub(" ", raw or ""))
    title = title.replace("\u00a0", " ")
    title = WHITESPACE_RE.sub(" ", title).strip()
    title = LEADING_LABEL_RE.sub("", title)
    title = TRAILING_SITE_RE.sub("", title)
    title = TRAILING_PLATFORM_RE.sub("", title)
    title = WHITESPACE_RE.sub(" ", title).strip(" -–—:|")
    return title


def match_key(title: str) -> str:
    """Loose key used to group the same game across sources.

    Version numbers, repack labels, years, platforms and release groups are
    removed so ``Game v1.2 [FitGirl]`` and ``Game (2024) RUNE`` collide.
    """
    text = clean_title(title).lower()
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", text)
    text = re.sub(
        r"\b(?:v?\d+(?:\.\d+){1,4}|repack|fitgirl|dodi|gog|steam|"
        r"codex|plaza|tenoke|rune|skidrow|elamigos|razor1911|"
        r"pc|windows|linux|mac|android|ios|multi\d*)\b",
        " ",
        text,
    )
    # Keep Unicode letters/digits so CJK and accented titles still get a key.
    text = re.sub(r"[^\w]+", " ", text, flags=re.UNICODE)
    text = text.replace("_", " ")
    return WHITESPACE_RE.sub(" ", text).strip()


def is_junk_title(title: str) -> bool:
    return bool(JUNK_RE.search(clean_title(title)))


def looks_like_game(title: str) -> bool:
    return bool(GAME_KEYWORDS_RE.search(clean_title(title)))
