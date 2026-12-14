import json
from pathlib import Path

from silver_palace_vi.review import pending_entries
from silver_palace_vi.cli import main
from silver_palace_vi.sync import sync_work


SOURCE_PATH = "decoded/synthetic/Localization/en/Synthetic.locres"


def setup_work(tmp_path: Path, texts: list[str]) -> tuple[Path, Path]:
    source_root = tmp_path / "source"
    work_root = tmp_path / "work"
    document = {
        "schema_version": 1,
        "kind": "locres",
        "container": "synthetic.pak",
        "resource_path": "Synthetic/Localization/en/Synthetic.locres",
        "culture": "en",
        "entries": [
            {"namespace": "ui", "key": f"key_{index:03d}", "text": text}
            for index, text in enumerate(texts)
        ],
    }
    path = source_root / f"{SOURCE_PATH}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    sync_work(source_root, work_root)
    return source_root, work_root


def read_work_file(work_root: Path) -> tuple[Path, dict]:
    path = work_root / f"{SOURCE_PATH}.json"
    return path, json.loads(path.read_text(encoding="utf-8"))


def write_work_file(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_pending_cli_defaults_and_joins_source_only_in_stdout(tmp_path, capsys):
    source_root, work_root = setup_work(tmp_path, ["Alpha", "Beta", "Gamma"])
    path, data = read_work_file(work_root)
    data["entries"][0].update(status="outdated", vi="Bản cũ")
    data["entries"][1].update(status="draft", vi="Bản nháp")
    write_work_file(path, data)
    before = path.read_bytes()

    result = main([
        "pending",
        "--source-root", str(source_root),
        "--work-root", str(work_root),
    ])

    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert [(entry["en"], entry["status"]) for entry in payload] == [
        ("Alpha", "outdated"),
        ("Gamma", "untranslated"),
    ]
    assert path.read_bytes() == before
    assert all(text not in before.decode("utf-8") for text in ("Alpha", "Beta", "Gamma"))


def test_pending_applies_source_and_location_filters_before_limit(tmp_path):
    source_root, work_root = setup_work(tmp_path, ["Alpha", "Beta", "Gamma"])

    entries = list(pending_entries(
        source_root,
        work_root,
        {"untranslated", "outdated"},
        1,
        source_contains="SYNTHETIC/LOCALIZATION",
        location_prefix="/namespace/ui/key/key_001",
    ))

    assert len(entries) == 1
    assert entries[0]["en"] == "Beta"
    assert entries[0]["location"] == "/namespace/ui/key/key_001"


def test_pending_cli_streams_results_without_materializing(monkeypatch, capsys):
    class StreamingOnly:
        def __iter__(self):
            return iter([{"id": "one", "en": "First"}, {"id": "two", "en": "Second"}])

        def __len__(self):
            raise AssertionError("CLI materialized the pending iterable")

    monkeypatch.setattr(
        "silver_palace_vi.cli.pending_entries",
        lambda *args, **kwargs: StreamingOnly(),
    )

    assert main(["pending"]) == 0
    assert [entry["id"] for entry in json.loads(capsys.readouterr().out)] == [
        "one", "two",
    ]
