from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class SourceEntry:
    entry_id: str
    source_path: str
    location: str
    text: str
    content_hash: str


@dataclass
class SyncReport:
    added: int = 0
    unchanged: int = 0
    outdated: int = 0
    orphaned: int = 0
    files_written: int = 0

    def summary(self) -> dict:
        return asdict(self)
