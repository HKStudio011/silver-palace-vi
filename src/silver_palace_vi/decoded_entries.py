from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path

from .models import SourceEntry
from .storage import validate_relative_path

_DOCUMENT_FIELDS = {
    "schema_version",
    "kind",
    "container",
    "resource_path",
    "culture",
    "entries",
}
_ENTRY_FIELDS = {"namespace", "key", "text"}


def _json_pointer_token(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")


def _read_decoded(path: Path, source_path: str) -> list[SourceEntry]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or set(data) != _DOCUMENT_FIELDS:
        raise ValueError(f"Invalid decoded file schema: {path}")
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValueError(f"Invalid decoded schema version: {path}")
    if data.get("kind") != "locres":
        raise ValueError(f"Unsupported decoded kind: {path}")
    if any(not isinstance(data.get(field), str) or not data[field]
           for field in ("container", "resource_path", "culture")):
        raise ValueError(f"Invalid decoded metadata: {path}")
    validate_relative_path(data["resource_path"])
    if not isinstance(data.get("entries"), list):
        raise ValueError(f"Invalid decoded entries: {path}")

    decoded: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for entry in data["entries"]:
        if not isinstance(entry, dict) or set(entry) != _ENTRY_FIELDS:
            raise ValueError(f"Invalid decoded entry schema: {path}")
        if any(not isinstance(entry[field], str) for field in _ENTRY_FIELDS):
            raise ValueError(f"Decoded entry fields must be strings: {path}")
        identity = (entry["namespace"], entry["key"])
        if identity in seen:
            raise ValueError(f"Duplicate namespace/key in decoded file: {path}")
        seen.add(identity)
        decoded.append((entry["namespace"], entry["key"], entry["text"]))

    result = []
    for namespace, key, text in sorted(decoded, key=lambda item: (item[0], item[1])):
        location = (
            f"/namespace/{_json_pointer_token(namespace)}"
            f"/key/{_json_pointer_token(key)}"
        )
        entry_id = hashlib.sha256(
            f"{source_path}\0{location}".encode("utf-8")
        ).hexdigest()
        content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        result.append(SourceEntry(entry_id, source_path, location, text, content_hash))
    return result


def iter_source_entries(source_root: Path) -> Iterator[SourceEntry]:
    source_root = Path(source_root)
    decoded_root = source_root / "decoded"
    if not decoded_root.is_dir():
        raise FileNotFoundError(f"Decoded directory does not exist: {decoded_root}")
    paths = sorted(
        (path for path in decoded_root.rglob("*.json") if path.is_file()),
        key=lambda path: path.relative_to(source_root).as_posix(),
    )
    for path in paths:
        relative = path.relative_to(source_root).as_posix()
        source_path = relative[:-5]
        validate_relative_path(source_path)
        yield from _read_decoded(path, source_path)
