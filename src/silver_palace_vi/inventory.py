from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .storage import atomic_write
from .unreal_adapter import AdapterError, invoke_inventory, resolve_adapter


@dataclass(frozen=True)
class InventoryReport:
    data: dict[str, Any]
    report_path: Path

    @property
    def status(self) -> str:
        return self.data["status"]

    def to_dict(self) -> dict[str, Any]:
        return self.data


def _raise_walk_error(error: OSError) -> None:
    raise error


def _files(game_root: Path):
    for directory, names, files in os.walk(game_root, onerror=_raise_walk_error):
        names.sort()
        for name in sorted(files):
            yield Path(directory, name)


def _snapshot(game_root: Path) -> dict[str, dict[str, int]]:
    snapshot = {}
    for path in _files(game_root):
        stat = path.stat()
        snapshot[path.relative_to(game_root).as_posix()] = {
            "size": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
        }
    return snapshot


def _changes(
    before: dict[str, dict[str, int]], after: dict[str, dict[str, int]]
) -> list[dict[str, Any]]:
    changes = []
    for path in sorted(before.keys() | after.keys()):
        old = before.get(path)
        new = after.get(path)
        if old == new:
            continue
        change = "created" if old is None else "deleted" if new is None else "changed"
        changes.append({"path": path, "change": change, "before": old, "after": new})
    return changes


def _hash_packages(game_root: Path) -> list[dict[str, Any]]:
    packages = []
    for path in _files(game_root):
        if path.suffix.casefold() not in {".pak", ".utoc", ".ucas"}:
            continue
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        stat = path.stat()
        packages.append({
            "path": path.relative_to(game_root).as_posix(),
            "size": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
            "sha256": digest.hexdigest(),
            "archive": None,
        })
    return sorted(packages, key=lambda package: package["path"])


def _blocked_report(error: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": "BLOCKED",
        "engine_profile": "GAME_SilverPalace",
        "packages": [],
        "archives": [],
        "resources": [],
        "errors": [error],
        "coverage_limits": ["Inventory did not complete; coverage is unknown."],
        "game_tree_changes": [],
        "required_key_count": 0,
    }


def _load_report(report_path: Path) -> dict[str, Any]:
    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
        required_lists = (
            "packages", "archives", "resources", "errors", "coverage_limits", "game_tree_changes"
        )
        if (
            not isinstance(data, dict)
            or data.get("schema_version") != 1
            or data.get("status") not in {"PASS", "PARTIAL", "BLOCKED"}
            or data.get("engine_profile") != "GAME_SilverPalace"
            or any(not isinstance(data.get(field), list) for field in required_lists)
            or not isinstance(data.get("required_key_count"), int)
            or data["required_key_count"] < 0
        ):
            raise ValueError("invalid inventory schema")
        if data["status"] == "PASS" and (data["errors"] or data["required_key_count"]):
            raise ValueError("inconsistent PASS report with errors or required keys")
        return data
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        raise AdapterError(f"Adapter returned malformed report JSON: {error}") from None


def _compare_package_identities(
    packages: list[dict[str, Any]], archives: list[dict[str, Any]]
) -> list[str]:
    errors = []
    archives_by_name: dict[str, list[dict[str, Any]]] = {}
    for archive in archives:
        if not isinstance(archive, dict) or not isinstance(archive.get("name"), str):
            return ["Adapter returned an archive without a valid name."]
        archives_by_name.setdefault(archive["name"].casefold(), []).append(archive)
    packages_by_name: dict[str, list[dict[str, Any]]] = {}
    for package in packages:
        if package["path"].casefold().endswith(".ucas"):
            continue
        basename = Path(package["path"]).name.casefold()
        packages_by_name.setdefault(basename, []).append(package)

    for basename in sorted(packages_by_name.keys() | archives_by_name.keys()):
        package_group = packages_by_name.get(basename, [])
        archive_group = archives_by_name.get(basename, [])
        display_name = (
            archive_group[0]["name"] if archive_group else Path(package_group[0]["path"]).name
        )
        if len(package_group) != len(archive_group):
            errors.append(
                f"Package/archive name {display_name} has mismatched multiplicity: "
                f"{len(package_group)} packages, {len(archive_group)} archives."
            )
        elif len(package_group) > 1:
            errors.append(
                f"Package/archive name {display_name} is ambiguous without path identity."
            )
        else:
            package_group[0]["archive"] = archive_group[0]["name"]
    return errors


def run_inventory(game_root: Path, output_root: Path, adapter_exe: Path) -> InventoryReport:
    try:
        game_root = Path(game_root).expanduser().resolve(strict=True)
    except (FileNotFoundError, OSError) as error:
        raise FileNotFoundError(f"Game root not found: {game_root}") from error
    if not game_root.is_dir():
        raise FileNotFoundError(f"Game root is not a directory: {game_root}")

    output_root = Path(output_root).expanduser().resolve()
    if output_root.is_relative_to(game_root):
        raise ValueError("Inventory output must be outside the game root")
    workspace = Path.cwd().resolve()
    if not output_root.is_relative_to((workspace / "artifacts").resolve()):
        raise ValueError("Inventory output must be inside the workspace artifacts root")
    adapter_exe = resolve_adapter(Path(adapter_exe))
    output_root.mkdir(parents=True, exist_ok=True)
    report_path = output_root / "report.json"

    try:
        packages = _hash_packages(game_root)
        before = _snapshot(game_root)
    except OSError as error:
        data = _blocked_report(f"Game tree scan failed: {error}")
        atomic_write(
            report_path,
            (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        )
        return InventoryReport(data=data, report_path=report_path)

    report_path.unlink(missing_ok=True)
    adapter_succeeded = False
    exit_code = 0
    try:
        exit_code = invoke_inventory(adapter_exe, game_root, report_path, output_root / "run")
        data = _load_report(report_path)
        adapter_succeeded = True
        if exit_code not in {0, 1}:
            data["status"] = "BLOCKED"
            data["errors"].append(f"Adapter exit {exit_code}")
        elif (exit_code == 0) != (data["status"] == "PASS"):
            data["status"] = "BLOCKED"
            data["errors"].append(f"Adapter exit {exit_code} is inconsistent with its report")
    except AdapterError as error:
        data = _blocked_report(str(error))
        if exit_code != 0:
            data["errors"].append(f"Adapter exit {exit_code}")
    try:
        after = _snapshot(game_root)
    except OSError as error:
        after = None
        data["status"] = "BLOCKED"
        data["errors"].append(f"Game tree scan failed: {error}")
        data["coverage_limits"].append("Final game tree snapshot failed; changes are unknown.")

    data["packages"] = packages
    if adapter_succeeded:
        identity_errors = _compare_package_identities(packages, data["archives"])
        if identity_errors:
            data["errors"].extend(identity_errors)
            data["status"] = "BLOCKED"

    changes = _changes(before, after) if after is not None else []
    data["game_tree_changes"] = changes
    if changes:
        data["status"] = "BLOCKED"
        data["errors"].append("Game tree changed during inventory; no rollback was attempted.")

    atomic_write(
        report_path,
        (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )
    return InventoryReport(data=data, report_path=report_path)
