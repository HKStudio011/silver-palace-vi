# Initial Silver Palace Translation Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a tested translation workspace and a read-only Unreal adapter that inventories Silver Palace and extracts supported `.locres` resources without modifying or launching the game.

**Architecture:** Python owns decoded-source normalization, translation state, review and reports. A small .NET 10 executable uses CUE4Parse directly for read-only PAK/IoStore access; it has no AES submission, automatic download, repack, update or runtime-launch path. The first extractor supports only `.locres`, with explicit partial/blocked reports for everything else.

**Tech Stack:** Python >=3.11,<3.14; uv; pytest; .NET 10 (installed SDK 11.0.101); xUnit; CUE4Parse source at `6409f38e09e2a21aa839cd77b4515bca6c66f280` with `GAME_SilverPalace`.

**Spec:** `docs/superpowers/specs/2026-12-14-silver-palace-translation-design.md`

## Global Constraints

- Game root is `E:\Games\SilverPalaceLauncherGlobal\Silver Palace`; every access is read-only and no game/ACE process is launched.
- Outputs stay inside this workspace. `source/`, `artifacts/`, `.cache/`, `.venv/`, tool build output and all raw/decoded game text are Git-ignored.
- `work/` contains only ID, location, source hash, Vietnamese, status and notes; tests use project-authored synthetic data only.
- No `SubmitKey`, `aes.txt` discovery, AES extraction, `HttpClient`, Oodle/Zlib download, self-update, repack, DLL proxy, injection or online translation path.
- Use CUE4Parse `GAME_SilverPalace`; do not substitute another build's hashes, schema or keys.
- Unsupported, encrypted, malformed and partially read inputs produce visible `PARTIAL`/`BLOCKED` results; none becomes `PASS` silently.
- No network access in inventory/extract/sync/pending/validate/progress after dependencies have been staged.
- Keep CLI stdout/stderr UTF-8. Exit 0 for `PASS`, 1 for validation issues/`PARTIAL`/`BLOCKED`, 2 for usage, identity or input errors.
- Each task commits only its expected source/tests/docs; check `git status --short` before every commit.

## File Structure

- `pyproject.toml`, `uv.lock`, `.gitignore`, `AGENTS.md`: Python package and mandatory workspace boundaries.
- `src/silver_palace_vi/models.py`, `storage.py`, `work_files.py`: shared records, atomic writes and strict work schema.
- `src/silver_palace_vi/decoded_entries.py`: validated decoded `.locres` JSON → stable `SourceEntry` records.
- `src/silver_palace_vi/sync.py`, `review.py`, `validate.py`, `progress.py`, `cli.py`: translation workflow.
- `src/silver_palace_vi/unreal_adapter.py`, `inventory.py`: subprocess boundary, package hashes, input/output guards and reports.
- `third_party/CUE4Parse/`: source submodule pinned to the commit above; no release binary.
- `tools/unreal/SilverPalaceVi.Unreal/`: CUE4Parse-backed CLI and its narrow read-only session abstraction.
- `tools/unreal/SilverPalaceVi.Unreal.Tests/`: synthetic fake-session tests; no game files required.
- `tests/`: Python synthetic tests.
- `README.md`, `GLOSSARY.md`, `PROGRESS.md`, `THIRD_PARTY_NOTICES.md`, `docs/research/`: usage, translation state and evidence summaries.

## Review Focus

- Output aliases/paths inside the game root: reject before adapter start — Task 3 `test_inventory_rejects_output_inside_game`.
- Encrypted archive or missing codec/key: report `BLOCKED`/`PARTIAL`, never fetch or submit a key — Task 3 `Inventory_ReportsBlockedWithoutKeySubmission` and Task 4 `Extract_ReportsResourceError`.
- Same virtual `.locres` path in two containers: retain both identities and outputs — Task 4 `Extract_PreservesSamePathFromDifferentContainers`.
- Source edits/removals after translation: preserve Vietnamese and mark `outdated`/`orphaned` — Task 1 `test_sync_preserves_translation_across_updates`.
- Malformed markup, newline counts and translation status: report exact issues without rewriting the translator's file — Task 2 `test_validate_reports_token_newline_and_status_issues`.

---

### Task 1: Decoded Source and Translation Sync

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `AGENTS.md`
- Create: `src/silver_palace_vi/{__init__,models,storage,work_files,decoded_entries,sync}.py`
- Test: `tests/test_sync.py`, `tests/test_decoded_entries.py`

