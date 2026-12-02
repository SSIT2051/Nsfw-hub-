"""Command-line interface for the torrent hub builder."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .build import BuildOptions, run_build, run_health
from .config import (
    CATALOG,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_STATE_DIR,
    DEFAULT_TIMEOUT,
    DEFAULT_WORKERS,
    DDL_FEED,
    DDL_LABELED_FEED,
    HUB_FEED,
    HUB_LABELED_FEED,
    PER_SOURCE_DIR,
)
from .registry import SOURCES, SOURCE_BY_SLUG, enabled_sources
from .validate import validate_feed_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nsfw_hub",
        description="Build Hydra Launcher torrent feeds from several game sources.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="fetch sources and write the feeds")
    build.add_argument("--source", action="append", dest="sources", metavar="SLUG", help="source slug (repeatable; 'all' for every source)")
    build.add_argument("--full", action="store_true", help="full rebuild (do not merge the previous feed)")
    build.add_argument("--force", action="store_true", help="allow a feed to shrink")
    build.add_argument("--limit", type=int, default=0, help="max entries per source (0 = adapter default)")
    build.add_argument("--max-pages", type=int, default=None, help="max listing pages per source")
    build.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="sources fetched in parallel")
    build.add_argument("--delay", type=float, default=None, help="seconds between requests to one host")
    build.add_argument("--budget", type=int, default=None, help="max HTTP requests per source")
    build.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="HTTP timeout in seconds")
    build.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    build.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    build.add_argument("--allow-small", action="store_true", help="write feeds with fewer than the minimum entries")
    build.add_argument("--prune", action="store_true", help="prune stale incremental state")
    build.add_argument("--dry-run", action="store_true", help="fetch and report without writing files")
    build.add_argument("--verbose", action="store_true")

    check = sub.add_parser("check", help="validate the generated feeds")
    check.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    check.add_argument("--allow-small", action="store_true")

    sources = sub.add_parser("sources", help="list the registered torrent sites")
    sources.add_argument("--json", action="store_true", help="print JSON")

    health = sub.add_parser("health", help="probe every registered site and write health.json")
    health.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    health.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    health.add_argument("--dry-run", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "build":
        options = BuildOptions(
            output_dir=args.output_dir,
            state_dir=args.state_dir,
            sources=args.sources,
            full=args.full,
            force=args.force,
            limit=args.limit,
            max_pages=args.max_pages,
            workers=args.workers,
            delay=args.delay,
            budget=args.budget,
            timeout=args.timeout,
            allow_small=args.allow_small,
            prune=args.prune,
            dry_run=args.dry_run,
            verbose=args.verbose,
        )
        report = run_build(options)
        print()
        print(f"Combined feed: {report.combined_count} unique torrents")
        if report.ddl_count:
            print(f"DDL feed: {report.ddl_count} unique direct-download entries")
        for path in report.written:
            print(f"Wrote {path}")
        for error in report.errors:
            print(f"WARNING: {error}", file=sys.stderr)
        if not report.written and not args.dry_run:
            return 1
        return 0

    if args.command == "check":
        return _check(args.output_dir, allow_small=args.allow_small)

    if args.command == "sources":
        return _sources(as_json=args.json)

    if args.command == "health":
        health = run_health(
            BuildOptions(
                output_dir=args.output_dir,
                timeout=args.timeout,
                dry_run=args.dry_run,
            )
        )
        for entry in health["sources"]:
            line = f"{entry['slug']:<24} {entry['status']:<14} {entry.get('httpStatus') or '-'}"
            if entry.get("error"):
                line += f"  {entry['error'][:80]}"
            print(line)
        return 0

    return 1


def _check(output_dir: Path, *, allow_small: bool) -> int:
    min_entries = 0 if allow_small else 1
    paths = [
        output_dir / HUB_FEED,
        output_dir / HUB_LABELED_FEED,
        output_dir / DDL_FEED,
        output_dir / DDL_LABELED_FEED,
        output_dir / CATALOG,
    ]
    source_dir = output_dir / PER_SOURCE_DIR
    if source_dir.exists():
        paths.extend(sorted(source_dir.glob("*.json")))

    failed = False
    for path in paths:
        if not path.exists():
            if path.name in {DDL_FEED, DDL_LABELED_FEED}:
                print(f"SKIP    {path} (no DDL entries)")
                continue
            print(f"MISSING {path}")
            failed = True
            continue
        if path.name == CATALOG:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                count = data.get("count")
                print(f"OK      {path} ({count} catalog entries)")
            except (OSError, json.JSONDecodeError) as exc:
                print(f"INVALID {path}: {exc}")
                failed = True
            continue
        spec = SOURCE_BY_SLUG.get(path.stem)
        allow_ddl = path.name in {DDL_FEED, DDL_LABELED_FEED} or bool(spec and spec.ddl)
        errors = validate_feed_file(
            path, min_entries=min_entries, allow_ddl=allow_ddl
        )
        if errors:
            failed = True
            print(f"INVALID {path}")
            for error in errors[:10]:
                print(f"        {error}")
        else:
            print(f"OK      {path}")
    return 1 if failed else 0


def _sources(*, as_json: bool) -> int:
    if as_json:
        print(
            json.dumps(
                [
                    {
                        "slug": spec.slug,
                        "name": spec.name,
                        "homepage": spec.homepage,
                        "mirrors": spec.mirrors,
                        "kind": spec.kind,
                        "enabled": spec.enabled,
                        "requiresAuth": spec.requires_auth,
                        "robotsBlocked": spec.robots_blocked,
                        "notes": spec.notes,
                    }
                    for spec in SOURCES
                ],
                indent=2,
            )
        )
        return 0

    print(f"{'SLUG':<24} {'ENABLED':<8} {'KIND':<8} NAME")
    for spec in SOURCES:
        print(f"{spec.slug:<24} {str(spec.enabled):<8} {spec.kind:<8} {spec.name}")
        if not spec.enabled:
            print(f"    {spec.notes}")
    print(f"\n{len(enabled_sources())} enabled of {len(SOURCES)} registered sources")
    return 0
