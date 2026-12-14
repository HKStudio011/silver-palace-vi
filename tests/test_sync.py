import json
from pathlib import Path

import pytest

from silver_palace_vi.sync import sync_work
from silver_palace_vi.work_files import read_work, work_path


SOURCE_RELATIVE_PATH = Path(
    "decoded/pak0/SilverPalace/Content/Localization/Game/en/Game.locres.json"
)
SOURCE_PATH = SOURCE_RELATIVE_PATH.as_posix()[:-5]
ENTRY_ID = "4c743f345b056cecb2a322b78dae2e5a35df59f241261c3a5f4204935d39b0f0"


def decoded_document(
    text: str = "Start {0}", resource_path: str | None = None
) -> dict:
    return {
        "schema_version": 1,
        "kind": "locres",
        "container": "pakchunk0-Project-WindowsClient.pak",
        "resource_path": resource_path
        or "SilverPalace/Content/Localization/Game/en/Game.locres",
        "culture": "en",
        "entries": [{"namespace": "ui", "key": "start", "text": text}],
    }


def write_decoded(source_root: Path, document: dict) -> Path:
    path = source_root / SOURCE_RELATIVE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return path


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_initial_sync_creates_untranslated_entry_without_source_text(tmp_path):
    source_root = tmp_path / "source"
    work_root = tmp_path / "work"
    write_decoded(source_root, decoded_document())

    report = sync_work(source_root, work_root)

    path = work_path(work_root, SOURCE_PATH)
    assert path == work_root / SOURCE_RELATIVE_PATH
    data = read_work(path, SOURCE_PATH)
    assert data == {
        "schema_version": 1,
        "source_path": SOURCE_PATH,
        "entries": [
            {
                "id": ENTRY_ID,
                "location": "/namespace/ui/key/start",
                "source_hash": (
                    "7c4ae15cae01013a92180bb4bcc02835390650815a9eb0880daa0b8b4f841692"
                ),
                "vi": "",
                "status": "untranslated",
                "notes": "",
            }
        ],
    }
    assert "Start {0}" not in path.read_text(encoding="utf-8")
    assert report.added == 1
    assert report.files_written == 1


def test_sync_preserves_translation_across_updates(tmp_path):
    source_root = tmp_path / "source"
    work_root = tmp_path / "work"
    source_file = write_decoded(source_root, decoded_document())
    sync_work(source_root, work_root)
    path = work_path(work_root, SOURCE_PATH)
    translated = read_json(path)
    translated["entries"][0]["vi"] = "Bắt đầu {0}"
    translated["entries"][0]["status"] = "approved"
    translated["entries"][0]["notes"] = "Giữ chú thích"
    write_json(path, translated)

    write_decoded(source_root, decoded_document("Begin {0}"))
    sync_work(source_root, work_root)
    entry = read_json(path)["entries"][0]
    assert entry["vi"] == "Bắt đầu {0}"
    assert entry["status"] == "outdated"
    assert entry["notes"] == "Giữ chú thích"

    source_file.unlink()
    sync_work(source_root, work_root)
    entry = read_json(path)["entries"][0]
    assert entry["vi"] == "Bắt đầu {0}"
    assert entry["status"] == "orphaned"

    write_decoded(source_root, decoded_document("Begin {0}"))
    sync_work(source_root, work_root)
    entry = read_json(path)["entries"][0]
    assert entry["vi"] == "Bắt đầu {0}"
    assert entry["status"] == "outdated"


@pytest.mark.parametrize("invalid_kind", ["duplicate", "unknown_field", "traversal"])
def test_sync_rejects_invalid_decoded_input_without_work_output(
    tmp_path, invalid_kind
):
    source_root = tmp_path / "source"
    work_root = tmp_path / "work"
    document = decoded_document()
    if invalid_kind == "duplicate":
        document["entries"].append(dict(document["entries"][0]))
    elif invalid_kind == "unknown_field":
        document["unexpected"] = "rejected"
    else:
        document["resource_path"] = "../Game.locres"
    write_decoded(source_root, document)

    with pytest.raises(ValueError):
        sync_work(source_root, work_root)

    assert not list(work_root.glob("**/*.json"))


def test_sync_rejects_duplicate_work_ids(tmp_path):
    source_root = tmp_path / "source"
    work_root = tmp_path / "work"
    write_decoded(source_root, decoded_document())
    sync_work(source_root, work_root)
    path = work_path(work_root, SOURCE_PATH)
    data = read_json(path)
    data["entries"].append(dict(data["entries"][0]))
    write_json(path, data)

    with pytest.raises(ValueError, match="unique"):
        sync_work(source_root, work_root)


@pytest.mark.parametrize("unsafe_path", ["../outside", "/absolute", "C:/outside"])
def test_work_path_rejects_unsafe_source_paths(tmp_path, unsafe_path):
    with pytest.raises(ValueError, match="Unsafe"):
        work_path(tmp_path / "work", unsafe_path)


def test_syncing_identical_input_twice_is_byte_idempotent(tmp_path):
    source_root = tmp_path / "source"
    work_root = tmp_path / "work"
    write_decoded(source_root, decoded_document("Xin chào {0}"))
    sync_work(source_root, work_root)
    path = work_path(work_root, SOURCE_PATH)
    first_bytes = path.read_bytes()

    report = sync_work(source_root, work_root)

    assert path.read_bytes() == first_bytes
    assert report.files_written == 0
    assert report.unchanged == 1
