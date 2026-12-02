# Preview.39 World Builder controls

Targeted modules, with one final result per module: 113 test cases across 23 modules, 111 passed, 1 skipped (optional native graphics), 1 failed. The failed compact interior layout assertion also fails in untouched preview.38 at the same 80-pixel viewport height under the Xvfb test desktop. The checkbox inventory assertion was updated for the new Free orbit control, without removing sizing assertions. Seven new regressions pass after correcting synthetic fixtures (actual terrain height, game rotation convention, visible list focus and mesh cache setup). All 452 Python source files compiled. Source startup, project persistence, synthetic native plugin export and portable archive verification passed.

Scope: source tests on Linux/Xvfb with software rendering. Windows WGL input forwarding, native overlay rendering and the exact reported real-project undo sequence remain unverified. See individual logs for historical attempts and final retests.
