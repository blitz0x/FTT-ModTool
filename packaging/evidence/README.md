# 0.9.6-preview.14 — development verification

- `initial-regression`: 21 modules, 146 reported tests, two failing onboarding fixtures. The project-start fixture put its project saves inside synthetic game Data, which the new protection correctly rejects. The startup-onboarding fixture still expected the old Recent Projects menu.
- `reference-workflows`: 12 modules, 79/79 tests, no skips or callback warnings. Includes the integrated two-world save/ZIP publication test and the new recovery and setup tests.
- `onboarding-retest-initial`: project-start, game setup, developer diagnostics, autosave and session tests passed; startup-onboarding still expected the old three-tab Home layout. It was updated to include the Records tab while retaining the actual open/cancel/missing-file/recovery assertions.
- `onboarding-final`: 5/5 tests passed with the revised Project Library and four-tab Home fixture. All 24 distinct modules in the combined latest results passed (162 reported tests, no skips or callback warnings). This is a targeted regression batch, not the complete suite.
- `source-smoke.json`: passed on Linux, source execution (not a frozen native binary). 444 Python source files syntax validated; 382 test modules syntax validated and archive integrity verified.
- Test environment: Linux, Python 3.13, software rendering, Xvfb/Openbox. No native Windows/Linux package builds, real game data, runtime observations, user testing or full-suite result. Existing compact scene-menu layout issue from preview.13 remains open. Reference suite synthetic assets are not real game-ready mods.
