# FTT ModTool 0.9.6-preview.102 — Native build kit

Source baseline: 0.9.6-preview.102. Development preview numbering is retained. This is a development build **kit**, not a release candidate or compiled binary release. Build and test the new version on its native targets before sharing. The source smoke uses Linux/Python 3.13; packaging targets Python 3.12.

## Build both on GitHub (no Linux installation on your PC)

Extract this archive into your repository root, including the hidden `.github` folder. Commit and push the contents. Open Actions → FTT ModTool native binaries → Run workflow for a manual build. Both native jobs must pass their packaged smoke and regression checks. Download their artifacts from the workflow run.

Development previews cannot create tagged releases. Do not tag this build as an RC. Once a reviewed candidate has an actual `-rc.N` source version, the existing matching-tag workflow can verify both platform artifacts and create a draft prerelease for manual publication. A private repository remains private; the workflow does not change visibility. Existing release tags must not be moved or overwritten.

## Windows x64 local build

Install 64-bit Python 3.12 with Tcl/Tk and the Python launcher. Double-click `Build_Windows_RC.bat`. It creates a local build virtual environment and installs pinned build dependencies. The output should be `dist-rc/FTT_ModTool_0.9.6-preview.102_Windows_x64.exe`. This is a portable PyInstaller one-file executable, not an installer. It retains the diagnostic supervisor (a console window may be visible). End users do not need Python for the core editor. The EXE is unsigned; code signing and Windows SmartScreen reputation are separate release tasks.

## Linux x86-64 local build

Prefer Ubuntu 22.04 x86-64 as the build baseline. Install Python 3.12 with Tk and venv support, X11/OpenGL libraries, and xvfb/xauth for headless tests. Run `bash Build_Linux_RC.sh`. It builds the onedir editor then wraps it using appimagetool 1.9.1 and type2-runtime 20251108. Internet access is needed for build dependencies and the first download of those tools. You can provide reviewed local copies via `--appimagetool PATH --appimage-runtime PATH`. The expected output is `dist-rc/FTT_ModTool_0.9.6-preview.102_Linux_x86_64.AppImage`. The CI target is a compatibility baseline, not a certification of all distributions; host graphics drivers, display server and system libraries are still required.

To launch a completed AppImage: `chmod +x FTT_ModTool_0.9.6-preview.102_Linux_x86_64.AppImage`, then execute it. If FUSE is unavailable try `--appimage-extract-and-run`.

## Scope and release gates

- Python, Tk, Pillow, NumPy and SciPy are intended to be bundled. No game files, MO2, NVForever executable, optional AI weights or external FFmpeg are included. Users must supply their own Fallout: New Vegas/NVForever installations. Creative AI environment creation requires a separate Python 3.10–3.13 with venv support; configure `FTT_EXTERNAL_PYTHON` if needed. Upscaling remains optional.
- Preferences and project files retain the established paths and format; the smoke test uses isolated temporary settings and a synthetic game master. `--safe` uses the software renderer.
- The smoke test requires Tk startup, bundled resources, SciPy/NumPy/Pillow support, project round-trip and synthetic plugin export. The build runs `test_core` and `test_portable_release` both from source before freezing and from the native binary after freezing. The test ZIP is dynamically imported; `unittest.mock` is explicitly included in the frozen application. Failed gate logs are saved in `build-rc/gate-logs/` and uploaded separately by GitHub Actions on failure. The builder deletes a binary if the packaged smoke or core tests fail. It does not certify textured GPU rendering, installed game integration, live companion behavior, audio/AI dependencies, performance, or all 2,000+ regression tests.
- Before public distribution, review bundled third-party notices and licenses (collection is best effort, not a complete legal audit), sign the Windows executable if possible, run real Windows and Linux desktop checks, and verify the previously reported fullscreen issue. No game data is redistributed by this build kit. Release remains 0.9.6, not 1.0 certification.
- No build commands upload project files or game data; only your explicit GitHub commit uploads the source. Native build binaries are unsigned and require target-platform testing before sharing.

The build JSON captures the resolved package versions and CI commit, but is not a complete transitive dependency or tool hash lock. Windows signing and a legal review remain external tasks.

End users of the packaged EXE can install optional voice and creative AI support in-app without manually installing Python. See OPTIONAL_AI_SETUP.md for the clean-machine acceptance test.
