import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from silver_palace_vi.cli import main
from silver_palace_vi.extract import ExtractionReport, run_extraction
from silver_palace_vi.progress import write_progress
from silver_palace_vi.sync import sync_work
from silver_palace_vi.validate import validate_work


RESOURCE_PATH = "SilverPalace/Content/Localization/Game/en/Game.locres"


def inventory_document(game_root: Path) -> dict:
    package = game_root / "sample.pak"
    content = package.read_bytes()
    stat = package.stat()
    return {
        "schema_version": 1,
        "status": "PASS",
        "engine_profile": "GAME_SilverPalace",
        "packages": [{
            "path": package.relative_to(game_root).as_posix(),
            "size": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
            "sha256": hashlib.sha256(content).hexdigest(),
            "archive": "sample.pak",
        }],
        "archives": [{"name": "sample.pak", "mounted": True, "encrypted": False}],
        "resources": [{
            "path": RESOURCE_PATH,
            "container": "sample.pak",
            "size": 42,
            "encrypted": False,
            "compression": "None",
        }],
        "errors": [],
        "coverage_limits": ["Synthetic inventory limit"],
        "game_tree_changes": [],
        "required_key_count": 0,
    }


def extraction_document(status: str = "PASS", entries: int = 1) -> dict:
    return {
        "schema_version": 1,
        "status": status,
        "engine_profile": "GAME_SilverPalace",
        "resources": [{
            "path": RESOURCE_PATH,
            "container": "sample.pak",
            "size": 42,
            "encrypted": False,
            "compression": "None",
        }],
        "parsed_resources": 1,
        "entry_count": entries,
        "errors": ["Synthetic empty resource"] if status == "PARTIAL" else [],
        "coverage_limits": [
            "Only .locres resources are supported; StringTable/DataTable coverage is not included."
        ],
        "game_tree_changes": [],
        "supported_kinds": ["locres"],
    }


def make_workspace(tmp_path: Path, monkeypatch) -> tuple[Path, Path, Path, Path, Path]:
    monkeypatch.chdir(tmp_path)
    game_root = tmp_path / "game"
    source_root = tmp_path / "source"
    artifact_root = tmp_path / "artifacts" / "extraction"
    adapter = tmp_path / "adapter.exe"
    inventory_path = tmp_path / "artifacts" / "inventory" / "report.json"
    game_root.mkdir()
    (game_root / "sample.pak").write_bytes(b"synthetic package")
    adapter.write_bytes(b"synthetic adapter")
    inventory_path.parent.mkdir(parents=True)
    inventory_path.write_text(
        json.dumps(inventory_document(game_root)), encoding="utf-8"
    )
    return game_root, source_root, artifact_root, adapter, inventory_path


def fake_adapter(report: dict, on_run=None):
    def run(command, **kwargs):
        if on_run is not None:
            on_run()
        report_path = Path(command[command.index("--report") + 1])
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report), encoding="utf-8")
        return subprocess.CompletedProcess(
            command, 0 if report["status"] == "PASS" else 1, stdout="", stderr=""
        )

    return run


def test_extraction_package_hash_mismatch_stops_before_adapter_launch(tmp_path, monkeypatch):
    game_root, source_root, artifact_root, adapter, inventory_path = make_workspace(
        tmp_path, monkeypatch
    )
    (game_root / "sample.pak").write_bytes(b"changed synthetic package")

    def unexpected_launch(*args, **kwargs):
        raise AssertionError("adapter launched after package hash mismatch")

    monkeypatch.setattr(subprocess, "run", unexpected_launch)

    result = run_extraction(game_root, inventory_path, source_root, artifact_root, adapter)

    assert result.status == "BLOCKED"
    assert result.data["parsed_resources"] == 0
    assert any("hash" in error.lower() for error in result.data["errors"])
    assert result.data["game_tree_changes"] == []
    assert json.loads(result.report_path.read_text(encoding="utf-8"))["status"] == "BLOCKED"


@pytest.mark.parametrize("output_kind", ["source", "artifacts"])
def test_extraction_rejects_outputs_outside_approved_workspace_roots(
    tmp_path, monkeypatch, output_kind
):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    game_root, source_root, artifact_root, adapter, inventory_path = make_workspace(
        workspace, monkeypatch
    )
    outside = tmp_path / "outside"
    if output_kind == "source":
        source_root = outside
    else:
        artifact_root = outside

    def unexpected_launch(*args, **kwargs):
        raise AssertionError("adapter launched for an unapproved output root")

    monkeypatch.setattr(subprocess, "run", unexpected_launch)

    with pytest.raises(ValueError, match="workspace"):
        run_extraction(game_root, inventory_path, source_root, artifact_root, adapter)


def test_extraction_rejects_inventory_report_overlap_before_unlink_or_launch(
    tmp_path, monkeypatch
):
    game_root, source_root, artifact_root, adapter, inventory_path = make_workspace(
        tmp_path, monkeypatch
    )
    artifact_root = inventory_path.parent
    original = inventory_path.read_bytes()

    def unexpected_launch(*args, **kwargs):
        raise AssertionError("adapter launched with inventory/report overlap")

    monkeypatch.setattr(subprocess, "run", unexpected_launch)

    with pytest.raises(ValueError, match="must differ"):
        run_extraction(game_root, inventory_path, source_root, artifact_root, adapter)
    assert inventory_path.read_bytes() == original