**Interfaces:**
- Produces: `SourceEntry(entry_id: str, source_path: str, location: str, text: str, content_hash: str)`.
- Produces: `iter_source_entries(source_root: Path) -> Iterator[SourceEntry]`.
- Produces: `sync_work(source_root: Path, work_root: Path) -> SyncReport`.
- Produces: `work_path(work_root: Path, source_path: str) -> Path`, `read_work(path: Path, source_path: str) -> dict`.

- [ ] **Step 1: Initialize the package and safety boundaries**

Run `git init`. Create a Hatchling package exposing `silver-palace-vi = "silver_palace_vi.cli:main"`, Python `>=3.11,<3.14`, pytest dev dependency and the same `src/` layout as Trans Arkngiht. Ignore all game-derived/tool-output directories. `AGENTS.md` copies the design's read-only, no-game-fixture and no-source-text-in-`work/` rules. Run `uv sync`.

- [ ] **Step 2: Write failing sync and identity tests**

Use a synthetic decoded file at `source/decoded/pak0/SilverPalace/Content/Localization/Game/en/Game.locres.json`:

```json
{
  "schema_version": 1,
  "kind": "locres",
  "container": "pakchunk0-Project-WindowsClient.pak",
  "resource_path": "SilverPalace/Content/Localization/Game/en/Game.locres",
  "culture": "en",
  "entries": [{"namespace": "ui", "key": "start", "text": "Start {0}"}]
}
```

Add tests proving:
- initial sync creates one `untranslated` entry and no `text`/English field in work JSON;
- ID is `sha256("decoded/pak0/SilverPalace/Content/Localization/Game/en/Game.locres\0/namespace/ui/key/start")` and content hash is SHA-256 of UTF-8 text;
- `test_sync_preserves_translation_across_updates`: edited source keeps `vi` but becomes `outdated`; removed source becomes `orphaned`; a returning orphan becomes `outdated` when Vietnamese exists;
- duplicate namespace/key, unknown top-level fields and parent traversal in `resource_path` raise `ValueError` without writing work output;
- syncing identical input twice is byte-idempotent.

- [ ] **Step 3: Verify the tests fail for the missing implementation**

Run: `uv run pytest tests/test_sync.py tests/test_decoded_entries.py -v`
Expected: collection/import failure because `silver_palace_vi` modules do not exist.

- [ ] **Step 4: Implement strict decoded input and sync**

`decoded_entries.py` accepts exactly the schema above, sorts entries by namespace/key and emits location `/namespace/<json-pointer-escaped-namespace>/key/<json-pointer-escaped-key>`. `source_path` is the source file path relative to `source/`, without its final `.json`; work files therefore mirror it with one `.json` suffix.

`work_files.py` uses exactly:

```json
{"schema_version":1,"source_path":"...","entries":[{"id":"...","location":"...","source_hash":"...","vi":"","status":"untranslated","notes":""}]}
```

Port only the generic merge/atomic-write behavior from Trans Arkngiht; do not port its Unity/story heuristics. Reject duplicate IDs and unsafe paths, and never delete orphaned translations.

- [ ] **Step 5: Verify sync behavior**

Run: `uv run pytest tests/test_sync.py tests/test_decoded_entries.py -v`
Expected: all tests PASS.

- [ ] **Step 6: Commit**

```powershell
git add pyproject.toml uv.lock .gitignore AGENTS.md src/silver_palace_vi tests/test_sync.py tests/test_decoded_entries.py
git commit -m "feat: add decoded translation sync workflow"
```

### Task 2: Pending, Validation, Progress and CLI

**Files:**
- Create: `src/silver_palace_vi/{review,validate,progress,cli}.py`
- Create: `GLOSSARY.md`, `PROGRESS.md`
- Test: `tests/{test_review,test_validate,test_progress,test_cli}.py`

**Interfaces:**
- Consumes: Task 1 `iter_source_entries`, `read_work`, `work_path`, `sync_work`.
- Produces: `pending_entries(source_root: Path, work_root: Path, statuses: set[str], limit: int | None, source_contains: str | None = None, location_prefix: str | None = None) -> Iterator[dict]`.
- Produces: `validate_work(source_root: Path, work_root: Path) -> list[Issue]`.
- Produces: `write_progress(work_root: Path, output_path: Path) -> dict`.
- Produces: CLI `sync`, `pending`, `validate`, `progress`; default paths `source/`, `work/text/`, `PROGRESS.md`.

