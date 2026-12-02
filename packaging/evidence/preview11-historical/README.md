# 0.9.6-preview.11 — development verification

- `portability-regressions.log`: 157 passing tests across 26 selected modules, including nine new cases covering strict prefab remapping, actual model geometry/marker fallback, custom-record script package round-trip and graph layout, WAV/LIP preservation and stale-speaker warnings, missing assets, both sharing interfaces and undo.
- `initial-regressions.log`: initial 18 existing tests passed; overlaps final regression suite.
- `source-smoke.json`: source startup, project round-trip, synthetic plugin export and archive integrity passed (Linux headless GUI; not a packaged binary).
- 444 Python source files parsed; 379 test modules in TestSuite.zip. These are counts, not full-suite passing results.
- Historical evidence directories contain previous versions' results, not new verification. The outstanding preview.10 mesh gizmo test remains for UI audit.

No native Windows/Linux binary builds, real-game verification, full regression run or large-prefab performance benchmark. Reference-only prefab files do not embed project-owned assets; use Project Library for those. No file format changes. Selected content copies continue to have existing dependency-closure and asset rights limits; see REUSABLE_CONTENT.md.
