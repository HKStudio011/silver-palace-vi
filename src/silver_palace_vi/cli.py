from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable, Sequence
from dataclasses import asdict
from pathlib import Path

from .extract import run_extraction
from .inventory import run_inventory
from .progress import write_progress
from .review import pending_entries
from .sync import sync_work
from .validate import VALID_STATUSES, validate_work


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        encoding = getattr(stream, "encoding", None)
        if encoding and encoding.lower().replace("_", "-") not in {"utf-8", "utf8"}:
            reconfigure = getattr(stream, "reconfigure", None)
            if reconfigure is not None:
                reconfigure(encoding="utf-8")


def _write_json_array(items: Iterable[dict]) -> None:
    sys.stdout.write("[\n")
    for index, item in enumerate(items):
        if index:
            sys.stdout.write(",\n")
        payload = json.dumps(item, ensure_ascii=False, indent=2)
        sys.stdout.write("  " + payload.replace("\n", "\n  "))
    sys.stdout.write("\n]\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="silver-palace-vi")
    subparsers = parser.add_subparsers(dest="command", required=True)

    sync_parser = subparsers.add_parser("sync", help="Synchronize source text into work files")
    sync_parser.add_argument("--source-root", type=Path, default=Path("source"))
    sync_parser.add_argument("--work-root", type=Path, default=Path("work/text"))

    pending_parser = subparsers.add_parser("pending", help="Show source text awaiting translation")
    pending_parser.add_argument("--source-root", type=Path, default=Path("source"))
    pending_parser.add_argument("--work-root", type=Path, default=Path("work/text"))
    pending_parser.add_argument("--status", action="append", choices=sorted(VALID_STATUSES))
    pending_parser.add_argument("--limit", type=int)
    pending_parser.add_argument("--source", help="Source path substring (case-insensitive)")
    pending_parser.add_argument("--location", help="Location prefix")

    validate_parser = subparsers.add_parser("validate", help="Validate work files and formatting")
    validate_parser.add_argument("--source-root", type=Path, default=Path("source"))
    validate_parser.add_argument("--work-root", type=Path, default=Path("work/text"))

    progress_parser = subparsers.add_parser("progress", help="Generate translation progress")
    progress_parser.add_argument("--work-root", type=Path, default=Path("work/text"))
    progress_parser.add_argument("--output", type=Path, default=Path("PROGRESS.md"))

    inventory_parser = subparsers.add_parser("inventory", help="Inventory Unreal archives read-only")
    inventory_parser.add_argument("--game-root", type=Path, required=True)
    inventory_parser.add_argument("--adapter", type=Path, required=True)
    inventory_parser.add_argument("--output", type=Path, default=Path("artifacts/inventory"))

    extract_parser = subparsers.add_parser("extract", help="Extract supported Unreal locres read-only")
    extract_parser.add_argument("--game-root", type=Path, required=True)
    extract_parser.add_argument("--inventory", type=Path, required=True)
    extract_parser.add_argument("--adapter", type=Path, required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    _configure_console()
    parser = build_parser()
    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "sync":
            report = sync_work(arguments.source_root, arguments.work_root)
            print(json.dumps(report.summary(), ensure_ascii=False))
            return 0
        if arguments.command == "pending":
            if arguments.limit is not None and arguments.limit < 0:
                raise ValueError("Pending limit must be zero or greater")
            statuses = set(arguments.status or ["untranslated", "outdated"])
            _write_json_array(pending_entries(
                arguments.source_root,
                arguments.work_root,
                statuses,
                arguments.limit,
                source_contains=arguments.source,
                location_prefix=arguments.location,
            ))
            return 0
        if arguments.command == "validate":
            issues = validate_work(arguments.source_root, arguments.work_root)
            payload = {
                "issue_count": len(issues),
                "issues": [asdict(issue) for issue in issues[:100]],
                "truncated": len(issues) > 100,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 1 if issues else 0
        if arguments.command == "progress":
            report = write_progress(arguments.work_root, arguments.output)
            summary = {key: value for key, value in report.items() if key != "files"}
            summary["output"] = str(arguments.output)
            print(json.dumps(summary, ensure_ascii=False))
            return 0
        if arguments.command == "inventory":
            report = run_inventory(arguments.game_root, arguments.output, arguments.adapter)
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
            return 0 if report.status == "PASS" else 1
        if arguments.command == "extract":
            report = run_extraction(
                arguments.game_root,
                arguments.inventory,
                Path("source"),
                Path("artifacts/extraction"),
                arguments.adapter,
            )
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
            return 0 if report.status == "PASS" else 1
    except (FileNotFoundError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    parser.error("Unknown command")
    return 2
