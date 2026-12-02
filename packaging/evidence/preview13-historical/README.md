# 0.9.6-preview.13 — development verification

- `ui-targeted.log`: final 36/36 passing tests, including four new desktop regressions, mesh-gizmo, dark dialogs, design UI, window policy, viewport and retained interior floor coverage.
- `ui-broad-initial.log`: initial Openbox run 79/84 passed. The local Openbox config forces all windows maximized; five layout assertions failed. `ui-no-wm-initial.log`: 71/82 passed, with layout/focus failures in bare Xvfb. These initial runs precede the final font-row adjustment and are retained as evidence, not passing gates.
- `ui-layout-retest.log`: four of five failed Openbox assertions passed in a final isolated retest; the compact scene menu assertion still fails. `ui-baseline-layout.log`: the same four passed and the compact scene menu assertion failed in untouched preview.12. This does not certify all layouts. The full final broad batch was not rerun.
- `source-smoke.json`: source smoke passed (headless Linux, not a native package). 444 source Python files syntax checked. 381 test modules in TestSuite.zip.
- Small-screen overflow is simulated with a restricted monitor work area. Real Windows DPI, multiple monitors, native package builds and NVForever runtime are unverified. Main-window minimum size remains 1100x650. No new navigation algorithm changes.
