import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from silver_palace_vi.cli import main
from silver_palace_vi.inventory import InventoryReport, run_inventory


def adapter_report(archives: list[dict]) -> dict:
    return {
        "schema_version": 1,
        "status": "PASS",
        "engine_profile": "GAME_SilverPalace",
        "packages": [],
        "archives": archives,
        "resources": [],
        "errors": [],
        "coverage_limits": ["Synthetic coverage limit"],
        "game_tree_changes": [],
        "required_key_count": 0,
    }


def fake_success(report: dict, on_run=None):
    def run(command, **kwargs):
        if on_run is not None:
            on_run()
        output = Path(command[command.index("--output") + 1])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    return run


def test_inventory_rejects_output_inside_game(tmp_path, monkeypatch):
    game_root = tmp_path / "game"
    game_root.mkdir()
    adapter = tmp_path / "adapter.exe"
    adapter.write_bytes(b"synthetic adapter")

    def unexpected_launch(*args, **kwargs):
        raise AssertionError("adapter launched for an unsafe output path")

    monkeypatch.setattr(subprocess, "run", unexpected_launch)

    with pytest.raises(ValueError, match="outside the game root"):
        run_inventory(game_root, game_root / "artifacts", adapter)


def test_inventory_rejects_missing_game_root_and_adapter_before_launch(tmp_path, monkeypatch):
    adapter = tmp_path / "missing-adapter.exe"
    game_root = tmp_path / "game"
    game_root.mkdir()

    def unexpected_launch(*args, **kwargs):
        raise AssertionError("adapter launched for invalid input")

    monkeypatch.setattr(subprocess, "run", unexpected_launch)

    with pytest.raises(FileNotFoundError, match="Game root"):
        run_inventory(tmp_path / "missing-game", tmp_path / "out", adapter)
    with pytest.raises(FileNotFoundError, match="Adapter"):
        run_inventory(game_root, tmp_path / "out", adapter)


def test_inventory_streams_package_hashes_and_compares_archive_names(tmp_path, monkeypatch):
    game_root = tmp_path / "game"
    output_root = tmp_path / "artifacts"
    adapter = tmp_path / "adapter.exe"
    game_root.mkdir()
    (game_root / "nested").mkdir()
    packages = {
        "sample.pak": b"synthetic pak",
        "nested/sample.utoc": b"synthetic utoc",
        "nested/sample.ucas": b"synthetic ucas",
    }
    for relative, content in packages.items():
        (game_root / relative).write_bytes(content)
    adapter.write_bytes(b"synthetic adapter")
    monkeypatch.setattr(subprocess, "run", fake_success(adapter_report([
        {"name": "sample.pak", "mounted": True, "encrypted": False},
        {"name": "sample.utoc", "mounted": True, "encrypted": False},
    ])))

    result = run_inventory(game_root, output_root, adapter)

    assert result.status == "PASS"
    assert [package["path"] for package in result.data["packages"]] == [
        "nested/sample.ucas", "nested/sample.utoc", "sample.pak",
    ]
    for package in result.data["packages"]:
        content = packages[package["path"]]
        assert package["size"] == len(content)
        assert package["sha256"] == hashlib.sha256(content).hexdigest()
        assert isinstance(package["mtime_ns"], int)
    assert result.data["packages"][0]["archive"] is None
    assert result.data["packages"][1]["archive"] == "sample.utoc"
    assert result.data["packages"][2]["archive"] == "sample.pak"


def test_inventory_blocks_package_archive_identity_mismatch(tmp_path, monkeypatch):
    game_root = tmp_path / "game"
    output_root = tmp_path / "artifacts"
    adapter = tmp_path / "adapter.exe"
    game_root.mkdir()
    (game_root / "actual.pak").write_bytes(b"synthetic pak")
    adapter.write_bytes(b"synthetic adapter")
    monkeypatch.setattr(subprocess, "run", fake_success(adapter_report([
        {"name": "different.pak", "mounted": True, "encrypted": False},
    ])))

    result = run_inventory(game_root, output_root, adapter)

    assert result.status == "BLOCKED"
    assert any("actual.pak" in error for error in result.data["errors"])
    assert any("different.pak" in error for error in result.data["errors"])


def test_inventory_reports_created_changed_and_deleted_game_files(tmp_path, monkeypatch):
    game_root = tmp_path / "game"
    output_root = tmp_path / "artifacts"
    adapter = tmp_path / "adapter.exe"
    game_root.mkdir()
    (game_root / "sample.pak").write_bytes(b"synthetic pak")
    changed = game_root / "changed.txt"
    deleted = game_root / "deleted.txt"
    changed.write_bytes(b"A")
    deleted.write_bytes(b"delete me")
    os.utime(changed, ns=(1_000_000_000, 1_000_000_000))
    adapter.write_bytes(b"synthetic adapter")

    def mutate_game_tree():
        (game_root / "created.txt").write_bytes(b"new")
        changed.write_bytes(b"B")
        os.utime(changed, ns=(2_000_000_000, 2_000_000_000))
        deleted.unlink()

    monkeypatch.setattr(subprocess, "run", fake_success(
        adapter_report([{"name": "sample.pak", "mounted": True, "encrypted": False}]),
        on_run=mutate_game_tree,
    ))

    result = run_inventory(game_root, output_root, adapter)

    assert result.status == "BLOCKED"
    changes = {change["path"]: change for change in result.data["game_tree_changes"]}
    assert set(changes) == {"changed.txt", "created.txt", "deleted.txt"}
    assert changes["created.txt"]["change"] == "created"
    assert changes["created.txt"]["before"] is None
    assert changes["created.txt"]["after"]["size"] == 3
    assert changes["changed.txt"]["change"] == "changed"
    assert changes["changed.txt"]["before"]["mtime_ns"] == 1_000_000_000
    assert changes["changed.txt"]["after"]["mtime_ns"] == 2_000_000_000
    assert changes["deleted.txt"]["change"] == "deleted"
    assert changes["deleted.txt"]["before"]["size"] == 9
    assert changes["deleted.txt"]["after"] is None


@pytest.mark.parametrize(
    ("adapter_status", "expected_exit"),
    [("PASS", 0), ("PARTIAL", 1), ("BLOCKED", 1)],
)
def test_inventory_cli_uses_global_status_exit_codes(
    tmp_path, monkeypatch, capsys, adapter_status, expected_exit
):
    report = InventoryReport(
        data={"status": adapter_status, "errors": []},
        report_path=tmp_path / "report.json",
    )
    monkeypatch.setattr("silver_palace_vi.cli.run_inventory", lambda *args: report)

    result = main([
        "inventory",
        "--game-root", str(tmp_path / "game"),
        "--adapter", str(tmp_path / "adapter.exe"),
        "--output", str(tmp_path / "artifacts"),
    ])

    assert result == expected_exit
    assert json.loads(capsys.readouterr().out)["status"] == adapter_status
