import json
import subprocess
from pathlib import Path

import pytest

from silver_palace_vi.inventory import run_inventory


@pytest.fixture(autouse=True)
def use_synthetic_workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def adapter_report(archives: list[dict] | None = None, status: str = "PASS") -> dict:
    return {
        "schema_version": 1,
        "status": status,
        "engine_profile": "GAME_SilverPalace",
        "packages": [],
        "archives": archives if archives is not None else [
            {"name": "sample.pak", "mounted": True, "encrypted": False}
        ],
        "resources": [],
        "errors": [],
        "coverage_limits": ["Synthetic coverage limit"],
        "game_tree_changes": [],
        "required_key_count": 0,
    }


def write_adapter_report(command: list[str], report: dict) -> None:
    output = Path(command[command.index("--output") + 1])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report), encoding="utf-8")


def test_adapter_uses_argument_array_artifact_cwd_and_utf8_logs(tmp_path, monkeypatch):
    game_root = tmp_path / "game"
    output_root = tmp_path / "artifacts"
    adapter = tmp_path / "adapter.exe"
    game_root.mkdir()
    (game_root / "sample.pak").write_bytes(b"synthetic pak")
    adapter.write_bytes(b"synthetic adapter")
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        write_adapter_report(command, adapter_report())
        return subprocess.CompletedProcess(command, 0, stdout="adapter out", stderr="adapter err")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_inventory(game_root, output_root, adapter)

    assert result.status == "PASS"
    command, kwargs = calls[0]
    assert isinstance(command, list)
    assert command[0] == str(adapter.resolve())
    assert command[1:3] == ["inventory", "--game-root"]
    assert command[4] == "--output"
    assert kwargs["shell"] is False
    assert kwargs["encoding"] == "utf-8"
    assert kwargs["timeout"] > 0
    assert Path(kwargs["cwd"]).is_relative_to(output_root)
    assert not Path(kwargs["cwd"]).is_relative_to(game_root)
    assert (output_root / "adapter.stdout.log").read_text(encoding="utf-8") == "adapter out"
    assert (output_root / "adapter.stderr.log").read_text(encoding="utf-8") == "adapter err"


