import json
from pathlib import Path

from silver_palace_vi.progress import write_progress


SOURCE_PATH = "decoded/synthetic/Localization/en/Synthetic.locres"


def make_work(work_root: Path) -> None:
    statuses = ["untranslated", "draft", "reviewed", "approved", "outdated", "orphaned"]
    entries = [
        {
            "id": f"id-{status}",
            "location": f"/namespace/ui/key/{status}",
            "source_hash": "0" * 64,
            "vi": "Bản dịch" if status != "untranslated" else "",
            "status": status,
            "notes": "",
        }
        for status in statuses
    ]
    data = {"schema_version": 1, "source_path": SOURCE_PATH, "entries": entries}
    path = work_root / f"{SOURCE_PATH}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_progress_counts_translations_and_excludes_orphans(tmp_path):
    work_root = tmp_path / "work"
    output = tmp_path / "PROGRESS.md"
    make_work(work_root)

    report = write_progress(work_root, output)

    assert report["total"] == 5
    assert report["translated"] == 3
    assert report["statuses"] == {
        "untranslated": 1,
        "draft": 1,
        "reviewed": 1,
        "approved": 1,
        "outdated": 1,
    }
    assert report["orphaned"] == 1
    assert report["files"][0]["total"] == 5
    markdown = output.read_text(encoding="utf-8")
    assert markdown.startswith("# Tiến trình dịch Silver Palace\n")
    assert "**3** (60.00%)" in markdown
    assert "không tính orphaned" in markdown


def test_progress_handles_zero_entries_and_is_byte_idempotent(tmp_path):
    work_root = tmp_path / "empty-work"
    output = tmp_path / "reports" / "PROGRESS.md"

    report = write_progress(work_root, output)
    first = output.read_bytes()
    write_progress(work_root, output)

    assert report == {
        "total": 0,
        "translated": 0,
        "statuses": {
            "untranslated": 0,
            "draft": 0,
            "reviewed": 0,
            "approved": 0,
            "outdated": 0,
        },
        "orphaned": 0,
        "files": [],
    }
    assert b"(0.00%)" in first
    assert output.read_bytes() == first
    assert not list(output.parent.glob("*.tmp"))
