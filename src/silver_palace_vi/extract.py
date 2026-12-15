from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .inventory import _changes, _hash_packages, _load_report, _snapshot
from .storage import atomic_write
from .unreal_adapter import AdapterError, invoke_extract_locres, resolve_adapter


@dataclass(frozen=True)
class ExtractionReport:
    data: dict[str, Any]
    report_path: Path

    @property
    def status(self) -> str:
        return self.data["status"]

    def to_dict(self) -> dict[str, Any]:
        return self.data


def _blocked_report(errors: list[str]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "status": "BLOCKED",
        "engine_profile": "GAME_SilverPalace",
        "resources": [],
        "parsed_resources": 0,
        "entry_count": 0,
        "errors": errors,
        "coverage_limits": [
            "Extraction did not complete; coverage is unknown.",
            "Only .locres resources are supported; StringTable/DataTable coverage is not included.",
        ],
        "game_tree_changes": [],
        "supported_kinds": ["locres"],
    }


def _write_report(path: Path, data: dict[str, Any]) -> None:
    atomic_write(
        path,
        (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )


def _package_identities(inventory: dict[str, Any]) -> dict[str, str]:
    packages = {}
    for package in inventory["packages"]:
        if (
            not isinstance(package, dict)
            or not isinstance(package.get("path"), str)
            or not isinstance(package.get("sha256"), str)
            or len(package["sha256"]) != 64
        ):
            raise ValueError("Inventory contains an invalid package identity")
        if package["path"] in packages:
            raise ValueError(f"Inventory contains duplicate package {package['path']}")
        packages[package["path"]] = package["sha256"]
    return packages


def _compare_packages(
    expected: dict[str, str], current: list[dict[str, Any]]
) -> list[str]:
    actual = {package["path"]: package["sha256"] for package in current}
    errors = []
    for path in sorted(expected.keys() | actual.keys()):
        if path not in actual:
            errors.append(f"Inventory package is missing: {path}")
        elif path not in expected:
            errors.append(f"Game package was not present in inventory: {path}")
        elif actual[path].casefold() != expected[path].casefold():
            errors.append(f"Package hash mismatch: {path}")
    return errors


def _load_extraction_report(report_path: Path) -> dict[str, Any]:
    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
        list_fields = ("resources", "errors", "coverage_limits", "game_tree_changes")
        if (
            not isinstance(data, dict)
            or data.get("schema_version") != 1
            or data.get("status") not in {"PASS", "PARTIAL", "BLOCKED"}
            or data.get("engine_profile") != "GAME_SilverPalace"
            or any(not isinstance(data.get(field), list) for field in list_fields)
            or type(data.get("parsed_resources")) is not int
            or type(data.get("entry_count")) is not int
            or data["parsed_resources"] < 0
            or data["entry_count"] < 0
            or data.get("supported_kinds") != ["locres"]
            or any(not isinstance(error, str) for error in data["errors"])
            or any(not isinstance(limit, str) for limit in data["coverage_limits"])
            or data["parsed_resources"] > len(data["resources"])
            or (data["parsed_resources"] == 0 and data["entry_count"] != 0)
        ):
            raise ValueError("invalid extraction schema")

        if data["parsed_resources"] == 0:
            expected_status = "BLOCKED"
        elif (
            not data["errors"]
            and data["parsed_resources"] == len(data["resources"])
            and data["entry_count"] > 0
        ):
            expected_status = "PASS"
        else:
            expected_status = "PARTIAL"
        if data["status"] != expected_status:
            raise ValueError(
                f"inconsistent extraction status {data['status']}; expected {expected_status}"
            )
        return data
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        raise AdapterError(f"Adapter returned malformed report JSON: {error}") from None


def run_extraction(
    game_root: Path,
    inventory_path: Path,
    source_root: Path,
    artifact_root: Path,
    adapter_exe: Path,
) -> ExtractionReport:
    try:
        game_root = Path(game_root).expanduser().resolve(strict=True)
    except (FileNotFoundError, OSError) as error:
        raise FileNotFoundError(f"Game root not found: {game_root}") from error
    if not game_root.is_dir():
        raise FileNotFoundError(f"Game root is not a directory: {game_root}")

    workspace = Path.cwd().resolve()
    source_root = Path(source_root).expanduser().resolve()
    artifact_root = Path(artifact_root).expanduser().resolve()
    if source_root.is_relative_to(game_root) or artifact_root.is_relative_to(game_root):
        raise ValueError("Extraction output must be outside the game root")
    if source_root != (workspace / "source").resolve():
        raise ValueError("Source output must be the workspace source root")
    if not artifact_root.is_relative_to((workspace / "artifacts").resolve()):
        raise ValueError("Extraction artifacts must be inside the workspace artifacts root")

    try:
        inventory_path = Path(inventory_path).expanduser().resolve(strict=True)
    except (FileNotFoundError, OSError) as error:
        raise FileNotFoundError(f"Inventory report not found: {inventory_path}") from error
    if not inventory_path.is_file():
        raise FileNotFoundError(f"Inventory report is not a file: {inventory_path}")
    if not inventory_path.is_relative_to(workspace):
        raise ValueError("Inventory report must be inside the workspace")
    try:
        inventory = _load_report(inventory_path)
    except AdapterError as error:
        raise ValueError(f"Invalid inventory report: {error}") from None
    expected_packages = _package_identities(inventory)
    adapter_exe = resolve_adapter(Path(adapter_exe))
    artifact_root.mkdir(parents=True, exist_ok=True)
    report_path = artifact_root / "report.json"
    decoded_root = (source_root / "decoded").resolve()
    if report_path == inventory_path:
        raise ValueError("Inventory and extraction report paths must differ")
    if any(
        decoded_root.is_relative_to(path) or path.is_relative_to(decoded_root)
        for path in (inventory_path, report_path)
    ):
        raise ValueError("Inventory and report paths must be outside the decoded output tree")

    if inventory["status"] == "BLOCKED":
        data = _blocked_report(["Inventory is BLOCKED; extraction was not started."])
        _write_report(report_path, data)
        return ExtractionReport(data=data, report_path=report_path)

    try:
        current_packages = _hash_packages(game_root)
        before = _snapshot(game_root)
    except OSError as error:
        data = _blocked_report([f"Game tree scan failed: {error}"])
        _write_report(report_path, data)
        return ExtractionReport(data=data, report_path=report_path)

    identity_errors = _compare_packages(expected_packages, current_packages)
    if identity_errors:
        data = _blocked_report(identity_errors)
        _write_report(report_path, data)
        return ExtractionReport(data=data, report_path=report_path)

    report_path.unlink(missing_ok=True)
    exit_code = 0
    try:
        exit_code = invoke_extract_locres(
            adapter_exe,
            game_root,
            inventory_path,
            source_root / "decoded",
            report_path,
            artifact_root / "run",
        )
        data = _load_extraction_report(report_path)
        if exit_code not in {0, 1}:
            data["status"] = "BLOCKED"
            data["errors"].append(f"Adapter exit {exit_code}")
        elif (exit_code == 0) != (data["status"] == "PASS"):
            data["status"] = "BLOCKED"
            data["errors"].append(f"Adapter exit {exit_code} is inconsistent with its report")
    except AdapterError as error:
        data = _blocked_report([str(error)])
        if exit_code != 0:
            data["errors"].append(f"Adapter exit {exit_code}")

    try:
        after = _snapshot(game_root)
    except OSError as error:
        after = None
        data["status"] = "BLOCKED"
        data["errors"].append(f"Game tree scan failed: {error}")
        data["coverage_limits"].append("Final game tree snapshot failed; changes are unknown.")

    changes = _changes(before, after) if after is not None else []
    data["game_tree_changes"] = changes
    if changes:
        data["status"] = "BLOCKED"
        data["errors"].append("Game tree changed during extraction; no rollback was attempted.")

    _write_report(report_path, data)
    return ExtractionReport(data=data, report_path=report_path)
