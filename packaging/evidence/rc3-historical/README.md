# RC3 world reliability source evidence

- `world-regressions.log`: 15 explicitly selected modules, 113 tests passed (includes seven initial RC3 tests). A Tcl `after` callback warning appeared during the combined GUI run, without an assertion failure. It remains uninvestigated.
- `new-world-tests.log`: all nine final RC3 tests passed, including actual profile loading and inclusion-aware missing-draft warnings. This final run used the bundled TestSuite.zip. Two tests were added after the 113-test run; the numbers overlap and must not be added together.
- `source-smoke.json`: source application startup, save/load, synthetic native plugin export and portable archive checks passed. Not frozen.
- Source Python compilation and tag/version validation passed.
- `rc2-historical/`: RC2 and earlier evidence, not RC3 certification.

Original navigation remains read-only. Source-order coverage does not prove engine traversal, original CELL coverage under every possible override, or reciprocal NAVM links; no automatic welding of disconnected stairs or multilevel exterior generation is added. Neither native executable was built here. Full suite, large real-world profiles, performance and in-game tests remain pending.
