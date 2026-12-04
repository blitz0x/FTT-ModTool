# FTT ModTool 0.9.6-preview.100 — development preview

## Optional AI voice cloning — responsible use

Voice cloning is optional, installed only on request. You can build, record dialogue, playtest and publish mods without AI voice support.

Use only reference recordings you have the right to use for voice cloning, and obtain the speaker’s explicit consent or other valid authorization. Owning a recording, game or copy of a sound does not grant permission to clone a voice or redistribute the result.

Do not publish, upload, sell or share cloned voices or sounds unless you have all necessary permissions for that use and distribution, including applicable recording, performance and voice rights. Unauthorized distribution can violate copyright, personality/publicity rights, contracts or other laws and is not responsible use. Free mods and private sharing are not automatic exceptions. Clearly disclose AI-generated audio to recipients.

Generated recordings are embedded in project files and may be included in exported mods. Do not share project files or mod packages containing audio you are not authorized to distribute.

FTT does not verify ownership or consent. The author is responsible for obtaining and retaining permissions. If rights are unclear, omit the audio from anything you distribute. The app’s confirmation is not a license or legal clearance.

Voice generation and mod builds containing custom dialogue audio require explicit confirmation in the editor. These are self-attestations, not automated rights checks. Existing projects do not require migration.

## Recent improvements
- Larger rectangular worlds, expandable interiors, persistent reference allocation, cell-addressed storage, terrain paging, regional editing and construction layers.
- Heightmaps, procedural terrain and advanced sculpt brushes inside World Builder. Stable terrain detail during brush strokes and timing diagnostics.
- Creation actions add content to the current project; Terrain closes at normal height exaggeration.
- LOD unchanged. Windows executable, actual game runtime and optional voice inference require native testing. This is a development preview, not a certified RC.

## Earlier preview history

**Preview.41:** Manual creation draft recovery for NPCs, merchants and companions, including recorded voice and equipment. See `packaging/evidence/preview41-actor-drafts`. Checkpoints remain local and require matching project context. Windows and game runtime remain unverified.

**Preview.39:** World Builder direct Undo/Redo shortcuts, oriented selection bounds, enlarged move handles and optional Free orbit. See `packaging/evidence/preview39-world-controls`. The compact interior layout failure reproduces in preview.38; Windows native input and rendering still need verification.

**Preview.37:** Shared horizontal wizard progress rail across five creation flows; explicit companion identity validation. See `packaging/evidence/preview37-wizards`. Draft recovery and remaining specialized wizard layouts are not yet standardized.

**Preview.36:** Home groups all ten creation actions, provides a persistent project library and full-project publish/playtest footer, and keeps startup preferences in Settings. Ready game setup details collapse by default; storage starts with a compact list. Character Studio launcher duplicates are removed. See `packaging/evidence/preview36-home` for regression results and Linux test-desktop screenshots (synthetic setup).

The experimental full-body NPC model importer (previews .26–.33) has been retired. Existing full-body drafts are inactive and omitted on publish; remove the retired appearance from Project contents or save a normal appearance in Character Studio. Back up saves made with previously published experimental outfits before replacing those mods. The ordinary static model importer remains available.

Standalone mod authoring for Fallout: New Vegas / NVForever. This is an internal development preview, not a release candidate, 1.0 certification or a claim of complete GECK parity.

## Combat quests in preview.25

Two new multi-step combat journeys and native death-state objectives. Synthetic export tests verify persistent actor references and stage guards. Live death detection, earlier kills, persistence and completion reward behavior still require testing.

## Branching quests in preview.24

Three guided branching dialogue starters, explicit NPC assignments, two-route review and native quest creation with a shared reward. Synthetic regression passed; runtime branch persistence remains unverified. See QUEST_BRANCH_TEMPLATES.md.

## Companion creation fixes in preview.23

The review page now replaces Next with Create/Save companion in a reserved footer. The equipment step automatically copies starting inventory when first entered; existing custom inventory is retained. The targeted regression includes a small-window creation, first-visit weapon selection, recorded dialogue save/reload and archive export. Native Windows rendering and live gameplay remain unverified.

## Quest-stage graph in preview.22

Author and inspect native stages and guarded dialogue transitions, including alternative routes and convergences. Existing automatic transitions are inspected without rewriting their scripts. Static review is not runtime certification. See QUEST_STAGE_GRAPH.md and packaging/evidence/preview22-stage-graph.

## Quest journeys in preview.21

