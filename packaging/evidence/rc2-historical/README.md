# RC2 source preparation evidence

- `source-smoke.json`: final source smoke, Linux / Python 3.13, not frozen; passed.
- `initial-regressions/report.json`: 19 modules, 153 reported tests, one failure in legacy GUI fixture. All 18 other modules passed. The same canvas-event failure was reproduced against untouched RC1 (see `rc1-historical/gui-regression.log`).
- `final-targeted-tests.log`: 15 tests passed after fixing the GUI fixture to create a named project and visible exterior before testing canvas events; portable export and Mod Doctor regression checks included. This retains the original canvas dispatch assertion and strengthens export assertions. The initial 19-module set was not rerun in its entirety after these final targeted changes.
- `release-gate-test.log`: synthetic test of release tag and artifact validation, not proof of a real GitHub Actions run.
- `rc1-historical/`: earlier RC1 evidence retained separately, not evidence of RC2 native binaries.

No actual NVForever game assets, native Windows EXE, Linux AppImage, full 375-module regression suite, signing or real game runtime certification were available in this preparation environment. The tagged workflow must be run on GitHub, followed by clean-machine and in-game testing.
