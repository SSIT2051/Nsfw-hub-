"""Per-source incremental state with atomic writes."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .normalize import now_iso


@dataclass
class SourceState:
    version: int = 1
    updated: str = ""
    known: dict[str, dict[str, Any]] = field(default_factory=dict)
    cursor: dict[str, Any] = field(default_factory=dict)

    def known_ids(self) -> set[str]:
        return set(self.known)

    def remember(self, item_id: str, payload: dict[str, Any]) -> None:
        self.known[item_id] = payload

    def prune(self, seen_ids: set[str]) -> int:
        before = len(self.known)
        self.known = {key: value for key, value in self.known.items() if key in seen_ids}
        return before - len(self.known)


class StateStore:
    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def path(self, slug: str) -> Path:
        return self.directory / f"{slug}.json"

    def load(self, slug: str) -> SourceState:
        path = self.path(slug)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return SourceState()
        if not isinstance(raw, dict):
            return SourceState()
        return SourceState(
            version=int(raw.get("version", 1)),
            updated=str(raw.get("updated", "")),
            known=raw.get("known", {}) if isinstance(raw.get("known"), dict) else {},
            cursor=raw.get("cursor", {}) if isinstance(raw.get("cursor"), dict) else {},
        )

    def save(self, slug: str, state: SourceState) -> None:
        state.updated = now_iso()
        atomic_write_json(self.path(slug), state_to_dict(state))


def state_to_dict(state: SourceState) -> dict[str, Any]:
    return {
        "version": state.version,
        "updated": state.updated,
        "known": state.known,
        "cursor": state.cursor,
    }


def atomic_write_json(path: Path, payload: Any, *, indent: int | None = 2) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            separators = (",", ":") if indent is None else None
            json.dump(
                payload,
                handle,
                ensure_ascii=False,
                indent=indent,
                separators=separators,
                sort_keys=False,
            )
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def atomic_write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
