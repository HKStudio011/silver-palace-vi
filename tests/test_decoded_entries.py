import json
from pathlib import Path

from silver_palace_vi.decoded_entries import iter_source_entries


SOURCE_RELATIVE_PATH = Path(
    "decoded/pak0/SilverPalace/Content/Localization/Game/en/Game.locres.json"
)
SOURCE_PATH = SOURCE_RELATIVE_PATH.as_posix()[:-5]


def decoded_document(entries: list[dict]) -> dict:
    return {
        "schema_version": 1,
        "kind": "locres",
        "container": "pakchunk0-Project-WindowsClient.pak",
        "resource_path": "SilverPalace/Content/Localization/Game/en/Game.locres",
        "culture": "en",
        "entries": entries,
    }


def write_decoded(source_root: Path, entries: list[dict]) -> None:
    path = source_root / SOURCE_RELATIVE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(decoded_document(entries), ensure_ascii=False), encoding="utf-8"
    )


def test_iter_source_entries_uses_stable_source_identity_and_text_hash(tmp_path):
    write_decoded(
        tmp_path / "source",
        [{"namespace": "ui", "key": "start", "text": "Start {0}"}],
    )

    entries = list(iter_source_entries(tmp_path / "source"))

    assert len(entries) == 1
    entry = entries[0]
    assert entry.source_path == SOURCE_PATH
    assert entry.location == "/namespace/ui/key/start"
    assert entry.entry_id == (
        "4c743f345b056cecb2a322b78dae2e5a35df59f241261c3a5f4204935d39b0f0"
    )
    assert entry.content_hash == (
        "7c4ae15cae01013a92180bb4bcc02835390650815a9eb0880daa0b8b4f841692"
    )
    assert entry.text == "Start {0}"


def test_iter_source_entries_sorts_and_json_pointer_escapes_locations(tmp_path):
    write_decoded(
        tmp_path / "source",
        [
            {"namespace": "z", "key": "a", "text": "Last"},
            {"namespace": "a/b", "key": "x~y", "text": "First"},
        ],
    )

    entries = list(iter_source_entries(tmp_path / "source"))

    assert [entry.text for entry in entries] == ["First", "Last"]
    assert [entry.location for entry in entries] == [
        "/namespace/a~1b/key/x~0y",
        "/namespace/z/key/a",
    ]