def test_valid_partial_report_preserves_payload_after_exit_one(tmp_path, monkeypatch):
    game_root = tmp_path / "game"
    output_root = tmp_path / "artifacts"
    adapter = tmp_path / "adapter.exe"
    game_root.mkdir()
    (game_root / "sample.pak").write_bytes(b"synthetic pak")
    (game_root / "locked.utoc").write_bytes(b"synthetic utoc")
    adapter.write_bytes(b"synthetic adapter")
    report = adapter_report([
        {"name": "sample.pak", "mounted": True, "encrypted": False},
        {"name": "locked.utoc", "mounted": False, "encrypted": True},
    ], status="PARTIAL")
    report["resources"] = [{
        "path": "Game/Localization/en/Game.locres",
        "container": "sample.pak",
        "size": 42,
        "encrypted": False,
        "compression": "None",
    }]
    report["errors"] = ["Archive locked.utoc could not be mounted; no key was submitted."]
    report["required_key_count"] = 1

    def fake_run(command, **kwargs):
        write_adapter_report(command, report)
        return subprocess.CompletedProcess(command, 1, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_inventory(game_root, output_root, adapter)

    assert result.status == "PARTIAL"
    assert result.data["archives"] == report["archives"]
    assert result.data["resources"] == report["resources"]
    assert result.data["required_key_count"] == 1
    assert report["errors"][0] in result.data["errors"]
    assert "Adapter exit 1" not in result.data["errors"]


def test_valid_blocked_report_preserves_payload_after_exit_one(tmp_path, monkeypatch):
    game_root = tmp_path / "game"
    output_root = tmp_path / "artifacts"
    adapter = tmp_path / "adapter.exe"
    game_root.mkdir()
    (game_root / "sample.pak").write_bytes(b"synthetic pak")
    adapter.write_bytes(b"synthetic adapter")
    report = adapter_report(status="BLOCKED")
    report["errors"] = ["Synthetic inventory blocker"]

    def fake_run(command, **kwargs):
        write_adapter_report(command, report)
        return subprocess.CompletedProcess(command, 1, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_inventory(game_root, output_root, adapter)

    assert result.status == "BLOCKED"
    assert result.data["archives"] == report["archives"]
    assert result.data["errors"] == ["Synthetic inventory blocker"]


@pytest.mark.parametrize(
    ("status", "exit_code"), [("PASS", 1), ("PARTIAL", 0), ("BLOCKED", 0)]
)
def test_inventory_blocks_inconsistent_exit_and_report(
    tmp_path, monkeypatch, status, exit_code
):
    game_root = tmp_path / "game"
    output_root = tmp_path / "artifacts"
    adapter = tmp_path / "adapter.exe"
    game_root.mkdir()
    (game_root / "sample.pak").write_bytes(b"synthetic pak")
    adapter.write_bytes(b"synthetic adapter")
    report = adapter_report(status=status)

    def fake_run(command, **kwargs):
        write_adapter_report(command, report)
        return subprocess.CompletedProcess(command, exit_code, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_inventory(game_root, output_root, adapter)

    assert result.status == "BLOCKED"
    assert any("inconsistent" in error for error in result.data["errors"])


def test_fake_adapter_nonzero_exit_becomes_blocked_and_bounds_logs(tmp_path, monkeypatch):
    game_root = tmp_path / "game"
    output_root = tmp_path / "artifacts"
    adapter = tmp_path / "adapter.exe"
    game_root.mkdir()
    adapter.write_bytes(b"synthetic adapter")

    def fake_run(command, **kwargs):
        return subprocess.CompletedProcess(
            command, 9, stdout="x" * 100_000, stderr="synthetic failure"
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_inventory(game_root, output_root, adapter)

    assert result.status == "BLOCKED"
    assert any("exit 9" in error for error in result.data["errors"])
    assert len((output_root / "adapter.stdout.log").read_text(encoding="utf-8")) <= 65_536
    assert (output_root / "adapter.stderr.log").read_text(encoding="utf-8") == "synthetic failure"


def test_fake_adapter_timeout_becomes_blocked_without_traceback(tmp_path, monkeypatch):
    game_root = tmp_path / "game"
    output_root = tmp_path / "artifacts"
    adapter = tmp_path / "adapter.exe"
    game_root.mkdir()
    adapter.write_bytes(b"synthetic adapter")

    def fake_run(command, **kwargs):
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_inventory(game_root, output_root, adapter)

    assert result.status == "BLOCKED"
    assert any("timed out" in error for error in result.data["errors"])
    assert "traceback" not in json.dumps(result.data).lower()


def test_fake_adapter_missing_new_report_does_not_reuse_stale_pass(tmp_path, monkeypatch):
    game_root = tmp_path / "game"
    output_root = tmp_path / "artifacts"
    adapter = tmp_path / "adapter.exe"
    game_root.mkdir()
    output_root.mkdir()
    (game_root / "sample.pak").write_bytes(b"synthetic pak")
    adapter.write_bytes(b"synthetic adapter")
    (output_root / "report.json").write_text(json.dumps(adapter_report()), encoding="utf-8")

    def fake_run(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_inventory(game_root, output_root, adapter)

    assert result.status == "BLOCKED"
    assert any("malformed" in error.lower() for error in result.data["errors"])


def test_fake_adapter_malformed_json_becomes_blocked(tmp_path, monkeypatch):
    game_root = tmp_path / "game"
    output_root = tmp_path / "artifacts"
    adapter = tmp_path / "adapter.exe"
    game_root.mkdir()
    adapter.write_bytes(b"synthetic adapter")

    def fake_run(command, **kwargs):
        output = Path(command[command.index("--output") + 1])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("{not json", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_inventory(game_root, output_root, adapter)

    assert result.status == "BLOCKED"
    assert any("malformed" in error.lower() for error in result.data["errors"])
    assert json.loads((output_root / "report.json").read_text(encoding="utf-8"))["status"] == "BLOCKED"
