"""Build pipeline: fetch sources, normalise, merge and write Hydra feeds."""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .adapters import get_adapter
from .adapters.base import FetchContext
from .browser import BrowserUnavailable
from .config import (
    CATALOG,
    DDL_FEED,
    DDL_LABELED_FEED,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_STATE_DIR,
    DEFAULT_TIMEOUT,
    DEFAULT_WORKERS,
    HEALTH,
    HUB_FEED,
    HUB_LABELED_FEED,
    META_DIR,
    MIN_FEED_ENTRIES,
    MIN_SHRINK_RATIO,
    PER_SOURCE_DIR,
    SOURCES_INDEX,
)
from .http import BudgetExceeded, FetchError, HttpClient, RobotsDisallowed
from .magnet import (
    MagnetError,
    infohash_from_magnet,
    normalize_magnet,
    torrent_to_magnet,
)
from .merge import combine_items, to_catalog, to_feed, to_labeled_feed
from .models import SourceResult, SourceSpec, TorrentItem
from .normalize import clean_title, is_junk_title, normalize_date, normalize_size, now_iso
from .registry import SOURCE_BY_SLUG, SOURCES, enabled_sources, get_source, source_labels
from .state import StateStore, atomic_write_json
from .validate import (
    FeedValidationError,
    assert_feed_sane,
    is_supported_ddl_uri,
    validate_feed,
)


@dataclass
class BuildOptions:
    output_dir: Path = DEFAULT_OUTPUT_DIR
    state_dir: Path = DEFAULT_STATE_DIR
    sources: list[str] | None = None
    full: bool = False
    force: bool = False
    limit: int = 0
    max_pages: int | None = None
    workers: int = DEFAULT_WORKERS
    delay: float | None = None
    budget: int | None = None
    timeout: int = DEFAULT_TIMEOUT
    allow_small: bool = False
    prune: bool = False
    dry_run: bool = False
    verbose: bool = False


@dataclass
class BuildReport:
    results: list[SourceResult] = field(default_factory=list)
    combined_count: int = 0
    ddl_count: int = 0
    written: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def select_sources(requested: list[str] | None) -> list[SourceSpec]:
    if not requested:
        return enabled_sources()
    if any(name.lower() == "all" for name in requested):
        return list(SOURCES)
    selected: list[SourceSpec] = []
    seen: set[str] = set()
    for slug in requested:
        if slug in seen:
            continue
        seen.add(slug)
        selected.append(get_source(slug))
    return selected


def run_build(options: BuildOptions) -> BuildReport:
    sources = select_sources(options.sources)
    results: list[SourceResult] = []
    all_items: list[TorrentItem] = []

    if options.workers and options.workers > 1 and len(sources) > 1:
        with ThreadPoolExecutor(max_workers=options.workers) as pool:
            futures = {pool.submit(build_source, spec, options): spec for spec in sources}
            for future in as_completed(futures):
                spec = futures[future]
                try:
                    result = future.result()
                except Exception as exc:  # noqa: BLE001
                    result = SourceResult(slug=spec.slug, status="error", error=str(exc))
                results.append(result)
                all_items.extend(result.items)
                _print_result(result)
    else:
        for spec in sources:
            result = build_source(spec, options)
            results.append(result)
            all_items.extend(result.items)
            _print_result(result)

    results.sort(key=lambda item: SOURCE_BY_SLUG[item.slug].priority, reverse=True)

    # A --source run updates only those feeds. Keep the other enabled sources'
    # existing feeds in the combined hub so a partial run cannot shrink it.
    torrent_pool = [item for item in all_items if item.infohash]
    ddl_pool = [item for item in all_items if item.ddl_uri]
    if options.sources:
        selected = {result.slug for result in results}
        for spec in enabled_sources():
            if spec.slug in selected:
                continue
            previous = load_previous_meta(options.output_dir, spec.slug)
            if spec.ddl:
                ddl_pool.extend(previous)
            else:
                torrent_pool.extend(previous)
    combined = combine_items(torrent_pool)
    ddl_combined = dedupe_ddl(ddl_pool)
    report = BuildReport(
        results=results,
        combined_count=len(combined),
        ddl_count=len(ddl_combined),
    )

    if options.dry_run:
        return report

    report.written.extend(_write_combined(options, combined, report.errors))
    report.written.extend(_write_ddl(options, ddl_combined, report.errors))
    report.written.append(str(_write_sources_index(options, results)))
    return report


