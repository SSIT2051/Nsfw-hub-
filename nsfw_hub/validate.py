"""Validation rules for the strict Hydra feed format."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .magnet import MagnetError, parse_magnet

ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
REQUIRED_ENTRY_KEYS = {"title", "uris", "uploadDate", "fileSize"}


class FeedValidationError(ValueError):
    pass


def validate_feed(feed: Any, *, min_entries: int = 1) -> list[str]:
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
        for uri in uris:
            if not isinstance(uri, str):
                errors.append(f"{prefix} has a non-string uri")
                continue
            if not uri.startswith("magnet:?"):
                errors.append(f"{prefix} uri is not a magnet: {uri[:60]!r}")
                continue
            try:
                magnet = parse_magnet(uri)
            except MagnetError as exc:
                errors.append(f"{prefix} invalid magnet: {exc}")
                continue
            if uri in seen_uris:
                errors.append(f"{prefix} duplicate uri across feed: {magnet.infohash}")
            seen_uris.add(uri)
            entry_hashes.add(magnet.infohash)
        if len(entry_hashes) > 1:
            errors.append(f"{prefix} has several different info-hashes in one entry")

        upload_date = entry.get("uploadDate")
        if not isinstance(upload_date, str) or not ISO_RE.match(upload_date):
            errors.append(f"{prefix} uploadDate is not ISO-8601 UTC: {upload_date!r}")

        file_size = entry.get("fileSize")
        if not isinstance(file_size, str) or not file_size.strip():
            errors.append(f"{prefix} fileSize is empty")

        for infohash in entry_hashes:
            key = (str(title), infohash)
            if key in seen_entries:
                errors.append(f"{prefix} duplicate entry: {title!r} {infohash}")
            seen_entries.add(key)

    return errors


def validate_feed_file(path: Path, *, min_entries: int = 1) -> list[str]:
    try:
        feed = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"cannot read {path}: {exc}"]
    return validate_feed(feed, min_entries=min_entries)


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
