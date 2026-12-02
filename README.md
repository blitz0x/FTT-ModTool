# FTT ModTool 0.9.6-preview.8

**New in 0.9.6-preview.8:** Shared toolbar builders across all four World Builder location types. Camera, history, construction and scene controls use one layout; movement controls now live in Settings → Movement settings.

**New in 0.9.6-preview.7:** Unified World Builder controls: shared NPC drawer for all locations, original-location connections managed through Travel, and no redundant original-location toolbar.

**New in 0.9.6-preview.4:** Removed the redundant World Builder shortcut row. Sky & Weather now opens from Home → Globals. Travel and Navigation remain available in the scene tools and all previous commands remain in the Workspaces / All tools menus.

**Introduced in 0.9.6-preview.3:** Optional named fast travel destinations in the player-home wizard. World Builder → Travel → Map markers lets you create, rename, reposition, rotate and remove destinations. Discover by visiting, show undiscovered on the map, or unlock immediately. See CHANGELOG.md for details.

Standalone project-first mod authoring for Fallout: New Vegas / NVForever.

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

## This release

Home creation buttons open the actual creation tools directly. Optional tutorials are available from the menu beneath the Home creation buttons. The compact, floating tutorial follows the selected project content and supported wizard pages, automatically recognizing committed changes and saved project state. Review steps and in-game testing still require user judgment. Closing the tutorial does not close the editor or change the project.

Use a clean application folder when upgrading from versions before preview.12 because source modules were reorganized.