def build_source(spec: SourceSpec, options: BuildOptions) -> SourceResult:
    started = time.monotonic()
    result = SourceResult(slug=spec.slug, active_mirror=spec.mirrors[0] if spec.mirrors else spec.homepage)

    if not spec.enabled or not spec.adapter:
        result.status = "disabled"
        result.error = spec.notes
        result.duration = time.monotonic() - started
        return result

    adapter_cls = get_adapter(spec.adapter)
    state = StateStore(options.state_dir).load(spec.slug)
    http = HttpClient(
        timeout=options.timeout,
        rate_limit=options.delay if options.delay is not None else spec.rate_limit,
        budget=options.budget or spec.budget,
        transport=spec.transport,
        robots_override=spec.robots_override,
        verbose=options.verbose,
    )
    ctx = FetchContext(
        http=http,
        spec=spec,
        limit=options.limit,
        max_pages=options.max_pages or spec.max_pages,
        full=options.full,
        state=state,
        logger=print,
        active_mirror=result.active_mirror,
    )

    raw_items: list[TorrentItem] = []
    try:
        raw_items = adapter_cls().fetch(ctx)
        result.status = "ok" if raw_items else "empty"
    except BrowserUnavailable as exc:
        result.status = "browser-required"
        result.error = str(exc)
    except RobotsDisallowed as exc:
        result.status = "robots-blocked"
        result.error = str(exc)
    except BudgetExceeded as exc:
        result.status = "budget"
        result.error = str(exc)
    except (RuntimeError, NotImplementedError) as exc:
        message = str(exc)
        result.status = "auth-required" if ("cookie" in message.lower() or "auth" in message.lower()) else "error"
        result.error = message
    except Exception as exc:  # noqa: BLE001
        result.status = "error"
        result.error = str(exc)
    finally:
        result.requests = http.requests
        result.duration = time.monotonic() - started

    old_items = [] if options.full else load_previous_meta(options.output_dir, spec.slug)

    if result.status in {"error", "robots-blocked", "budget", "auth-required", "browser-required"}:
        result.items = old_items
        return result

    try:
        new_items = normalize_items(raw_items, spec, http)
    except Exception as exc:  # noqa: BLE001
        result.status = "error"
        result.error = f"normalisation failed: {exc}"
        result.items = old_items
        return result

    result.fetched = len(raw_items)
    result.dropped = max(0, len(raw_items) - len(new_items))
    merged = merge_items(old_items, new_items, ddl=spec.ddl)
    result.reused = max(0, len(merged) - len(new_items))

    if not merged:
        result.status = "empty"
        result.items = []
        return result

    try:
        assert_feed_sane(
            len(merged),
            len(old_items),
            full=options.full,
            force=options.force,
            min_ratio=MIN_SHRINK_RATIO,
            min_entries=0 if options.allow_small else MIN_FEED_ENTRIES,
        )
    except FeedValidationError as exc:
        result.status = "kept-previous"
        result.error = str(exc)
        result.items = old_items
        return result

    feed = to_feed(_feed_name(spec), merged)
    errors = validate_feed(
        feed,
        min_entries=0 if options.allow_small else MIN_FEED_ENTRIES,
        allow_ddl=spec.ddl,
    )
    if errors:
        result.status = "invalid"
        result.error = "; ".join(errors[:5])
        result.items = old_items
        return result

    if not options.dry_run:
        atomic_write_json(options.output_dir / PER_SOURCE_DIR / f"{spec.slug}.json", feed, indent=None)
        write_meta(options.output_dir, spec.slug, merged)
        StateStore(options.state_dir).save(spec.slug, state)

    result.items = merged
    if result.status == "empty":
        result.status = "kept-previous"
        result.error = "source returned no new rows; previous feed kept"
    return result