Six ordered templates expand the existing sequence authoring system. See QUEST_JOURNEYS.md and packaging/evidence/preview21-quests. User reports companion traversal works when navigation generates correctly; automatic generation coverage remains a priority. Quest runtime persistence remains to be tested with multi-stage projects.

## Regression audit in preview.20

- Remaining 167 baseline modules exercised on preview.19 (including the module added in that preview). Combined with preview.18 partial results, all 386 inherited modules have been exercised across the two baselines, not certified on a single version. See `packaging/evidence/preview20-audit` for final status and targeted retests.
- Main toolbar wraps to retain controls; original NPC preview visibility, original-location removal and missing asset path handling corrected.
- Native binary packaging, actual NVForever runtime certification, unresolved regression failures and platform-specific testing remain outstanding.

## Regression audit in preview.19

- Partial baseline audit: 219/385 modules completed; 208 passed. Targeted fixes and reruns retained with raw logs in `packaging/evidence/preview19-audit`.
- Detached asset loader workers, material Apply poll cleanup and canonical game label. Foundation includes recent preview-specific regressions; source subprocesses record fatal Python traces.
- Fullscreen restore remains unresolved, real game-data/Windows skips and remaining suite modules outstanding. Native packages and runtime certification remain pending.

## Release preparation in preview.14

- Deleted session recovery is recreated on the next autosave or explicit save, even when project content is unchanged. Existing external replacement sessions are protected rather than overwritten. Named project creation/open reports recovery write errors instead of masking them.
- Game & NVForever setup verifies the chosen project storage folder by creating it if needed and briefly writing a temporary probe on Apply. Project folders must be outside original game Data.
- Help → Developer Diagnostics → Reference workflows runs a 12-module synthetic reference suite. The Complete suite remains a separate gate. Skipped tests are flagged, not treated as passing. See `CERTIFICATION.md` for actual runtime acceptance requirements and current limitations.

## UI reliability in preview.13

- Exterior Move uses the displayed axis handles for a press during a deferred redraw when the current selection and world still match. The mesh-gizmo regression now exercises a real named exterior and ESP export, with movement, rotation, scale and serialized-transform assertions preserved.
- Shared dark dialogs cap their natural size to the owner's monitor work area, with scrollbars for overflow and automatic keyboard-focus reveal. Return activates focused buttons, including Cancel and confirmation choices. Tree rows respect font line height; tooltip placement uses the shared monitor helper.
- Pending location resumes are coalesced, cancelled on workspace hide/reset/shutdown and checked for visibility before running. No project format changes. Actual Windows scaling and multiple-monitor placement still need local tests; the main application minimum size is unchanged.

## Interior navigation coverage in preview.12

- Structural-kit support now recognizes raised surfaces below local overhead geometry or near the arrival elevation, rather than relying exclusively on the model's lowest vertex. Explicit floor-like material names provide additional evidence for structural and unclassified static models; furniture and roof categories are not promoted. Existing obstacle, gap, clearance and triangle-budget checks remain.
- Automatic room creation and manual generation use the same detector. Generation reports uncovered arrival markers. Existing navigation drafts are deliberately preserved until the user chooses Generate interior; this retains painted edits and undo history.
- Visible-mesh heuristics are not Havok collision or engine traversal. Real room assets and NVForever traversal require local verification.

## Reusable content updates in preview.11

- Project Library can save selected content and supported dependencies to a new compressed `.ftt` file; Gameplay Studio can share saved background scripts and import reusable content with a detached review and undo. Existing files are never overwritten. No new format or separate projects within the active workspace.
- Prefab selection displays actual available model geometry within a bounded rendering budget, with labeled origin markers for unavailable/over-budget models. Dependencies are reviewed by source, local FormID, EDID and record type, with unambiguous official identity remapping only. Project-owned models/records must use the project transfer path, not a prefab reference file.
- Transfer validates script items, original reference targets and compatible interaction targets before committing. Copied recordings retain stale-speaker warnings rather than silently reassigning historical voice provenance. Existing limits on custom binary reference layouts, appearance filename reuse, original location edits, navigation regeneration and project-wide overrides remain.
- See `REUSABLE_CONTENT.md` for instructions and redistribution precautions. No new native binaries or runtime certification.

## Performance updates in preview.10