- [ ] **Step 1: Write failing review and validation tests**

Cover:
- `pending` defaults to `untranslated` + `outdated`, joins source text only in stdout and applies source/location filters before limit;
- `test_validate_reports_token_newline_and_status_issues`: `{0}`, `{Player}`, `%s`, `<...>`, `[...]` multisets and newline count must match; nonempty `draft/reviewed/approved` require Vietnamese, `untranslated` must be empty;
- duplicate/missing IDs, changed hash without `outdated`, unknown fields/status and absent source without `orphaned` return issues rather than exceptions;
- progress counts translated as `draft + reviewed + approved`, excludes `orphaned` from total and handles zero entries;
- CLI returns 1 on validation issues and 2 on malformed user input.

- [ ] **Step 2: Verify the new tests fail**

Run: `uv run pytest tests/test_review.py tests/test_validate.py tests/test_progress.py tests/test_cli.py -v`
Expected: import failure for the four new modules.

- [ ] **Step 3: Implement the four workflow commands**

Use the strict work reader from Task 1. `pending` streams results and never writes source text to work. `validate` reports at most 100 issues in CLI output plus `truncated`, but computes the full count. `progress` atomically generates Vietnamese Markdown headed `# Tiến trình dịch Silver Palace`. Do not add machine translation, PO export or runtime pack generation.

- [ ] **Step 4: Run all Python tests**

Run: `uv run pytest -v`
Expected: all tests PASS, including Task 1 regression tests.

- [ ] **Step 5: Commit**

```powershell
git add src/silver_palace_vi GLOSSARY.md PROGRESS.md tests
git commit -m "feat: add translation review commands"
```

### Task 3: Offline Unreal Inventory

**Files:**
- Create: `.gitmodules`, `third_party/CUE4Parse` submodule at the pinned commit
- Create: `tools/unreal/SilverPalaceVi.Unreal/{SilverPalaceVi.Unreal.csproj,Program.cs,Contracts.cs,CommandHandlers.cs,CueArchiveSession.cs}`
- Create: `tools/unreal/SilverPalaceVi.Unreal.Tests/{SilverPalaceVi.Unreal.Tests.csproj,InventoryTests.cs,FakeArchiveSession.cs}`
- Create: `src/silver_palace_vi/{unreal_adapter,inventory}.py`
- Modify: `src/silver_palace_vi/cli.py`
- Test: `tests/test_inventory.py`, `tests/test_unreal_adapter.py`

**Interfaces:**
- Produces C#: `IArchiveSession.Archives`, `.Resources`, `.RequiredKeyCount`; records `ArchiveDescriptor`, `ResourceDescriptor`; no write/key/network method exists on this interface.
- Produces C# command: `SilverPalaceVi.Unreal inventory --game-root <path> --output <report.json>`.
- Produces Python: `run_inventory(game_root: Path, output_root: Path, adapter_exe: Path) -> InventoryReport`.
- Produces report fields: `schema_version`, `status`, `engine_profile`, `packages`, `archives`, `resources`, `errors`, `coverage_limits`, `game_tree_changes`.

- [ ] **Step 1: Pin CUE4Parse and write failing inventory tests**

Add the source submodule at `6409f38e09e2a21aa839cd77b4515bca6c66f280`; do not add UEExtractor. C# tests use a fake session and prove:
- `Inventory_ReportsBlockedWithoutKeySubmission`: encrypted/unloaded archive and zero mounted resources gives `BLOCKED`, required-key count and no fabricated resources;
- mixed mounted/unloaded archives gives `PARTIAL`; fully readable inventory gives `PASS`;
- duplicate resource paths retain container identity; per-resource metadata includes path, container, size, encryption and compression;
- `test_inventory_rejects_output_inside_game` and rejects a missing game root/adapter before subprocess launch;
- fake adapter nonzero exit, timeout and malformed JSON become `BLOCKED`, not Python tracebacks or `PASS`;
- before/after relative-path + size + `mtime_ns` snapshots report created/changed/deleted game files.

- [ ] **Step 2: Verify the tests fail**

Run: `dotnet test tools/unreal/SilverPalaceVi.Unreal.Tests --nologo` and `uv run pytest tests/test_inventory.py tests/test_unreal_adapter.py -v`.
Expected: C# project/types and Python inventory modules are missing.

- [ ] **Step 3: Implement the narrow C# inventory adapter**

