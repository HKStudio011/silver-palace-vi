from __future__ import annotations

import json
from pathlib import Path

from .storage import validate_relative_path

_WORK_FIELDS = {"schema_version", "source_path", "entries"}
_ENTRY_FIELDS = {"id", "location", "source_hash", "vi", "status", "notes"}


def work_path(work_root: Path, source_path: str) -> Path:
    validate_relative_path(source_path)
    root = Path(work_root).resolve()
    path = (root / f"{source_path}.json").resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Unsafe work path for {source_path}")
    return path


def read_work(path: Path, source_path: str) -> dict:
    validate_relative_path(source_path)
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or set(data) != _WORK_FIELDS:
        raise ValueError(f"Invalid work file schema: {path}")
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValueError(f"Invalid work schema version: {path}")
    if data.get("source_path") != source_path:
        raise ValueError(f"Invalid work file identity: {path}")
    if not isinstance(data.get("entries"), list):
        raise ValueError(f"Invalid work entries: {path}")
    seen_ids: set[str] = set()
    for entry in data["entries"]:
        if not isinstance(entry, dict) or set(entry) != _ENTRY_FIELDS:
            raise ValueError(f"Invalid work entry schema: {path}")
        if any(not isinstance(entry[field], str) for field in _ENTRY_FIELDS):
            raise ValueError(f"Work entry fields must be strings: {path}")
        if entry["id"] in seen_ids:
            raise ValueError("Work entries must have unique string IDs")
        seen_ids.add(entry["id"])
    return data


def source_path_for_work(path: Path, work_root: Path) -> str:
    relative = Path(path).resolve().relative_to(Path(work_root).resolve()).as_posix()
    if not relative.endswith(".json"):
        raise ValueError(f"Not a work JSON file: {path}")
    source_path = relative[:-5]
    validate_relative_path(source_path)
    return source_path
