> Optional AI in the packaged EXE: no manual Python installation required. See [OPTIONAL_AI_SETUP.md](OPTIONAL_AI_SETUP.md) for one-click setup, repair, uninstall and compatibility.

# FTT ModTool 0.9.6-preview.100

**Optional voice cloning — responsible use:** Voice cloning is optional, installed only on request. You can build, record dialogue, playtest and publish mods without AI voice support. Do not publish, upload, sell or share cloned voices or sounds unless you have all necessary permissions for that use and distribution, including applicable recording, performance and voice rights. Unauthorized distribution can violate copyright, personality/publicity rights, contracts or other laws and is not responsible use. Free mods and private sharing are not automatic exceptions. Clearly disclose AI-generated audio to recipients. Generated recordings are embedded in project files and may be included in exported mods. Do not share project files or mod packages containing audio you are not authorized to distribute. See [Voice cloning and permissions](VOICE_CLONING.md).

**Preview.100:** Clear audio-rights warnings and explicit consent at registration, generation and audio-containing mod builds. No AI installation is required.

**Preview.99:** Height exaggeration labeled and reset when Terrain closes.

**Preview.98:** Stable full-detail terrain sculpting, optimized mesh updates; no shape switch on mouse press/release.

**Preview.97:** Introduced live viewport timing diagnostics and terrain optimizations; the adaptive sculpting preview was superseded in preview.98. See [Landscape tools](LANDSCAPE_TOOLS.md).

**Preview.96:** Content creation adds to the current project, including unnamed projects; only explicit New Project creates another project. Advanced sculpt brushes (erosion, noise, ramp, terrace) live in the existing Terrain toolbar. See [Landscape tools](LANDSCAPE_TOOLS.md).

**Preview.95:** World Builder heightmap import/export and procedural terrain presets. Retains placed references and paint; explicitly clears incompatible saved road definitions and exterior navigation drafts when replacing the entire terrain surface. Improved inline location creation errors and diagnostic logging. See [Landscape tools](LANDSCAPE_TOOLS.md).

**Preview.94:** Live terrain paging for large exteriors, with a bounded cell cache, regional prefetch, dirty-cell preservation and shared immutable history/save snapshots. Existing v3/v4 project format is unchanged. Object/paint storage remains resident. See [Terrain paging](TERRAIN_PAGING.md).

**Preview.93:** Cell-addressed exterior terrain, paint and reference saves; automatic transactional conversion of earlier .ftt files. Keep a pre-upgrade backup. See [Cell storage](CELL_STORAGE.md). Full editor loading remains unchanged.

**Preview.92:** Persistent construction layers for custom exterior and interior placed objects, with visibility, locking, assignment, selection and undo. See [Construction layers](CONSTRUCTION_LAYERS.md).

**Preview.91:** Expand individual interiors non-destructively to 262,144 × 262,144 game units. Use World Builder → Location settings → Expand construction area. Existing FormIDs and coordinates are preserved. See [World capacity](WORLD_CAPACITY.md).

**Preview.90:** Independently sized rectangular exterior worlds and non-destructive east/north expansion.

**Preview.89:** Allocate overflow references from the shared persistent FormID pool; raise outdoor capacity to 100,000 references, interiors to 192 per world and indoor capacity to 4,096 references per room. Preserve all previous IDs. See [World capacity](WORLD_CAPACITY.md).

**Preview.88:** Remove the 18-worldspace ceiling using persistent, on-demand FormID page allocations for new worlds; preserve legacy IDs, save reservations before publishing, and expose capacity in the Cell planner. See [World capacity](WORLD_CAPACITY.md).

**Preview.87:** Isolate selected cells in the 3D exterior editor to reduce scenery rendering work without changing project data or FormIDs. See [World capacity](WORLD_CAPACITY.md).

**Preview.86:** Regional 64 × 64 worldspaces, interactive Cell planner, and corrected terrain expansion with stable FormIDs. See [World capacity](WORLD_CAPACITY.md).

**Preview.75:** Single-sample cloned character voices in Sound Studio, powered by optional local Qwen3-TTS. See [Voice cloning setup](VOICE_CLONING.md).