def normalize_items(
    items: Iterable[TorrentItem], spec: SourceSpec, http: HttpClient
) -> list[TorrentItem]:
    out: list[TorrentItem] = []
    seen: set[str] = set()
    for item in items:
        title = clean_title(item.title)
        if not title or is_junk_title(title):
            continue

        if spec.ddl:
            if not item.ddl_uri or not is_supported_ddl_uri(item.ddl_uri):
                continue
            if item.ddl_uri in seen:
                continue
            seen.add(item.ddl_uri)
            item.title = title
            item.source = spec.slug
            item.magnet = None
            item.infohash = None
            item.trackers = []
            item.file_size = normalize_size(item.file_size)
            item.upload_date = normalize_date(item.upload_date)
            item.seeders = _int_or_none(item.seeders)
            item.leechers = _int_or_none(item.leechers)
            if not item.page_url:
                item.page_url = spec.homepage
            out.append(item)
            continue

        magnet = item.magnet
        if not magnet and item.torrent_url:
            try:
                data = http.get_bytes(item.torrent_url)
                magnet, _, _, _ = torrent_to_magnet(data, title=title)
            except Exception:
                continue
        if not magnet:
            continue

        try:
            normalized, parsed = normalize_magnet(magnet, title=title)
        except MagnetError:
            continue
        if parsed.infohash in seen:
            continue
        seen.add(parsed.infohash)

        item.title = title
        item.source = spec.slug
        item.magnet = normalized
        item.infohash = parsed.infohash
        item.trackers = parsed.trackers
        item.file_size = normalize_size(item.file_size)
        item.upload_date = normalize_date(item.upload_date)
        item.seeders = _int_or_none(item.seeders)
        item.leechers = _int_or_none(item.leechers)
        if not item.page_url:
            item.page_url = spec.homepage
        out.append(item)
    return out


def load_previous_meta(output_dir: Path, slug: str) -> list[TorrentItem]:
    """Load the rich per-source records, falling back to the strict feed."""
    path = Path(output_dir) / META_DIR / f"{slug}.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return load_previous_feed(output_dir, slug)
    raw = payload.get("items", payload) if isinstance(payload, dict) else payload
    if not isinstance(raw, list):
        return load_previous_feed(output_dir, slug)
    items = [TorrentItem.from_dict(entry) for entry in raw]
    return [item for item in items if item is not None and (item.infohash or item.ddl_uri)]


def write_meta(output_dir: Path, slug: str, items: list[TorrentItem]) -> None:
    payload = {
        "source": slug,
        "updated": now_iso(),
        "items": [item.to_dict() for item in items],
    }
    atomic_write_json(Path(output_dir) / META_DIR / f"{slug}.json", payload, indent=None)


def load_previous_feed(output_dir: Path, slug: str) -> list[TorrentItem]:
    path = Path(output_dir) / PER_SOURCE_DIR / f"{slug}.json"
    try:
        feed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    items: list[TorrentItem] = []
    for entry in feed.get("downloads", []):
        if not isinstance(entry, dict):
            continue
        uris = entry.get("uris")
        if not isinstance(uris, list) or not uris:
            continue
        uri = uris[0]
        infohash = infohash_from_magnet(uri)
        if not infohash and not is_supported_ddl_uri(uri):
            continue
        items.append(
            TorrentItem(
                title=str(entry.get("title") or ""),
                page_url="",
                source=slug,
                magnet=uri if infohash else None,
                ddl_uri=None if infohash else uri,
                file_size=str(entry.get("fileSize") or "N/A"),
                upload_date=str(entry.get("uploadDate") or now_iso()),
                infohash=infohash,
            )
        )
    return items


