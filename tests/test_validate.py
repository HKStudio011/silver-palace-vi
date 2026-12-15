import json
from pathlib import Path

import pytest

from silver_palace_vi.sync import sync_work
from silver_palace_vi.validate import validate_work


SOURCE_PATH = "decoded/synthetic/Localization/en/Synthetic.locres"
ORIGINAL = "[Menu] <color>{0}</color> {Player} %s [Hint] {0}\nNext\n"
PRESERVED = "[Menu] <color>{0}</color> {Player} %s [Hint] {0}\nTiếp\n"


def setup_work(tmp_path: Path, text: str = ORIGINAL) -> tuple[Path, Path]:
    source_root = tmp_path / "source"
    work_root = tmp_path / "work"
    document = {
        "schema_version": 1,
        "kind": "locres",
        "container": "synthetic.pak",
        "resource_path": "Synthetic/Localization/en/Synthetic.locres",
        "culture": "en",
        "entries": [{"namespace": "ui", "key": "message", "text": text}],
    }
    path = source_root / f"{SOURCE_PATH}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    sync_work(source_root, work_root)
    return source_root, work_root


def update_work(work_root: Path, **changes) -> None:
    path = work_root / f"{SOURCE_PATH}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["entries"][0].update(changes)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_valid_translation_preserves_tokens_and_newlines(tmp_path):
    source_root, work_root = setup_work(tmp_path)
    update_work(work_root, vi=PRESERVED, status="approved")

    assert validate_work(source_root, work_root) == []


def test_validate_reports_token_newline_and_status_issues(tmp_path):
    source_root, work_root = setup_work(tmp_path)
    update_work(
        work_root,
        vi="[Menu] <color>{0}</color> {Other} [Hint]\nTiếp",
        status="draft",
    )

    issues = validate_work(source_root, work_root)
    assert [issue.code for issue in issues] == ["token-mismatch", "newline-mismatch"]

    for status in ("draft", "reviewed", "approved"):
        update_work(work_root, vi="  ", status=status)
        issues = validate_work(source_root, work_root)
        assert [issue.code for issue in issues] == ["empty-translation"]

    update_work(work_root, vi=PRESERVED, status="untranslated")
    issues = validate_work(source_root, work_root)
    assert [issue.code for issue in issues] == ["unexpected-translation"]


def test_validate_rejects_orphaned_entry_whose_matching_source_exists(tmp_path):
    source_root, work_root = setup_work(tmp_path)
    update_work(work_root, status="orphaned")

    issues = validate_work(source_root, work_root)

    assert [issue.code for issue in issues] == ["unexpected-orphan"]


@pytest.mark.parametrize(
    "scenario, expected_code",
    [
        ("duplicate", "duplicate-id"),
        ("missing", "missing-entry"),
        ("hash", "hash-mismatch"),
        ("unknown_field", "invalid-work"),
        ("unknown_status", "invalid-status"),
        ("absent_source", "missing-source"),
    ],
)
def test_validate_returns_identity_and_schema_issues_without_rewriting(
    tmp_path, scenario, expected_code
):
    source_root, work_root = setup_work(tmp_path)
    path = work_root / f"{SOURCE_PATH}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if scenario == "duplicate":
        data["entries"].append(dict(data["entries"][0]))
    elif scenario == "missing":
        data["entries"] = []
    elif scenario == "hash":
        data["entries"][0].update(
            source_hash="0" * 64,
            vi=PRESERVED,
            status="reviewed",
        )
    elif scenario == "unknown_field":
        data["entries"][0]["en"] = "Synthetic source"
    elif scenario == "unknown_status":
        data["entries"][0]["status"] = "done"
    else:
        extra = dict(data["entries"][0])
        extra["id"] = "absent-source-id"
        data["entries"].append(extra)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    before = path.read_bytes()

    issues = validate_work(source_root, work_root)

    assert [issue.code for issue in issues] == [expected_code]
    assert path.read_bytes() == before
