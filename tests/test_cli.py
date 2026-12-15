import json
from pathlib import Path

from silver_palace_vi.cli import main
from silver_palace_vi.sync import sync_work


SOURCE_PATH = "decoded/synthetic/Localization/en/Synthetic.locres"


def write_source(source_root: Path, count: int = 1) -> None:
    document = {
        "schema_version": 1,
        "kind": "locres",
        "container": "synthetic.pak",
        "resource_path": "Synthetic/Localization/en/Synthetic.locres",
        "culture": "en",
        "entries": [
            {
                "namespace": "ui",
                "key": f"key_{index:03d}",
                "text": f"Synthetic message {index}",
            }
            for index in range(count)
        ],
    }
    path = source_root / f"{SOURCE_PATH}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")


def test_cli_commands_use_workspace_default_paths(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    write_source(Path("source"))

    assert main(["sync"]) == 0
    assert json.loads(capsys.readouterr().out)["added"] == 1
    assert (Path("work/text") / f"{SOURCE_PATH}.json").is_file()

    assert main(["pending"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["en"] == "Synthetic message 0"

    assert main(["validate"]) == 0
    assert json.loads(capsys.readouterr().out)["issue_count"] == 0

    assert main(["progress"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["total"] == 1
    assert summary["output"] == "PROGRESS.md"
    assert Path("PROGRESS.md").read_text(encoding="utf-8").startswith(
        "# Tiến trình dịch Silver Palace\n"
    )


def test_validate_cli_returns_one_and_limits_output_to_100_issues(tmp_path, capsys):
    source_root = tmp_path / "source"
    work_root = tmp_path / "work"
    write_source(source_root, count=101)
    sync_work(source_root, work_root)
    path = work_root / f"{SOURCE_PATH}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["entries"] = []
    path.write_text(json.dumps(data), encoding="utf-8")

    result = main([
        "validate",
        "--source-root", str(source_root),
        "--work-root", str(work_root),
    ])

    assert result == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["issue_count"] == 101
    assert len(payload["issues"]) == 100
    assert payload["truncated"] is True


def test_cli_returns_two_for_malformed_user_input(tmp_path, capsys):
    result = main([
        "pending",
        "--source-root", str(tmp_path / "source"),
        "--work-root", str(tmp_path / "work"),
        "--limit", "-1",
    ])

    assert result == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "limit must be zero or greater" in captured.err


def test_cli_returns_two_for_output_permission_failure(tmp_path, capsys):
    output = tmp_path / "PROGRESS.md"
    output.mkdir()

    result = main([
        "progress",
        "--work-root", str(tmp_path / "work"),
        "--output", str(output),
    ])

    assert result == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error: ")
    assert "PROGRESS.md" in captured.err