def merge_items(
    old: list[TorrentItem], new: list[TorrentItem], *, ddl: bool = False
) -> list[TorrentItem]:
    merged: dict[str, TorrentItem] = {}
    for item in old + new:
        key = item.ddl_uri if ddl else item.infohash
        if key:
            merged[key] = item
    return list(merged.values())


def merge_by_infohash(
    old: list[TorrentItem], new: list[TorrentItem]
) -> list[TorrentItem]:
    return merge_items(old, new, ddl=False)


def dedupe_ddl(items: Iterable[TorrentItem]) -> list[TorrentItem]:
    best: dict[str, TorrentItem] = {}
    for item in items:
        if item.ddl_uri:
            best[item.ddl_uri] = item
    return list(best.values())


def _write_combined(options: BuildOptions, combined: list[TorrentItem], errors: list[str]) -> list[str]:
    written: list[str] = []
    output = Path(options.output_dir)
    combined = combine_items(combined)
    if not combined:
        errors.append("combined feed is empty; previous hub.json kept")
        return written

    hub = to_feed("NSFW Torrent Hub", combined)
    hub_errors = validate_feed(hub, min_entries=0 if options.allow_small else MIN_FEED_ENTRIES)
    if hub_errors:
        errors.append("hub.json validation failed: " + "; ".join(hub_errors[:5]))
        return written
    atomic_write_json(output / HUB_FEED, hub, indent=None)
    written.append(str(output / HUB_FEED))

    labeled = to_labeled_feed("NSFW Torrent Hub (labeled)", combined, source_labels())
    labeled_errors = validate_feed(labeled, min_entries=0 if options.allow_small else MIN_FEED_ENTRIES)
    if not labeled_errors:
        atomic_write_json(output / HUB_LABELED_FEED, labeled, indent=None)
        written.append(str(output / HUB_LABELED_FEED))
    else:
        errors.append("hub-labeled.json validation failed: " + "; ".join(labeled_errors[:5]))

    catalog = to_catalog(combined)
    atomic_write_json(output / CATALOG, catalog, indent=None)
    written.append(str(output / CATALOG))
    return written


def _write_ddl(
    options: BuildOptions, items: list[TorrentItem], errors: list[str]
) -> list[str]:
    if not items:
        return []
    written: list[str] = []
    output = Path(options.output_dir)
    min_entries = 0 if options.allow_small else MIN_FEED_ENTRIES
    feed = to_feed("NSFW Torrent Hub — Direct Downloads", items)
    feed_errors = validate_feed(feed, min_entries=min_entries, allow_ddl=True)
    if feed_errors:
        errors.append("ddl.json validation failed: " + "; ".join(feed_errors[:5]))
        return written
    atomic_write_json(output / DDL_FEED, feed, indent=None)
    written.append(str(output / DDL_FEED))

    labeled = to_labeled_feed(
        "NSFW Torrent Hub — Direct Downloads (labeled)",
        items,
        source_labels(),
    )
    labeled_errors = validate_feed(labeled, min_entries=min_entries, allow_ddl=True)
    if labeled_errors:
        errors.append(
            "ddl-labeled.json validation failed: " + "; ".join(labeled_errors[:5])
        )
    else:
        atomic_write_json(output / DDL_LABELED_FEED, labeled, indent=None)
        written.append(str(output / DDL_LABELED_FEED))
    return written


