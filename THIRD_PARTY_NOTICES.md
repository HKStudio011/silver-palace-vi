# Third-Party Notices

## CUE4Parse

The read-only Unreal adapter references the CUE4Parse source submodule.

- Project: https://github.com/FabianFG/CUE4Parse
- Local path: `third_party/CUE4Parse/`
- Pinned commit: `6409f38e09e2a21aa839cd77b4515bca6c66f280`
- License: Apache License 2.0; the complete upstream license is retained at `third_party/CUE4Parse/LICENSE`.

The adapter and its command/report boundary are project code. The repository stages CUE4Parse from source rather than an unreviewed release binary and builds with `CUE4PARSE_SKIP_NATIVE=true`. Nested source submodules retain their own licenses.

## Trans Arkngiht

The local Trans Arkngiht project (`D:\Workspace\Trans Arkngiht`) supplied generic workflow conventions and code adapted for this workspace: the `source/` → `work/text/` model, stable identity/source hashes, translation status merging, orphaned-entry preservation, atomic JSON writes, glossary/progress conventions and review CLI patterns.

Only those generic translation-management concepts/code were reused. Arknights-specific Unity/IL2CPP extraction, story heuristics, runtime hooks and game data were not ported. Trans Arkngiht's own third-party notices remain in that project; its game-specific dependencies are not vendored here.
