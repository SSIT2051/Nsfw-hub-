"""Validation rules for the strict Hydra feed format."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .config import HYDRA_DDL_PREFIXES
from .magnet import MagnetError, parse_magnet

ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
REQUIRED_ENTRY_KEYS = {"title", "uris", "uploadDate", "fileSize"}


class FeedValidationError(ValueError):
    pass


def is_supported_ddl_uri(uri: str) -> bool:
    if not isinstance(uri, str) or uri.startswith("magnet:"):
        return False
    if any(uri.startswith(prefix) for prefix in HYDRA_DDL_PREFIXES):
        return True
    parsed = urlsplit(uri)
    host = (parsed.hostname or "").lower()
    if host in {"archive.org", "www.archive.org"}:
        return parsed.path.startswith("/download/") and bool(
            re.search(r"\.[A-Za-z0-9]{1,10}$", parsed.path)
        )
    if host.endswith(".archive.org"):
        return "/items/" in parsed.path and bool(
            re.search(r"\.[A-Za-z0-9]{1,10}$", parsed.path)
        )
    return False


def validate_feed(
    feed: Any, *, min_entries: int = 1, allow_ddl: bool = False
) -> list[str]:
    errors: list[str] = []
    if not isinstance(feed, dict):
        return ["feed is not a JSON object"]
    if not isinstance(feed.get("name"), str) or not feed["name"].strip():
        errors.append("top-level 'name' is missing or empty")
    downloads = feed.get("downloads")
    if not isinstance(downloads, list):
        errors.append("top-level 'downloads' is missing or not a list")
        return errors
    if len(downloads) < min_entries:
        errors.append(f"feed has {len(downloads)} entries, minimum is {min_entries}")

    seen_uris: set[str] = set()
    seen_entries: set[tuple[str, str]] = set()

    for index, entry in enumerate(downloads):
        prefix = f"entry[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{prefix} is not an object")
            continue
        missing = REQUIRED_ENTRY_KEYS - set(entry)
        if missing:
            errors.append(f"{prefix} missing keys: {sorted(missing)}")
            continue

        title = entry.get("title")
        if not isinstance(title, str) or not title.strip():
            errors.append(f"{prefix} has an empty title")

        uris = entry.get("uris")
        if not isinstance(uris, list) or not uris:
            errors.append(f"{prefix} has no uris")
            continue

        entry_hashes: set[str] = set()
        entry_keys: set[str] = set()
        for uri in uris:
            if not isinstance(uri, str):
                errors.append(f"{prefix} has a non-string uri")
                continue
            if uri.startswith("magnet:?"):
                try:
                    magnet = parse_magnet(uri)
                except MagnetError as exc:
                    errors.append(f"{prefix} invalid magnet: {exc}")
                    continue
                key = magnet.infohash
                entry_hashes.add(magnet.infohash)
            elif allow_ddl and is_supported_ddl_uri(uri):
                key = uri
            else:
                errors.append(
                    f"{prefix} uri is not a magnet or supported DDL link: {uri[:60]!r}"
                )
                continue
            if uri in seen_uris:
                errors.append(f"{prefix} duplicate uri across feed: {key}")
            seen_uris.add(uri)
            entry_keys.add(key)
        if len(entry_hashes) > 1:
            errors.append(f"{prefix} has several different info-hashes in one entry")

        upload_date = entry.get("uploadDate")
        if not isinstance(upload_date, str) or not ISO_RE.match(upload_date):
            errors.append(f"{prefix} uploadDate is not ISO-8601 UTC: {upload_date!r}")

        file_size = entry.get("fileSize")
        if not isinstance(file_size, str) or not file_size.strip():
            errors.append(f"{prefix} fileSize is empty")

        for entry_key in entry_keys:
            key = (str(title), entry_key)
            if key in seen_entries:
                errors.append(f"{prefix} duplicate entry: {title!r} {entry_key}")
            seen_entries.add(key)

    return errors


def validate_feed_file(
    path: Path, *, min_entries: int = 1, allow_ddl: bool = False
) -> list[str]:
    try:
        feed = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"cannot read {path}: {exc}"]
    return validate_feed(feed, min_entries=min_entries, allow_ddl=allow_ddl)


def assert_feed_sane(
    new_count: int,
    old_count: int,
    *,
    full: bool,
    force: bool,
    min_ratio: float,
    min_entries: int = 1,
) -> None:
    if new_count < min_entries:
        raise FeedValidationError(
            f"refusing to write a feed with {new_count} entries (minimum {min_entries})"
        )
    if not full and not force and old_count and new_count < old_count * min_ratio:
        raise FeedValidationError(
            f"refusing to shrink feed from {old_count} to {new_count} entries "
            f"(<{min_ratio:.0%}); use --force or --full to override"
        )