def _write_sources_index(options: BuildOptions, results: list[SourceResult]) -> Path:
    by_slug = {result.slug: result for result in results}
    path = Path(options.output_dir) / SOURCES_INDEX
    previous: dict[str, dict] = {}
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
        previous = {
            entry["slug"]: entry
            for entry in old.get("sources", [])
            if isinstance(entry, dict) and entry.get("slug")
        }
    except (OSError, json.JSONDecodeError):
        previous = {}

    entries = []
    for spec in SOURCES:
        result = by_slug.get(spec.slug)
        entry = {
            "slug": spec.slug,
            "name": spec.name,
            "homepage": spec.homepage,
            "mirrors": spec.mirrors,
            "kind": spec.kind,
            "enabled": spec.enabled,
            "requiresAuth": spec.requires_auth,
            "authEnv": spec.auth_env,
            "robotsBlocked": spec.robots_blocked,
            "robotsOverride": spec.robots_override,
            "requiresBrowser": spec.requires_browser,
            "feedType": "ddl" if spec.ddl else "torrent",
            "permissionNote": spec.permission_note,
            "priority": spec.priority,
            "notes": spec.notes,
            "feed": f"{PER_SOURCE_DIR}/{spec.slug}.json" if spec.enabled else None,
            "entries": len(result.items) if result else 0,
            "status": result.status if result else ("disabled" if not spec.enabled else "not-run"),
            "lastError": result.error if result else (spec.notes if not spec.enabled else None),
            "requests": result.requests if result else 0,
            "durationSeconds": round(result.duration, 2) if result else 0,
        }
        # A partial run must not erase the last known result of the other sources.
        if result is None:
            feed_path = Path(options.output_dir) / PER_SOURCE_DIR / f"{spec.slug}.json"
            if feed_path.exists():
                try:
                    entry["entries"] = len(json.loads(feed_path.read_text(encoding="utf-8")).get("downloads", []))
                except (OSError, json.JSONDecodeError):
                    pass
            if spec.slug in previous:
                old_entry = previous[spec.slug]
                for key in ("entries", "status", "lastError", "requests", "durationSeconds"):
                    if key in old_entry:
                        entry[key] = old_entry[key]
        entries.append(entry)
    index = {
        "generatedAt": now_iso(),
        "hub": {
            "feed": HUB_FEED,
            "labeledFeed": HUB_LABELED_FEED,
            "ddlFeed": DDL_FEED,
            "ddlLabeledFeed": DDL_LABELED_FEED,
            "catalog": CATALOG,
        },
        "sources": entries,
    }
    path = Path(options.output_dir) / SOURCES_INDEX
    atomic_write_json(path, index)
    return path


def run_health(options: BuildOptions) -> dict:
    entries = []
    for spec in SOURCES:
        if spec.robots_blocked and not spec.robots_override:
            entries.append(_health_entry(spec, "robots-blocked", None, None, spec.notes))
            continue
        http = HttpClient(
            timeout=min(options.timeout, 20),
            rate_limit=0.2,
            budget=5,
            retries=1,
            robots_override=spec.robots_override,
        )
        started = time.monotonic()
        status = "ok"
        http_status = None
        error = None
        try:
            response = http.get(spec.homepage)
            http_status = response.status
            if response.status >= 400:
                status = "http-error"
                error = f"HTTP {response.status}"
        except RobotsDisallowed as exc:
            status = "robots-blocked"
            error = str(exc)
        except Exception as exc:  # noqa: BLE001
            status = "unreachable"
            error = str(exc)
        latency = round((time.monotonic() - started) * 1000)
        entries.append(_health_entry(spec, status, http_status, latency, error))

    health = {"generatedAt": now_iso(), "sources": entries}
    if not options.dry_run:
        atomic_write_json(Path(options.output_dir) / HEALTH, health)
    return health


def _health_entry(spec: SourceSpec, status: str, http_status: int | None, latency_ms: int | None, error: str | None) -> dict:
    return {
        "slug": spec.slug,
        "name": spec.name,
        "homepage": spec.homepage,
        "mirrors": spec.mirrors,
        "enabled": spec.enabled,
        "status": status,
        "httpStatus": http_status,
        "latencyMs": latency_ms,
        "error": error,
    }


def _feed_name(spec: SourceSpec) -> str:
    return f"NSFW Torrent Hub — {spec.name}"


def _int_or_none(value: object) -> int | None:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _print_result(result: SourceResult) -> None:
    detail = f"{len(result.items)} entries, {result.requests} requests, {result.duration:.1f}s"
    if result.error:
        detail += f" — {result.error}"
    print(f"[{result.slug}] {result.status}: {detail}", flush=True)
