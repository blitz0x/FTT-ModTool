# 0.9.6-preview.9 — development source verification

- `gameplay-regressions.log`: 89 passing tests in the final selected gameplay/quest/companion/merchant/voice/runtime-check/portable-export run, including six new preview tests.
- `additional-regressions.log`: 51 passing tests in seven additional modules (quest actions, actor triggers, voice eligibility, native gameplay calls, Gameplay Studio, export selection and object events). These are test executions, not a count of distinct suite-wide tests.
- `initial-gameplay-regressions.log`: 86/87 passed before updating a legacy assertion for alternate stage writers. The revised test requires no stage payment and retained guarded dialogue payment; it does not remove the alternate-writer check.
- `source-smoke.json` and log: source startup, synthetic plugin export, archive integrity and project round-trip passed. Not a frozen binary.
- All 440 source Python files parsed successfully. TestSuite.zip contains 377 test modules.
- `rc3-historical/` and `rc2-historical/` preserve previous development evidence; they are not current preview test results.

No NVForever installation, runtime certification, Windows/Linux native builds, or full-suite run was performed here. Unconditional reward warnings are structural and cannot prove arbitrary conditional code is safe. Shop stock does not automatically restock. Changes are export-time for exact generated completion patterns; custom scripts and saved project actions are untouched. Preview builds are for development, not release candidates.