- Named saves now reconstruct the previous on-disk location layout from the detached canonical baseline and saved active exterior under the transaction lock. Unchanged terrain, inactive locations and resource metadata are skipped. Manual, periodic and close saves use the same improvement. Recovery no longer loads unchanged metadata; non-binary fields use direct JSON encoding.
- Scene mesh-cache budgets are accounted for incrementally, avoiding repeated full-cache scans. Existing limits, eviction order and selectable proxies remain unchanged. Graphics details reports geometry and diffuse-source bytes, not total GPU memory. Generated entrance rows are built in a single pass.
- Existing SQLite project/recovery format, transaction safeguards, conflict protection, asset hashing and 60-second autosave policy are unchanged. Full validation, snapshot detachment and initial/large changed-section writes still cost time. No new Character Studio GPU-memory or rendering algorithm changes.
- `incremental_save_benchmark.py` measures storage-only transactions. On this environment, seven metadata edits in a synthetic six-exterior project (24 MiB embedded payload) had median 218.130 ms on preview.9 versus 3.331 ms on preview.10. This is not end-to-end save latency or a real game performance claim.

## Gameplay reliability updates in preview.9

- Exact wizard finish scripts recheck the active stage at execution, consume required delivery items before stage completion, and retain guarded dialogue payment if another authored action can set the completion stage or explicit stage scripts exist. Custom completion actions are not rewritten. Existing project data is unchanged.
- Mod Doctor warns about top-level reward actions in repeating GameMode streams and about recorded quest dialogue whose subtitle or speaker changed. Recordings are preserved. These checks do not prove arbitrary conditional scripts are once-only.
- Runtime checklist now covers companion combat and waiting persistence, shop opening hours (including overnight), and recorded dialogue and lip movement. Automatic merchant restocking is not supported.
- Preview builds can run manual native packaging but cannot create tagged draft releases. RC numbering resumes only when a release candidate is selected.

## World reliability updates retained from RC3

- Original arrival checks inspect loaded master/profile winners without modifying their geometry. This is a geometric coverage check, not proof that NPCs can traverse the original door; a profile must be reloaded when its sources change.
- Inspect door landings now includes original-world player homes, reports exact interior XYZ connectivity, and does not imply that separate stair surfaces connect. Publishing reports disconnected step seams; use the existing native geometry seam inspection and selected-seam repair before testing NPC routes.
- Rooms with placed project NPCs but no navigation draft are flagged during automatic navigation preparation. Excluded connections do not trigger missing room-draft warnings.

## Changes retained from RC2

- Export mod ZIP now produces a matching `.report.json` integrity manifest and `.README.txt` installation notes alongside the archive. The ZIP's Data-root layout is unchanged. Mod Doctor → Verify mod ZIP checks the original archive against its report. The three outputs are staged together; ordinary commit failures restore previous files.
- ZIP creation rejects nonportable resource paths and reserved plugin names and verifies the exact file inventory and content hashes. The report lists required masters and archive/member SHA-256 hashes. These are integrity checks, not proof of asset ownership or runtime compatibility.
- Guided quest rewards are not automatically moved to stage scripts if an authored object event independently sets that completion stage. In-game reward repetition still needs testing.
- Native builds capture resolved build dependencies and run portable archive regression checks. For a future actual RC source version, pushing a matching RC tag creates a draft prerelease after both platform jobs pass. Manual publication remains required.

## Before sharing

- Test clean Windows and Linux installations, standard and safe rendering, fullscreen, input and high DPI. Windows executables are unsigned unless separately signed. Linux direct deployment/launch has limitations; use ZIP export where required.
- Run the five reference projects in disposable NVForever profiles: player home, companion, gameplay/equipment, outpost, mini-DLC. Record exact engine executable and plugin hashes, revision, platform and observed results in Mod Doctor.
- Review original-world navigation warnings: existing master NAVM topology is not automatically rewritten. Verify NPC and companion traversal, save/reload, repeated rewards, speech/LIP and native scripts. Full region/LOD and arbitrary existing-plugin editing remain out of scope for 1.0.
- Review all generated resources for redistribution rights. Export safeguards prevent arbitrary path types but do not determine the ownership of texture/mesh/voice content. Do not bundle game masters, BSAs, game executables or unlicensed assets. Review third-party notices before distributing native binaries.
- Use the SHA-256 checksum sidecars to verify binary downloads. For source or native CLI archive checks: `python rc_entry.py --verify-mod MOD.zip` or `FTTModTool --verify-mod MOD.zip`; keep the export report alongside the ZIP.

The new native binaries have not been built or run in the source preparation environment. Use manual CI artifacts for development testing and verify runtime gates before preparing a release candidate.
