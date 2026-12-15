from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from .decoded_entries import iter_source_entries
from .work_files import read_work, source_path_for_work, work_path


VALID_STATUSES = {
    "untranslated",
    "draft",
    "reviewed",
    "approved",
    "outdated",
    "orphaned",
}
_TOKEN_RE = re.compile(
    r"<[^>\r\n]+>|\[[^\[\]\r\n]+\]|"
    r"\{(?:\d+|[A-Za-z_][A-Za-z0-9_]*)\}|%(?:\d+\$)?[sdif%]"
)


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    work_path: str
    entry_id: str | None = None


def _tokens(text: str) -> Counter[str]:
    return Counter(_TOKEN_RE.findall(text))


def _validate_entries(
    data: dict,
    source_entries: dict,
    display_path: str,
) -> list[Issue]:
    issues: list[Issue] = []
    seen: set[str] = set()
    for entry in data["entries"]:
        entry_id = entry["id"]
        seen.add(entry_id)
        status = entry["status"]
        vietnamese = entry["vi"]

        if status not in VALID_STATUSES:
            issues.append(Issue(
                "invalid-status", f"Unknown status: {status}", display_path, entry_id
            ))
        if status in {"draft", "reviewed", "approved"} and not vietnamese.strip():
            issues.append(Issue(
                "empty-translation",
                f"{status} entry has an empty translation",
                display_path,
                entry_id,
            ))
        if status == "untranslated" and vietnamese:
            issues.append(Issue(
                "unexpected-translation",
                "untranslated entry has a translation",
                display_path,
                entry_id,
            ))

        source = source_entries.get(entry_id)
        if source is None:
            if status != "orphaned":
                issues.append(Issue(
                    "missing-source",
                    "Entry should be orphaned because its source is absent",
                    display_path,
                    entry_id,
                ))
            continue
        if status == "orphaned":
            issues.append(Issue(
                "unexpected-orphan",
                "Entry is orphaned but its source exists",
                display_path,
                entry_id,
            ))
        if entry["location"] != source.location:
            issues.append(Issue(
                "location-mismatch",
                "Work location differs from source",
                display_path,
                entry_id,
            ))
        if entry["source_hash"] != source.content_hash and status != "outdated":
            issues.append(Issue(
                "hash-mismatch",
                "Source hash changed; entry must be outdated",
                display_path,
                entry_id,
            ))
        if vietnamese.strip() and status != "outdated":
            if _tokens(source.text) != _tokens(vietnamese):
                issues.append(Issue(
                    "token-mismatch",
                    "Formatting tokens differ from source",
                    display_path,
                    entry_id,
                ))
            if source.text.count("\n") != vietnamese.count("\n"):
                issues.append(Issue(
                    "newline-mismatch",
                    "Newline count differs from source",
                    display_path,
                    entry_id,
                ))

    for entry_id in sorted(source_entries.keys() - seen):
        issues.append(Issue(
            "missing-entry", "Source entry is missing from work", display_path, entry_id
        ))
    return issues


def _read_for_validation(
    path: Path, source_path: str, display_path: str, issues: list[Issue]
) -> dict | None:
    try:
        return read_work(path, source_path)
    except (OSError, UnicodeError, ValueError) as error:
        code = "duplicate-id" if "unique string IDs" in str(error) else "invalid-work"
        issues.append(Issue(code, str(error), display_path))
        return None


def validate_work(source_root: Path, work_root: Path) -> list[Issue]:
    source_root = Path(source_root)
    work_root = Path(work_root)
    issues: list[Issue] = []
    processed: set[Path] = set()

    for source_path, group in groupby(
        iter_source_entries(source_root), key=lambda entry: entry.source_path
    ):
        path = work_path(work_root, source_path)
        processed.add(path)
        display_path = path.relative_to(work_root.resolve()).as_posix()
        if not path.exists():
            issues.append(Issue(
                "missing-work-file", "Work file is missing; run sync", display_path
            ))
            continue
        source_entries = {entry.entry_id: entry for entry in group}
        data = _read_for_validation(path, source_path, display_path, issues)
        if data is not None:
            issues.extend(_validate_entries(data, source_entries, display_path))

    for path in sorted(item for item in work_root.glob("**/*.json") if item.is_file()):
        resolved = path.resolve()
        if resolved in processed:
            continue
        source_path = source_path_for_work(resolved, work_root)
        display_path = resolved.relative_to(work_root.resolve()).as_posix()
        data = _read_for_validation(resolved, source_path, display_path, issues)
        if data is not None:
            issues.extend(_validate_entries(data, {}, display_path))

    return issues
