from __future__ import annotations

import json
from itertools import groupby
from pathlib import Path

from .decoded_entries import iter_source_entries
from .models import SourceEntry, SyncReport
from .storage import atomic_write
from .work_files import read_work, source_path_for_work, work_path


def _write_work(path: Path, source_path: str, entries: list[dict]) -> bool:
    data = {"schema_version": 1, "source_path": source_path, "entries": entries}
    payload = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if path.exists() and path.read_bytes() == payload:
        return False
    atomic_write(path, payload)
    return True


def _merge_entries(
    current: list[SourceEntry], existing: list[dict], report: SyncReport
) -> list[dict]:
    existing_by_id: dict[str, dict] = {}
    for entry in existing:
        entry_id = entry.get("id")
        if not isinstance(entry_id, str) or entry_id in existing_by_id:
            raise ValueError("Work entries must have unique string IDs")
        existing_by_id[entry_id] = entry

    merged: list[dict] = []
    seen: set[str] = set()
    for source in current:
        seen.add(source.entry_id)
        old = existing_by_id.get(source.entry_id)
        if old is None:
            merged.append({
                "id": source.entry_id,
                "location": source.location,
                "source_hash": source.content_hash,
                "vi": "",
                "status": "untranslated",
                "notes": "",
            })
            report.added += 1
            continue

        status = old["status"]
        vietnamese = old["vi"]
        if status == "orphaned":
            status = "outdated" if vietnamese else "untranslated"
            if status == "outdated":
                report.outdated += 1
            else:
                report.unchanged += 1
        elif old["source_hash"] != source.content_hash:
            if status != "untranslated" or vietnamese:
                status = "outdated"
                report.outdated += 1
            else:
                report.unchanged += 1
        else:
            report.unchanged += 1

        merged.append({
            "id": source.entry_id,
            "location": source.location,
            "source_hash": source.content_hash,
            "vi": vietnamese,
            "status": status,
            "notes": old["notes"],
        })

    orphaned = []
    for entry_id, old in existing_by_id.items():
        if entry_id in seen:
            continue
        orphaned.append({
            "id": entry_id,
            "location": old["location"],
            "source_hash": old["source_hash"],
            "vi": old["vi"],
            "status": "orphaned",
            "notes": old["notes"],
        })
        report.orphaned += 1
    merged.extend(sorted(orphaned, key=lambda entry: entry["id"]))
    return merged


def sync_work(source_root: Path, work_root: Path) -> SyncReport:
    source_root = Path(source_root)
    work_root = Path(work_root)
    source_entries = list(iter_source_entries(source_root))
    work_root.mkdir(parents=True, exist_ok=True)
    report = SyncReport()
    processed: set[Path] = set()

    for source_path, group in groupby(
        source_entries, key=lambda entry: entry.source_path
    ):
        current = list(group)
        path = work_path(work_root, source_path)
        processed.add(path)
        existing = read_work(path, source_path)["entries"] if path.exists() else []
        merged = _merge_entries(current, existing, report)
        if _write_work(path, source_path, merged):
            report.files_written += 1

    for path in sorted(item for item in work_root.glob("**/*.json") if item.is_file()):
        resolved = path.resolve()
        if resolved in processed:
            continue
        source_path = source_path_for_work(resolved, work_root)
        existing = read_work(resolved, source_path)["entries"]
        merged = _merge_entries([], existing, report)
        if _write_work(resolved, source_path, merged):
            report.files_written += 1

    return report