Target `net10.0`, reference the pinned CUE4Parse project and set `CUE4PARSE_SKIP_NATIVE=true`. `CueArchiveSession` creates `DefaultFileProvider(gameRoot, AllDirectories, VersionContainer(GAME_SilverPalace))`, then only `Initialize`, `Mount`, `LoadVirtualPaths`; it exposes `MountedVfs`, `UnloadedVfs`, `RequiredKeys` and each archive's `.locres` files. Do not call compression download/initialize helpers, `SubmitKey`, `PostMount`, `ChangeCulture`, network/update APIs or any executable launcher.

`CommandHandlers` writes deterministic UTF-8 JSON. `Program` accepts only the documented inventory arguments, rejects unexpected arguments and returns 0/1/2 using the global rule.

- [ ] **Step 4: Implement the Python safety/report boundary**

`unreal_adapter.py` resolves the adapter, uses argument arrays (no shell), sets cwd to an artifact run directory and captures bounded stdout/stderr logs outside the game. `inventory.py` streams SHA-256 for local `.pak/.utoc/.ucas`, compares package identity with C# archive names, and snapshots the game tree metadata immediately before/after execution. A game-tree change makes the run `BLOCKED` and reports the changed paths without attempting rollback.

- [ ] **Step 5: Verify inventory and offline constraints**

Run the two test commands from Step 2; all must PASS. Search adapter source for `SubmitKey|HttpClient|DownloadOodle|DownloadDll|Process\.Start|aes\.txt`; expected: no matches. Build once with `dotnet build tools/unreal/SilverPalaceVi.Unreal -c Release --nologo`; expected: 0 errors.

- [ ] **Step 6: Commit**

```powershell
git add .gitmodules third_party/CUE4Parse tools/unreal src/silver_palace_vi tests/test_inventory.py tests/test_unreal_adapter.py
git commit -m "feat: add offline Unreal inventory adapter"
```

### Task 4: `.locres` Extraction into Decoded Sources

**Files:**
- Modify: `tools/unreal/SilverPalaceVi.Unreal/{Program.cs,Contracts.cs,CommandHandlers.cs,CueArchiveSession.cs}`
- Create: `tools/unreal/SilverPalaceVi.Unreal.Tests/ExtractionTests.cs`
- Create: `src/silver_palace_vi/extract.py`
- Modify: `src/silver_palace_vi/cli.py`
- Test: `tests/test_extract.py`

**Interfaces:**
- Consumes: Task 3 inventory manifest/package hashes and `IArchiveSession`.
- Produces C#: `IArchiveSession.ReadLocres(resource: ResourceDescriptor) -> IEnumerable<LocresEntry>` and command `extract-locres --game-root <path> --inventory <report.json> --output <source/decoded> --report <extraction-report.json>`.
- Produces Python: `run_extraction(game_root: Path, inventory_path: Path, source_root: Path, artifact_root: Path, adapter_exe: Path) -> ExtractionReport`.
- Produces: CLI `extract --game-root <path> --inventory <report.json> --adapter <exe>` with default `source/` and `artifacts/extraction/`; its report also includes `game_tree_changes`.

- [ ] **Step 1: Write failing extraction tests**

C# fake-session tests:
- `Extract_PreservesSamePathFromDifferentContainers`: two containers with the same resource path produce distinct decoded files and stable identities;
- namespace/key/text round-trip includes Vietnamese Unicode, quotes, CRLF and tokens without CSV conversion;
- `Extract_ReportsResourceError`: malformed resource/codec failure yields `PARTIAL` when another resource succeeds and `BLOCKED` when none succeeds; no empty success source is fabricated;
- absolute/`..` resource paths and duplicate output collisions are rejected;
- no `.locres`, all-empty resources or unsupported StringTable/DataTable-only input is reported with an explicit coverage limit, not full-text coverage.

Python tests prove package hash mismatch stops before adapter launch and that output outside the approved workspace/source roots is rejected.

- [ ] **Step 2: Verify extraction tests fail**

Run: `dotnet test tools/unreal/SilverPalaceVi.Unreal.Tests --nologo` and `uv run pytest tests/test_extract.py -v`.
Expected: missing `ReadLocres`, `extract-locres` and `extract.py` failures.

- [ ] **Step 3: Implement extraction without adding another format**

For each mounted archive, enumerate every `.locres` through that archive's own files. Parse with `FTextLocalizationResource` and write Task 1's exact decoded schema beneath `source/decoded/<safe-container>/<resource_path>.json`. Sort by container/path/namespace/key, reject collisions and catch errors per resource into the report. Keep `culture` from the resource path's culture segment; use `"unknown"` when absent rather than guessing.

