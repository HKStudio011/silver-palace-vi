from __future__ import annotations

from pathlib import Path

from .storage import atomic_write
from .work_files import read_work, source_path_for_work


STATUS_ORDER = ("untranslated", "draft", "reviewed", "approved", "outdated")


def _empty_statuses() -> dict[str, int]:
    return {status: 0 for status in STATUS_ORDER}


def build_progress(work_root: Path) -> dict:
    work_root = Path(work_root)
    total_statuses = _empty_statuses()
    files: list[dict] = []
    total_orphaned = 0

    for path in sorted(item for item in work_root.glob("**/*.json") if item.is_file()):
        source_path = source_path_for_work(path, work_root)
        data = read_work(path, source_path)
        statuses = _empty_statuses()
        orphaned = 0
        for entry in data["entries"]:
            status = entry["status"]
            if status == "orphaned":
                orphaned += 1
            elif status in statuses:
                statuses[status] += 1
            else:
                raise ValueError(f"Unknown status {status!r} in {path}")

        file_total = sum(statuses.values())
        for status in STATUS_ORDER:
            total_statuses[status] += statuses[status]
        total_orphaned += orphaned
        files.append({
            "source_path": source_path,
            "total": file_total,
            "statuses": statuses,
            "orphaned": orphaned,
        })

    total = sum(total_statuses.values())
    translated = sum(total_statuses[status] for status in ("draft", "reviewed", "approved"))
    return {
        "total": total,
        "translated": translated,
        "statuses": total_statuses,
        "orphaned": total_orphaned,
        "files": files,
    }


def _markdown(report: dict) -> str:
    percentage = (report["translated"] / report["total"] * 100) if report["total"] else 0.0
    lines = [
        "# Tiến trình dịch Silver Palace",
        "",
        "<!-- FILE TỰ SINH: chạy `uv run silver-palace-vi progress`, không sửa số liệu thủ công. -->",
        "",
        f"- Tổng mục hiện tại: **{report['total']}** (không tính orphaned)",
        f"- Đã dịch (`draft` + `reviewed` + `approved`): **{report['translated']}** ({percentage:.2f}%)",
        f"- Cần cập nhật (`outdated`): **{report['statuses']['outdated']}**",
        f"- Mất nguồn (`orphaned`): **{report['orphaned']}**",
        "",
        "## Tổng theo trạng thái",
        "",
        "| Trạng thái | Số mục |",
        "|---|---:|",
    ]
    lines.extend(f"| {status} | {report['statuses'][status]} |" for status in STATUS_ORDER)
    lines.extend([
        f"| orphaned | {report['orphaned']} |",
        "",
        "## Theo work file",
        "",
        "| Work file | Tổng | Chưa dịch | Nháp | Đã rà | Đã chốt | Cũ | Mất nguồn |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for file in report["files"]:
        statuses = file["statuses"]
        lines.append(
            f"| {file['source_path']} | {file['total']} | "
            f"{statuses['untranslated']} | {statuses['draft']} | "
            f"{statuses['reviewed']} | {statuses['approved']} | "
            f"{statuses['outdated']} | {file['orphaned']} |"
        )
    return "\n".join(lines) + "\n"


def write_progress(work_root: Path, output_path: Path) -> dict:
    report = build_progress(work_root)
    output_path = Path(output_path)
    payload = _markdown(report).encode("utf-8")
    if not output_path.exists() or output_path.read_bytes() != payload:
        atomic_write(output_path, payload)
    return report
