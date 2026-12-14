from __future__ import annotations

import subprocess
from pathlib import Path


MAX_LOG_CHARS = 65_536


class AdapterError(RuntimeError):
    pass


def resolve_adapter(adapter_exe: Path) -> Path:
    try:
        adapter = Path(adapter_exe).expanduser().resolve(strict=True)
    except (FileNotFoundError, OSError) as error:
        raise FileNotFoundError(f"Adapter not found: {adapter_exe}") from error
    if not adapter.is_file():
        raise FileNotFoundError(f"Adapter is not a file: {adapter_exe}")
    return adapter


def _text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value


def _write_logs(output_root: Path, stdout: str | bytes | None, stderr: str | bytes | None) -> None:
    (output_root / "adapter.stdout.log").write_text(
        _text(stdout)[:MAX_LOG_CHARS], encoding="utf-8"
    )
    (output_root / "adapter.stderr.log").write_text(
        _text(stderr)[:MAX_LOG_CHARS], encoding="utf-8"
    )


def invoke_inventory(
    adapter_exe: Path,
    game_root: Path,
    report_path: Path,
    run_directory: Path,
    timeout: float = 60,
) -> None:
    adapter = resolve_adapter(adapter_exe)
    run_directory.mkdir(parents=True, exist_ok=True)
    command = [
        str(adapter),
        "inventory",
        "--game-root",
        str(game_root),
        "--output",
        str(report_path),
    ]
    output_root = run_directory.parent
    try:
        completed = subprocess.run(
            command,
            cwd=run_directory,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        _write_logs(output_root, error.output, error.stderr)
        raise AdapterError(f"Adapter timed out after {timeout:g} seconds") from None
    except OSError as error:
        _write_logs(output_root, "", str(error))
        raise AdapterError(f"Adapter could not be started: {error}") from None

    _write_logs(output_root, completed.stdout, completed.stderr)
    if completed.returncode != 0:
        raise AdapterError(f"Adapter exit {completed.returncode}")