Python verifies every inventory package hash immediately before launch, then invokes only `extract-locres`. It reuses Task 3's metadata snapshot immediately before/after execution and makes any game-tree change a `BLOCKED` result. `PASS` means every discovered `.locres` parsed and at least one text entry exists; `PARTIAL` means some parsed, none contained text, or errors exist; `BLOCKED` means no resource parsed. Add `supported_kinds:["locres"]` and a StringTable/DataTable coverage limitation.

- [ ] **Step 4: Verify extraction and the complete workflow**

Run C# tests and `uv run pytest -v`; all PASS. On synthetic decoded data, run `sync`, edit one work entry to a synthetic Vietnamese translation, then run `validate` and `progress`; expected: no issues and correct counts.

- [ ] **Step 5: Commit**

```powershell
git add tools/unreal src/silver_palace_vi tests/test_extract.py
git commit -m "feat: extract Unreal locres resources"
```

### Task 5: Read-Only Client Survey and Final Verification

**Files:**
- Create: `README.md`, `THIRD_PARTY_NOTICES.md`, `docs/research/2026-12-15-initial-inventory.md`
- Modify if extraction produced valid work: `GLOSSARY.md`, `PROGRESS.md`
- Local-only outputs: `source/`, `artifacts/`; never commit these.

**Interfaces:**
- Consumes: all previous commands and their reports.
- Produces: one evidence summary containing actual status/counts/blockers, not a compatibility or account-safety claim.

- [ ] **Step 1: Run preflight and stage dependencies**

Run `git status --short`, `git check-ignore -v source/probe.txt artifacts/probe.txt`, `git submodule update --init --recursive`, `uv sync` and the Release adapter build. Dependency fetch is allowed only in this staging step. Confirm the adapter source still has no forbidden calls from Task 3 Step 5.

- [ ] **Step 2: Run real inventory once**

```powershell
uv run silver-palace-vi inventory --game-root "E:\Games\SilverPalaceLauncherGlobal\Silver Palace" --adapter "tools\unreal\SilverPalaceVi.Unreal\bin\Release\net10.0\SilverPalaceVi.Unreal.exe" --output "artifacts\inventory"
```

Expected: report and logs outside the game, actual package/archive/resource counts and `game_tree_changes` empty. If status is `BLOCKED`, skip extraction and record the blocker; do not retry with AES, another profile or injection.

- [ ] **Step 3: Conditionally extract and synchronize**

Only when inventory found readable `.locres` and package identities still match:

```powershell
uv run silver-palace-vi extract --game-root "E:\Games\SilverPalaceLauncherGlobal\Silver Palace" --inventory "artifacts\inventory\report.json" --adapter "tools\unreal\SilverPalaceVi.Unreal\bin\Release\net10.0\SilverPalaceVi.Unreal.exe"
uv run silver-palace-vi sync
uv run silver-palace-vi validate
uv run silver-palace-vi progress
```

A `PARTIAL` result may be documented but not called full coverage. A `BLOCKED` result stops this sequence without bypasses or runtime experiments.

- [ ] **Step 4: Write the evidence summary and usage docs**

Record game/package identity, adapter commit, command status, archive/resource/entry counts, game-tree comparison and all coverage limits. Cite REA observations only as static evidence: launcher imports `ev_1cdf9f69e201a34f135b2d85dc3ec3128bbd7ea50739c883bb104d88c3b4dd73`, shipping EXE imports `ev_8c28891775d7f61d1415f083e2dd858fd2bafdb38cb40b9d0c85fa61682dc1d9`. Do not include extracted English, keys or assets. README documents the exact offline workflow and stopping rules; notices identify CUE4Parse and reused generic workflow concepts/code from Trans Arkngiht as applicable.

- [ ] **Step 5: Run fresh final verification**

Run `uv run pytest -v`, `dotnet test tools/unreal/SilverPalaceVi.Unreal.Tests -c Release --nologo`, `git diff --check` and `git status --short`. Confirm source/artifacts are ignored and the real game snapshot is unchanged. No claim of completion unless these commands and the actual report support it.

- [ ] **Step 6: Commit documentation**

```powershell
git add README.md THIRD_PARTY_NOTICES.md docs/research/2026-12-15-initial-inventory.md GLOSSARY.md PROGRESS.md
git commit -m "docs: record initial Silver Palace inventory"
```