**Preview.44:** Character Studio gains an edited-only viewport, expandable preview settings, grouped outfit fitting and a consolidated standalone Export menu. See `packaging/evidence/preview44-character` for tests and synthetic desktop screenshots.


**Preview.36:** Home groups all ten creation actions, provides a persistent project library and full-project publish/playtest footer, and keeps startup preferences in Settings. Ready game setup details collapse by default; storage starts with a compact list. Character Studio launcher duplicates are removed. See `packaging/evidence/preview36-home` for regression results and Linux test-desktop screenshots (synthetic setup).

The experimental full-body NPC model importer (previews .26–.33) has been retired. Existing full-body drafts are inactive and omitted on publish; remove the retired appearance from Project contents or save a normal appearance in Character Studio. Back up saves made with previously published experimental outfits before replacing those mods. The ordinary static model importer remains available.

**Previous preview.25:** Defeat NPC objectives and two combat journey templates. Persistent stage-guarded death-state queries, target validation, no implicit hostility changes. See [QUEST_JOURNEYS.md](QUEST_JOURNEYS.md). Development preview.

**Previous preview.24:** Three branching quest templates with two exclusive dialogue routes, a shared conclusion, editable contacts and objectives, and guarded common rewards. See [QUEST_BRANCH_TEMPLATES.md](QUEST_BRANCH_TEMPLATES.md). Development preview.

**Previous preview.23:** Companion creation review always exposes its Create/Save action; carried equipment is immediately editable with starting clothing retained. Review shows recording count, and inventory additions give feedback. Development preview.

**Previous preview.22:** Visual quest-stage graph with native dialogue transitions, branch/convergence authoring, stage inspector and static path review. See [QUEST_STAGE_GRAPH.md](QUEST_STAGE_GRAPH.md). Development preview.

**Previous preview.21:** Six editable multi-step quest templates (5–8 objectives), explicit contact/location/item assignments, ordered task validation, detailed review and active-stage guards for intermediate conversations. See [QUEST_JOURNEYS.md](QUEST_JOURNEYS.md). Development preview.

**Previous preview.20:** Responsive main toolbar, original-location removal guard, NPC model visibility parity, safe asset-preview fallback and continuation of the regression audit. See `packaging/evidence/preview20-audit`. Development preview, not a release candidate.

**Previous preview.19:** Partial regression audit, detached asset workers, material-paint callback cleanup, canonical branding and expanded default Foundation checks. See `packaging/evidence/preview19-audit`. Development preview; not a release candidate.

**Previous preview.18:** Delete saved projects or remove missing entries from Project Library with confirmation and active-project protection. Development preview.

**Previous preview.17:** Uniform scaling in home model placement; missing interior navigation generation at publish time and consolidated navigation review. Development preview.

**Previous preview.16:** Polished Player Home wizard, clearer progress and selection controls. Development preview only.

**Previous preview.13:** Desktop UI reliability: visible movement gizmos remain clickable during deferred redraws; dialogs scroll when larger than the monitor; keyboard confirmation, font-aware list rows and deferred location cleanup. Development preview only.

**Previous preview.12:** Improved interior navigation floor coverage for combined architecture, recessed rooms and raised floors. Existing drafts remain unchanged until regenerated in Navigation.

**Previous preview.11:** Reusable FTT content projects, saved gameplay templates, dependency reviews and bounded model-based prefab previews. See [reusable content](REUSABLE_CONTENT.md) for supported transfers and limits. Development preview, not a release candidate.

**New in 0.9.6-preview.10:** Development preview. Incremental named saves reuse the full saved location baseline, unchanged metadata is not loaded or re-encoded, and the scene cache maintains running geometry and texture budgets. See the synthetic benchmark under `packaging/evidence/preview10-historical/`. No project format change.

**New in 0.9.6-preview.9:** Development preview, not a release candidate. Guided quest completion guards and handover ordering, repeating-reward review, recorded-dialogue warnings and more accurate runtime checklists. Retains transactional ZIP export and original navigation checks. See [pre-release notes](PRE_RELEASE.md) and [native build instructions](BUILD_RC.md).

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

### Texture packs
Use **Globals → Texture Packs…** to install loose DDS packs into a reusable library and select the source layers for the current project. See [TEXTURE_PACKS.md](TEXTURE_PACKS.md).
