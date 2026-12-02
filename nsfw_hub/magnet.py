"""Magnet parsing/normalisation and ``.torrent`` -> magnet conversion.

Hydra only offers its Torrent downloader for URIs that start with ``magnet:``
(``getDownloadersForUri`` in the launcher). A plain ``.torrent`` URL yields no
downloader, so every source must end up as a magnet. Sources that publish only
a ``.torrent`` file are handled here: decode the bencode, SHA-1 the raw ``info``
dictionary, and assemble the magnet.

The normaliser also fixes the three common magnet defects:

* a 32-character base32 info-hash ("short" hash) -> 40-character hex;
* no tracker, or a single tracker -> add the public tracker list;
* HTML-escaped or duplicated trackers -> unescape and de-duplicate.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import html
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

from .config import DEFAULT_TRACKERS, MIN_TRACKERS

HEX40_RE = re.compile(r"^[0-9a-fA-F]{40}$")
BASE32_RE = re.compile(r"^[A-Z2-7]{32}$")
HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class MagnetError(ValueError):
    """Raised when a URI cannot be turned into a usable magnet."""


# ---------------------------------------------------------------------------
# Bencode
# ---------------------------------------------------------------------------


class BencodeError(ValueError):
    pass


@dataclass(slots=True)
class BNode:
    """A decoded bencode value with the byte span it occupied."""

    value: Any
    start: int
    end: int


def _parse_bencode(data: bytes, pos: int) -> tuple[BNode, int]:
    if pos >= len(data):
        raise BencodeError("unexpected end of data")

    token = data[pos : pos + 1]
    start = pos

    if token == b"i":
        end = data.find(b"e", pos)
        if end < 0:
            raise BencodeError("unterminated integer")
        try:
            value = int(data[pos + 1 : end])
        except ValueError as exc:
            raise BencodeError("invalid integer") from exc
        return BNode(value, start, end + 1), end + 1

    if token == b"l":
        pos += 1
        items: list[BNode] = []
        while pos < len(data) and data[pos : pos + 1] != b"e":
            node, pos = _parse_bencode(data, pos)
            items.append(node)
        if pos >= len(data):
            raise BencodeError("unterminated list")
        return BNode(items, start, pos + 1), pos + 1

    if token == b"d":
        pos += 1
        mapping: dict[bytes, BNode] = {}
        while pos < len(data) and data[pos : pos + 1] != b"e":
            key_node, pos = _parse_bencode(data, pos)
            if not isinstance(key_node.value, bytes):
                raise BencodeError("dictionary key is not a string")
            value_node, pos = _parse_bencode(data, pos)
            mapping[key_node.value] = value_node
        if pos >= len(data):
            raise BencodeError("unterminated dictionary")
        return BNode(mapping, start, pos + 1), pos + 1

    colon = data.find(b":", pos)
    if colon < 0:
        raise BencodeError("missing string length")
    try:
        length = int(data[pos:colon])
    except ValueError as exc:
        raise BencodeError("invalid string length") from exc
    if length < 0:
        raise BencodeError("negative string length")
    string_start = colon + 1
    string_end = string_start + length
    if string_end > len(data):
        raise BencodeError("string runs past end of data")
    return BNode(data[string_start:string_end], start, string_end), string_end


def bdecode(data: bytes) -> BNode:
    node, _ = _parse_bencode(data, 0)
    return node


def _text(node: BNode | None) -> str | None:
    if node is None or not isinstance(node.value, bytes):
        return None
    return node.value.decode("utf-8", "replace")


def torrent_to_magnet(
    data: bytes,
    *,
    title: str | None = None,
    add_trackers: bool = True,
) -> tuple[str, str, str | None, list[str]]:
    """Convert raw ``.torrent`` bytes to ``(magnet, infohash, name, trackers)``."""
    root = bdecode(data)
    if not isinstance(root.value, dict):
        raise BencodeError("torrent root is not a dictionary")

    info = root.value.get(b"info")
    if info is None or not isinstance(info.value, dict):
        raise BencodeError("torrent has no info dictionary")

    infohash = hashlib.sha1(data[info.start : info.end]).hexdigest()

    name = _text(info.value.get(b"name.utf-8")) or _text(info.value.get(b"name"))

    trackers: list[str] = []
    announce = _text(root.value.get(b"announce"))
    if announce:
        trackers.append(announce)

    announce_list = root.value.get(b"announce-list")
    if announce_list is not None and isinstance(announce_list.value, list):
        for tier in announce_list.value:
            if not isinstance(tier.value, list):
                continue
            for tracker in tier.value:
                text = _text(tracker)
                if text:
                    trackers.append(text)

    trackers = dedupe_trackers(trackers)
    magnet = build_magnet(
        infohash,
        name=title or name,
        trackers=trackers,
        add_trackers=add_trackers,
    )
    return magnet, infohash, name, trackers


# ---------------------------------------------------------------------------
# Magnet handling
# ---------------------------------------------------------------------------


@dataclass
class Magnet:
    infohash: str
    display_name: str | None = None
    trackers: list[str] = field(default_factory=list)
    extra: dict[str, list[str]] = field(default_factory=dict)


def normalize_hash(value: str) -> str:
    """Return a 40-character lowercase hex info-hash.

    Accepts 40-hex and 32-character base32 hashes. A v2-only 64-hex hash is
    rejected because Hydra's BitTorrent downloader asks libtorrent for a
    ``btih`` torrent and v2-only torrents are not usable through that path.
    """
    value = value.strip()
    if HEX40_RE.match(value):
        return value.lower()
    if BASE32_RE.match(value.upper()):
        padded = value.upper() + "=" * (-len(value) % 8)
        try:
            raw = base64.b32decode(padded)
        except (binascii.Error, ValueError) as exc:
            raise MagnetError(f"invalid base32 info-hash: {value!r}") from exc
        if len(raw) != 20:
            raise MagnetError(f"base32 info-hash is not 20 bytes: {value!r}")
        return raw.hex()
    if HEX64_RE.match(value):
        raise MagnetError("v2-only (64-hex) info-hash is not supported by Hydra")
    raise MagnetError(f"invalid info-hash: {value!r}")


def dedupe_trackers(trackers: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for tracker in trackers:
        tracker = html.unescape(tracker).strip()
        if not tracker:
            continue
        key = tracker.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(tracker)
    return out


def parse_magnet(uri: str) -> Magnet:
    uri = html.unescape(uri.strip())
    if not uri.lower().startswith("magnet:"):
        raise MagnetError("not a magnet URI")

    parts = urlsplit(uri)
    params = parse_qs(parts.query, keep_blank_values=True)

    infohash: str | None = None
    for xt in params.get("xt", []):
        if xt.lower().startswith("urn:btih:"):
            infohash = normalize_hash(xt[len("urn:btih:") :])
            break
    if infohash is None:
        raise MagnetError("magnet has no urn:btih info-hash")

    display_name = params.get("dn", [None])[0]
    trackers = dedupe_trackers(params.get("tr", []))

    extra: dict[str, list[str]] = {}
    for key in ("xl", "xs", "ws", "as", "so"):
        if key in params:
            extra[key] = params[key]

    return Magnet(
        infohash=infohash,
        display_name=html.unescape(display_name) if display_name else None,
        trackers=trackers,
        extra=extra,
    )


def build_magnet(
    infohash: str,
    *,
    name: str | None = None,
    trackers: list[str] | None = None,
    extra: dict[str, list[str]] | None = None,
    add_trackers: bool = True,
    default_trackers: list[str] | None = None,
) -> str:
    info_hash = normalize_hash(infohash)
    tracker_list = dedupe_trackers(list(trackers or []))

    if add_trackers:
        defaults = default_trackers if default_trackers is not None else DEFAULT_TRACKERS
        if len(tracker_list) < MIN_TRACKERS:
            tracker_list = dedupe_trackers(tracker_list + defaults)

    pieces = [f"xt=urn:btih:{info_hash}"]
    if name:
        pieces.append(f"dn={quote(name, safe='')}")
    for tracker in tracker_list:
        pieces.append(f"tr={quote(tracker, safe='')}")
    for key, values in (extra or {}).items():
        for value in values:
            pieces.append(f"{key}={quote(value, safe='')}")
    return "magnet:?" + "&".join(pieces)


def normalize_magnet(
    uri: str,
    *,
    title: str | None = None,
    add_trackers: bool = True,
    default_trackers: list[str] | None = None,
) -> tuple[str, Magnet]:
    parsed = parse_magnet(uri)
    name = parsed.display_name or title
    trackers = parsed.trackers
    if add_trackers:
        defaults = default_trackers if default_trackers is not None else DEFAULT_TRACKERS
        if len(trackers) < MIN_TRACKERS:
            trackers = dedupe_trackers(trackers + defaults)
    magnet = build_magnet(
        parsed.infohash,
        name=name,
        trackers=trackers,
        extra=parsed.extra,
        add_trackers=False,
    )
    parsed.trackers = trackers
    if name and not parsed.display_name:
        parsed.display_name = name
    return magnet, parsed


def is_valid_magnet(uri: str) -> bool:
    try:
        parse_magnet(uri)
    except MagnetError:
        return False
    return True


def infohash_from_magnet(uri: str) -> str | None:
    try:
        return parse_magnet(uri).infohash
    except MagnetError:
        return None
