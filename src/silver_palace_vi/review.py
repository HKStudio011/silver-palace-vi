from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from .decoded_entries import iter_source_entries
from .work_files import read_work, work_path


def pending_entries(
    source_root: Path,
    work_root: Path,
    statuses: set[str],
    limit: int | None,
    source_contains: str | None = None,
    location_prefix: str | None = None,
) -> Iterator[dict]:
    if limit is not None and limit < 0:
        raise ValueError("Pending limit must be zero or greater")
    if limit == 0:
        return

    emitted = 0
    current_source: str | None = None
    current_work: dict[str, dict] = {}
    current_work_path: Path | None = None

    for source in iter_source_entries(Path(source_root)):
        if source_contains and source_contains.casefold() not in source.source_path.casefold():
            continue
        if location_prefix and not source.location.startswith(location_prefix):
            continue
        if source.source_path != current_source:
            current_source = source.source_path
            current_work_path = work_path(Path(work_root), current_source)
            if current_work_path.exists():
                data = read_work(current_work_path, current_source)
                current_work = {entry["id"]: entry for entry in data["entries"]}
            else:
                current_work = {}

        existing = current_work.get(source.entry_id, {})
        status = existing.get("status", "untranslated")
        if status not in statuses:
            continue
        yield {
            "id": source.entry_id,
            "source_path": source.source_path,
            "work_path": current_work_path.relative_to(Path(work_root).resolve()).as_posix(),
            "location": source.location,
            "status": status,
            "en": source.text,
            "vi": existing.get("vi", ""),
            "notes": existing.get("notes", ""),
        }
        emitted += 1
        if limit is not None and emitted >= limit:
            return