def test_extraction_invokes_only_extract_locres_and_writes_report(tmp_path, monkeypatch):
    game_root, source_root, artifact_root, adapter, inventory_path = make_workspace(
        tmp_path, monkeypatch
    )
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return fake_adapter(extraction_document())(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)

    result = run_extraction(game_root, inventory_path, source_root, artifact_root, adapter)

    assert result.status == "PASS"
    assert result.data["supported_kinds"] == ["locres"]
    assert result.data["game_tree_changes"] == []
    command, kwargs = calls[0]
    assert command[1] == "extract-locres"
    assert command[command.index("--inventory") + 1] == str(inventory_path.resolve())
    assert Path(command[command.index("--output") + 1]) == source_root / "decoded"
    assert Path(command[command.index("--report") + 1]) == artifact_root / "report.json"
    assert kwargs["shell"] is False
    assert Path(kwargs["cwd"]).is_relative_to(artifact_root)


def test_extraction_preserves_valid_partial_report_after_exit_one(tmp_path, monkeypatch):
    game_root, source_root, artifact_root, adapter, inventory_path = make_workspace(
        tmp_path, monkeypatch
    )
    report = extraction_document(status="PARTIAL", entries=0)
    monkeypatch.setattr(subprocess, "run", fake_adapter(report))

    result = run_extraction(game_root, inventory_path, source_root, artifact_root, adapter)

    assert result.status == "PARTIAL"
    assert result.data["parsed_resources"] == 1
    assert result.data["entry_count"] == 0
    assert "Adapter exit 1" not in result.data["errors"]


def test_extraction_rejects_inconsistent_pass_and_game_tree_changes(tmp_path, monkeypatch):
    game_root, source_root, artifact_root, adapter, inventory_path = make_workspace(
        tmp_path, monkeypatch
    )
    report = extraction_document(status="PASS", entries=0)
    monkeypatch.setattr(subprocess, "run", fake_adapter(report))

    invalid = run_extraction(game_root, inventory_path, source_root, artifact_root, adapter)

    assert invalid.status == "BLOCKED"
    assert any("inconsistent" in error.lower() for error in invalid.data["errors"])

    def mutate_game_tree():
        (game_root / "created.txt").write_text("synthetic change", encoding="utf-8")

    monkeypatch.setattr(
        subprocess, "run", fake_adapter(extraction_document(), on_run=mutate_game_tree)
    )

    changed = run_extraction(game_root, inventory_path, source_root, artifact_root, adapter)

    assert changed.status == "BLOCKED"
    assert [change["path"] for change in changed.data["game_tree_changes"]] == ["created.txt"]


@pytest.mark.parametrize(
    ("status", "expected_exit"), [("PASS", 0), ("PARTIAL", 1), ("BLOCKED", 1)]
)
def test_extract_cli_uses_defaults_and_global_status_exits(
    tmp_path, monkeypatch, capsys, status, expected_exit
):
    monkeypatch.chdir(tmp_path)
    report = ExtractionReport(
        data={"status": status, "game_tree_changes": []},
        report_path=tmp_path / "artifacts" / "extraction" / "report.json",
    )
    calls = []

    def fake_run(*args):
        calls.append(args)
        return report

    monkeypatch.setattr("silver_palace_vi.cli.run_extraction", fake_run)

    result = main([
        "extract",
        "--game-root", str(tmp_path / "game"),
        "--inventory", str(tmp_path / "artifacts" / "inventory" / "report.json"),
        "--adapter", str(tmp_path / "adapter.exe"),
    ])

    assert result == expected_exit
    assert json.loads(capsys.readouterr().out)["status"] == status
    assert calls[0][2] == Path("source")
    assert calls[0][3] == Path("artifacts/extraction")


def test_synthetic_extraction_sync_validate_progress_workflow(tmp_path, monkeypatch):
    game_root, source_root, artifact_root, adapter, inventory_path = make_workspace(
        tmp_path, monkeypatch
    )
    source_text = "Start {0}\r\n<Button>"
    report = extraction_document()

    def run(command, **kwargs):
        output = Path(command[command.index("--output") + 1])
        decoded = output / "sample.pak" / f"{RESOURCE_PATH}.json"
        decoded.parent.mkdir(parents=True, exist_ok=True)
        decoded.write_text(json.dumps({
            "schema_version": 1,
            "kind": "locres",
            "container": "sample.pak",
            "resource_path": RESOURCE_PATH,
            "culture": "en",
            "entries": [{"namespace": "ui", "key": "start", "text": source_text}],
        }, ensure_ascii=False), encoding="utf-8")
        return fake_adapter(report)(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)

    extracted = run_extraction(game_root, inventory_path, source_root, artifact_root, adapter)
    work_root = tmp_path / "work" / "text"
    sync_work(source_root, work_root)
    work_path = next(work_root.rglob("*.json"))
    work = json.loads(work_path.read_text(encoding="utf-8"))
    work["entries"][0]["vi"] = "Bắt đầu {0}\r\n<Button>"
    work["entries"][0]["status"] = "draft"
    work_path.write_text(json.dumps(work, ensure_ascii=False), encoding="utf-8")

    assert extracted.status == "PASS"
    assert validate_work(source_root, work_root) == []
    progress = write_progress(work_root, tmp_path / "PROGRESS.md")
    assert progress["total"] == 1
    assert progress["translated"] == 1
