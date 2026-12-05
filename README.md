# FTT ModTool

FTT ModTool is a standalone project editor for Fallout: New Vegas and NVForever. A project can contain locations, NPCs, quests, dialogue, scripts and custom assets. Save, playtest and publish use the active project.

## Preview.102

World Builder’s **Show NPCs & enemies** includes actors placed by the loaded game files. Open an interior or a Mojave location such as Goodsprings, use **Select**, click an actor or its named marker, and choose **Patrol route…**. Click two or more stops and save. The route belongs to that placement. Leveled spawns have a marker because the game chooses their actor at runtime.

## Getting started

- Windows: run `Launch.bat` (Python 3.10+ and Tk). If requested, run `Install_Image_Support.bat` for image support. `Launch_Safe_Mode.bat` uses the software fallback.
- Linux: run `bash Setup_Linux.sh` if dependencies are missing, then `bash Launch.sh`. Use `bash Launch.sh --check` to check prerequisites.
- Configure the game and NVForever paths in Game & NVForever setup. Create or open a project; all editors share that project. Publish or playtest the full project.
- Optional AI and collision support are separate from normal authoring.

## Documentation

- [Source layout](SOURCE_LAYOUT.md) — domain packages and developer workflow.
- [Release history and detailed feature notes](CHANGELOG.md) — complete previous README, retained verbatim.
- [Gameplay Studio](GAMEPLAY_STUDIO.md) — scripts and visual gameplay.
- [NVForever playtest](NVFOREVER_PLAYTEST.md), [console](NVFOREVER_CONSOLE.md), [runtime verification](RUNTIME_PLAYTEST.md).
- [Release readiness](RELEASE_READINESS.md), [UI design](UI_DESIGN.md), [visual selector audit](VISUAL_SELECTOR_AUDIT.md).
- [License](LICENSE.txt), [copyright](COPYRIGHT.txt), [third-party notices](THIRD_PARTY_NOTICES.txt).

## Contributing

Keep changes within the editor that owns the workflow. Pair changes to game records with a synthetic round-trip or export test. For viewport changes, include the location type, rendering mode and steps to reproduce. Build test records locally from the fixtures in `tests/`. Keep saves, game archives, model weights, recorded voices and diagnostic dumps outside the repository.

## Development

Python 3.12 is the native build target. Run `python release_check.py --list` to list the editable test modules under `tests/`. Run `python release_check.py --module test_placed_population` for the placed-actor regression or `python release_check.py --suite foundation` for the foundation suite. The graphical regression runner requires a desktop session or Xvfb on Linux. Native build commands and GitHub Actions instructions are in [BUILD_RC.md](BUILD_RC.md).

## License

FTT-owned code is available under **GPL-3.0-or-later**. See [LICENSE.txt](LICENSE.txt), [COPYRIGHT.txt](COPYRIGHT.txt) and [third-party notices](THIRD_PARTY_NOTICES.txt). Supply your own installed game data. Optional AI models have their own terms. See [voice cloning and permissions](VOICE_CLONING.md).
