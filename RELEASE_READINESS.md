# 0.9.5-preview.8 — Guided quest outcomes and branch rewards

- In Dialogue graph, select an action-free leaf and click **Quest outcome…**. Choose Complete via dialogue or Fail via dialogue; select the active stage, enter the journal message and select the objectives that this ending completes. Add alternate linked choices before assigning their outcomes. Existing actions, conditions and voice takes are not overwritten (conditions and voice takes remain intact).
- Successful endings can award XP, caps and up to 32 item entries using the existing game/project item picker. Duplicate item quantities are combined. Each ending gets a new higher stage ID, exact-stage availability and an exact-stage / stage-not-done result guard. Other endings remain authored independently. Generated terminal dialogue ends the conversation. Failed endings do not grant rewards or mark objectives completed.
- **Fail when NPC dies** creates a native OnDeath event on a placed, independent, nonessential NPC. It triggers only during the selected active stage, not retrospectively or across every stage. NPCs with existing death actions must be configured in the advanced event editor instead; no silent overwrite. Failure and completion use native QSDT flags 0x02 and 0x01 respectively (https://tes5edit.github.io/fopdoc/FalloutNV/Records/QUST.html). These flags change quest journal status, not necessarily stop the quest script.
- The tool is transactional; save the dialogue graph to commit the whole project. No new save schema. Existing custom scripts can still explicitly change stages, so runtime checks remain necessary. No quest timers or automatic multi-stage death monitoring added in this release. Existing outcome actions can be edited through advanced native action/stage editors.
- Verification: 75 selected regression tests and 13 subtests passed under Linux/Xvfb. Covers reciprocal branch outcomes, native stage flags, guarded result scripts, death event script export, cancellation, persistence, reward items, and prior quest workflows. Live NVForever testing and Windows UI verification pending. See ReleaseEvidence/guided-quest-outcomes/tests.log.

# 0.9.5-preview.7 — Guided dialogue branches and conversation walkthrough

- In Dialogue graph, select a non-ending topic and choose **Create branch…**. Enter two player options and NPC replies. Choose ordinary alternatives or a Skill check to generate complementary >= and < native conditions; these are availability gates, not simulated dice rolls. Each choice can end the conversation and optionally set an existing quest stage. The pair is created atomically using ordinary project DIAL/INFO topic data and stable IDs. No new saved schema. Existing topics are preserved.
- **Preview conversation…** starts from entry topics and follows authored links. Read responses, requirements and result action names; go back or restart. It is a read-only structural walkthrough, not a runtime simulator: all authored choices are offered, even if native conditions would hide them. No quest state or scripts execute. Runtime validation remains necessary.
- Fit graph, zoom buttons and Ctrl+wheel improve graph navigation; middle-drag pans. Nodes identify condition checks, actions and ending topics. New nodes fit beside their parent. New linked choices inherit the exact stage set by a simple unconditional same-quest action, where inferable; complex result scripts are not simulated. Graph warnings use this inferred stage for simple links. Existing recording, condition and action editors remain available.
- Tests: 92 selected regression tests and 22 subtests passed under Linux/Xvfb, including native TCLT/CTDA and script export, atomic invalid input handling, walkthrough navigation, graph zoom and save. Windows layout and live NVForever branch behavior remain unverified. See ReleaseEvidence/guided-dialogue-branches/tests.log.

# 0.9.5-preview.5 — Speaker-eligible Sound Studio

- Sound Studio now evaluates native speaker conditions on both QUST dialogue and INFO records. Shared voice type alone is no longer enough to include a contextual quest's dialogue. Generic, GenericAdult and GenericAdultCombat (and other explicitly recognized general dialogue pools) remain available when their conditions and voice assets match.
- Native GetIsID, GetIsReference (new actors), GetIsClass, GetIsRace, GetIsSex, GetInFaction, GetFactionRank, GetIsCreature, GetIsVoiceType (including base FLST lists) and actor list conditions are evaluated where statically known. AND/OR groups, all six numeric comparisons, and subject vs target/reference distinction are preserved. New actors do not inherit the template's faction memberships. The catalogue cache is invalidated on changes to speaker identity, class, faction or relevant record links.
- Non-general quest dialogue requires positive actor scope rather than voice alone. Unknown runtime conditions are not simulated; location-only or dynamically enabled quest dialogue can be omitted, and matched lines still depend on game state. Quest stage and objective conditions are not mistaken for quest-wide dialogue conditions. Existing recordings outside the filter remain visible and removable. No export or save schema changes.
- References: https://tes5edit.github.io/fopdoc/FalloutNV/Records/Subrecords/CTDA.html ; https://geckwiki.com/index.php?title=Voice_Type ; https://fallout.fandom.com/wiki/Fallout%3A_New_Vegas_quest_IDs ; https://fallout.fandom.com/ru/wiki/DialogueExportGSChet.txt (generic adult dialogue pool names). No local FalloutNV.esm/voice archives were supplied, so actual line counts and runtime eligibility remain unverified.
- Verification: 163 selected tests passed on Linux/Xvfb. See ReleaseEvidence/speaker-eligible-sound-studio/tests.log.

# 0.9.5-preview.4 — Character-first Sound Studio

- The left-hand roster lists every project narrative NPC, including those without authored dialogue. Select a character to see quest, service, companion and merchant dialogue together with original FalloutNV.esm voice-type responses. Search spoken text or context and filter by source or recorded takes. Listen to a replacement or the original recording separately. Original WAV preview is native on Windows; compressed original audio preview requires FFmpeg on PATH.
- Original dialogue is discovered from base-game INFO records, voice-type conditions, and matching loose/archive audio paths. Runtime conditions may affect which lines actually play. Non-verbal responses with matching audio are listed as well. DLC and installed mod dialogue, standalone sound effects not attached to INFO responses, and exact runtime eligibility are not covered.
- Edit project dialogue text and audio together. Eligible simple single-response original INFOs can be replaced for independent project NPCs, without overwriting shared voice files or changing the voice type. A scoped original INFO override excludes the selected actor; a new INFO includes that actor and retains the original conditions. These are experimental native record edits; other mods editing the same INFO can conflict. Scripted, linked, multi-response, special and original-actor lines are read-only. Removing the take restores original text/audio. New recordings are embedded in the project; WAV/LIP pairs publish normally and are undoable. Existing takes are retained by NPC edits; changing the NPC seed requires restoring its original lines first. Cross-project transfer remaps replacement identities.
- Native formats: https://tes5edit.github.io/fopdoc/FalloutNV/Records/INFO.html and https://tes5edit.github.io/fopdoc/FalloutNV/Records/Subrecords/CTDA.html. Voice filename convention checked against xEdit FNV Export dialogues. Actual base-game archives, Windows playback/recording and live NVForever selection of new INFOs need testing.
- Regression results: see ReleaseEvidence/character-sound-studio/tests.log.

# 0.9.5-preview.3 — Guided shop and service setup

- In the NPC role page (including Create a shopkeeper), enable merchant and open Shop setup. Choose General store, Medical supplies, Weapons and ammunition, Food and drink, or Custom / keep existing. Stock presets resolve exact loaded base-game records, report unavailable candidates and merge minimum quantities without duplicates or reducing existing stock. Minimum shop funds are private merchant inventory, not actor-carried caps.
- Optional business hours default to 08:00–18:00 for new shops using the dialog; existing shops retain their previous unrestricted hours until explicitly changed. Hours are stored with the merchant configuration and compile to native GetCurrentTime CTDA conditions on generated trade and service topics (including overnight OR logic). No hard gating of unrelated vanilla or custom dialogue. Native conditions format reference: https://tes5edit.github.io/fopdoc/FalloutNV/Records/Subrecords/CTDA.html . Actual runtime behavior requires testing.
- Optionally generate matching daily work/sandbox packages near the starting position. Replacing existing schedules requires confirmation. The separate daily routine planner supports home/work/leisure and now defaults to services during work for service-only actors as well. Opening hours do not automatically change when the routine is separately edited.
- Enable repair, training, haircut and appearance services from the same dialog; existing custom dialogue, recordings and lesson settings remain untouched. Customize service details in Services. Review includes stock count, hours and indoor placement warning. Draft changes are committed only by saving the NPC; cancel leaves the draft unchanged.
- Merchant placement requires an interior; stock is not automatically replenished. Medical supplies are sale items, not a healing service. Windows layout and live NVForever behavior (especially native barter, service menus and opening hours) remain unverified.
- Selected regression suite: 69 passed, including four new tests for stock resolution, merge, clock conditions, overnight schedules, save/reload, native export and draft cancellation. See ReleaseEvidence/guided-merchant/tests.log.

# 0.9.5-preview.2 — Guided daily routines

- Use Plan daily routine in an NPC's Schedule tab, Plan home, work & leisure from the guided NPC's Daily routine dialog, or Daily routine from the companion review. Choose Home and work, Home and leisure, or Stay near home; select destinations in project worlds or available original-game cells, with location search. Adjust bedtime, waking, work hours and leisure duration. The preview shows the resulting daily windows and destinations. Overlapping sleep and work windows are rejected, and overnight schedules are supported.
- Plans compile into the existing native PACK rows, cover the entire day without overlap, and use the normal project save and export path. Existing custom schedules are replaced only after confirmation; cancel leaves the draft unchanged. The original one-click starting-location presets and individual package editor remain available. Companion follow/wait packages retain higher priority; the custom routine applies when dismissed. No new project schema or runtime script dependency.
- Scheduled custom exterior destinations now seed automatic navigation generation during publish/playtest. Existing authored navigation is preserved. Schedule diagnostics account for original-home connections and current automatic navigation settings. Base-game cells are read-only and vanilla route connectivity is not proven.
- Destination selection is cell-level or near the NPC's editor location, not a specific chair, bed or path. The engine chooses actions and timing; work packages are sandbox behavior, not scripted jobs or guaranteed shop opening times. Accessible furniture, connected doors, and runtime pathfinding still need in-game verification. Windows UI rendering is not tested in this environment.
- Selected regression suite: 95 passed; see ReleaseEvidence/daily-routines/tests.log.

# 0.9.4-preview.34 — Smart room-kit fitting and interior assembly previews

- Smart room-kit fitting is enabled by default in project interiors. Toggle it in the object inspector or Scene menu. Near compatible upright cardinal structural pieces, placement aligns floor tile seams and surface heights, wall/door bottoms to floors and ceiling bottoms to wall tops. It prioritizes nearby visual bounds over coarse grid snapping; Alt bypasses all placement magnets. Maximum correction per axis is 32 game units. Existing objects are not modified automatically. The setting is independent of regular grid and edge magnets.
- Single-level interior prefabs with known floor tile bounds can join an adjacent floor as a rigid assembly. Rotation, relative offsets and scales are preserved. Large or multilevel assemblies and pieces without suitable bounds retain ordinary placement. Actual model ghosts are shown for interior prefabs and copied groups using the same transforms as placement, with a bounded render budget and marker fallback for missing/deferred models. Exterior and original-location assembly preview paths are unchanged.
- Fitting is based on visual model bounds and name-based categories, not collision meshes, explicit kit sockets or a guarantee of compatible artwork. This is placement assistance, not automatic door linkage or runtime pathfinding. Windows OpenGL and live NVForever verification remain pending.
- Focused tests: 65 passed; additional UI and geometry tests: 27 passed. Five old room-template tests fail during fixture setup on both preview.33 and preview.34 because the legacy home workflow no longer creates a blank interior. The current direct-room creation tests passed. See ReleaseEvidence/room-kit-fit/ for logs.

# 0.9.4-preview.33 — Automatic custom exterior navigation

- Normal publish/playtest/export now finalizes saved custom-exterior drafts by default, and generates missing cells around travel endpoints and placed NPCs/encounters, including cross-world connections. Coverage is the bounding rectangle of the arrival and occupied cells with a one-cell margin, not a full-world generation guarantee. Unused worlds with no drafts are not automatically meshed. Native spatial grids, reciprocal border edges and valid door-triangle links are exported. Generated coverage is an export snapshot; saved painting/geometry is never replaced. Stale saved drafts produce review warnings.
- Exterior Navigation now has an automatic mode checkbox and Generate travel coverage, which saves the missing automatic cells as an editable, undoable draft. Existing explicit exterior export settings are preserved as manual choices; enable automatic mode to migrate them. The project-wide automatic navigation setting still controls automatic interior and exterior processing. Advanced rehearsal checks saved drafts, so save travel coverage first if needed.
- Original-game home and gate arrival coverage is checked read-only against the relevant base FalloutNV.esm navigation cell; a warning is reported if the landing cannot be matched. Mojave persistent gates are checked against the physical terrain cell. No master NAVMs are overridden or modified; installed overrides, reciprocal vanilla door metadata and engine traversal remain unverified. NAVI remains opt-in. Exterior generation is terrain-only and uses approximate visible-model clearance, not Havok collision or multilevel exterior geometry.
- Selected regression suite: see ReleaseEvidence/automatic-exterior-navigation/tests.log. One legacy disabled-export test now explicitly selects manual project navigation, reflecting the new default. Windows and NVForever live playtesting remain pending.

# 0.9.4-preview.32 — Direct 3D navmesh painting and connectivity diagnostics

- Use Paint navmesh on the interior toolbar (or Scene menu on compact layouts), or Paint in 3D from the Navigation window. Paint Walkable, Blocked or Preferred by dragging on the floor overlay. Each stroke is a single undoable project edit. Escape cancels, Done returns to object selection. Camera-aware picking selects the foremost navmesh surface, respecting ceiling cutaway; it can paint through scenery/props and is not a collision raycast.
- Islands mode colors walkable triangles outside the largest exact float32 edge-connected region purple and invalid topology orange. The overlay updates after committed strokes. Linked arrival markers flag blocked, absent, mismatched-height or isolated landings when door markers are visible. A separate valid room or floor may legitimately be disconnected; the largest region is a heuristic, not an engine reachability proof. No automatic edits are made to join islands.
- Existing navigation drafts and publishing behavior are retained. Stale geometry must be regenerated before painting. Native exterior navigation integration and Windows OpenGL/in-game testing remain outstanding.
- Selected regression tests: 87 passed, including viewport strokes, cancel, undo/redo, stacked-floor picking, connectivity, landing checks, layout, 2D painting and native navigation export.

# 0.9.4-preview.31 — Player home door cleanup

- The player-home wizard now removes unused copied DOOR references by default, preserving the chosen indoor entrance (including a newly placed entrance), known local stall doors, and doors identified as bathroom/restroom/toilet/lavatory/washroom/shower assets by name or model filename. The original game and existing projects are not changed. Static frames and geometry are retained. Uncheck Remove unused interior doors to keep the original layout's door references.
- The cleanup count and the indoor entrance preview use the same filter as creation. Navigation generation follows cleanup; both custom and original-game exterior home links are supported. Regular interior copying is unchanged.
- Selected regression tests: 36 passed, including cleanup, preview, native export, undo/redo, original-location homes, navigation and opting out. Bathroom identification is name-based rather than room geometry analysis; generic bathroom doors may require opting out. In-game verification remains pending.

# 0.9.4-preview.30 — More usable prefab navigation and topology repair

- Default 32-unit grid and 8-unit clearance; automatic generation retries coarser resolutions within a time budget. Obstacles are clipped against the actual triangle footprint, not an entire square. Actors and linked door leaves are not permanent obstacles. Headroom and actual floor checks remain.
- Nearly coincident samples of the same floor triangle are resolved without merging separate levels. Older drafts with native edge conflicts receive a validated, non-destructive repair attempt at publish time. The Navigation editor provides an undoable Repair overlapping floors action. Regenerate older drafts to take advantage of the new obstacle sampling; manual paint is never automatically regenerated. Other invalid topology remains a publish error.
- Engine traversal and actual collision geometry remain unverified; original exterior NAVMs are unchanged.
- Selected regression tests: 91 passed, including repaired native edge conflicts, original-home links, UI painting and export. One delayed Tk callback warning.

# 0.9.4-preview.29 — Automatic interior navigation finalization

- Automatic interior navigation is enabled for new and existing projects by default. Publishing, playtesting, and ESP/archive exports enable valid authored interior geometry, spatial grids, and door metadata without a separate rehearsal or manual checkboxes. A project-wide manual mode remains available in the interior Navigation editor.
- Prefab creation seeds the draft and enables door metadata. Export uses a detached snapshot and preserves manual painting. Invalid enabled or stale drafts are rejected before replacement; unavailable or empty unenabled drafts produce navigation warnings. Unmeshed connected interiors also produce warnings.
- Original-location home entrances are finalized after original scenery is merged, preserving other door entries on the same NAVM. Optional NAVI is generated after this pass. Landing edits are used on each build.
- Original master NAVMs are not modified, exterior generation remains manual, and global NAVI is not automatically enabled. Runtime validation of this release still requires NVForever testing. The prior release's experimental workflow was confirmed by the user to restore companion movement in their home.
- Focused synthetic regression run: 100 tests passed (one delayed Tk callback warning). Includes new automatic publishing, migration, original-home door metadata, optional NAVI, and non-destructive export tests.

# 0.9.4-preview.28 — Dual 3D travel arrival editors

- Travel Details / Connections replaces schematic arrival plans with two embedded, independently navigable construction viewports. Place directly on loaded floor/terrain, click Face to aim, move XYZ handles, or rotate. View / tools offers quick turns, focus, top view, fit, reset, cutaway and optional exact coordinates.
- Both project and original-game player-home endpoints use the same arrival-only scene, with locked scenery and doors. Cross-world connection creation uses the same two panes. Drafts are saved together using the existing validated travel transaction; no format changes. Small windows hide redundant explanations to retain viewport height.
- The two embedded views use the shared renderer's sequential readback path instead of independent Windows native presentation surfaces. Software-rendered synthetic fixture tests passed; textured Windows OpenGL and live NVForever runtime remain unverified. Surface picking is based on loaded render geometry, not collision validation. Separate legacy generated-door and world-entry creation tabs retain their prior interfaces.
- Selected regression suite: 53 passed (see ReleaseEvidence/dual-travel-3d/tests.log).

# 0.9.4-preview.27 — Continuous interior navigation painting and live floor overlay

Hold and drag across the interior navigation plan to paint walkable, blocked or preferred triangles. The brush samples between pointer events, previews states without modifying the project, and commits the whole stroke on release as one history entry. Escape cancels the stroke. World Builder shows the saved and in-progress triangles at authored elevations with a small visual-only offset, translucent depth-tested OpenGL fill and edges, or a stippled painter-sorted software fallback. The overlay is on by default in project interiors, is toggleable through the toolbar (Scene menu at narrow widths), and indicates stale drafts. Keep the modeless navigation window and World Builder visible together to see live updates. Painting remains in the 2D inspector; existing original-game navigation meshes and exterior navigation editing are unchanged. The overlay is not part of export. No new dependencies or project format changes.

Verification: 53 selected Linux/Xvfb tests passed, including new stroke/overlay tests, existing geometry, export, toolbar and location workspace tests. The initial 44-test batch exposed a small-window toolbar height regression, corrected by moving the overlay toggle into the Scene menu at narrow widths. OpenGL call sequencing tested with a mock; actual Windows/OpenGL display and NVForever runtime unverified. Evidence: ReleaseEvidence/interior-nav-live-paint.

# 0.9.4-preview.26 — Interactive travel arrivals and original-world home connections

Travel details now uses a larger, interactive arrival editor at each end of a placed-door connection. Click or drag on the plan to position the player in XY, select Face (or right-click) to aim, rotate by 45° or 180°, mirror across the door, face away, reset to automatic, or enter exact X/Y/Z/facing values. Use the 3D scene for actual surface placement, height adjustment and inspection. Plan moves preserve Z and the plan shows reference positions rather than collision or verified walkable geometry. Edits remain drafts until Save changes / Save arrivals. The same controls are used for new project-wide connections and existing cross-world links. World entry & exit also exposes interactive arrival controls on both sides of generated original-game gates.

Player homes built in original Mojave cells are recognized as linked in the project-wide travel list, local connection list, original-location entrance selector, interior door overlay and location map. Existing homes need no migration. Both original exterior and project interior arrivals can be saved independently, undone, reset, disconnected without deleting either placed door, and exported through the existing reciprocal XTEL writer. Custom arrivals use optional absolute poses; old projects retain their automatic offsets. The original-world home scene uses the loaded original location, including saved scenery edits and landscape. Inclusion filtering can omit a home connection without deleting the house. Home doors are not offered as free doors in project and generated-entrance pickers. The separate legacy generated exterior-door creation workflow retains its existing editor. No new dependencies.

Verification: 52 selected Linux/Xvfb regression tests passed, 4 new focused tests passed, and the final 6-test follow-up passed (overlap). A high-DPI button fit failure in the initial run was corrected. An unrelated narrative UI assertion failed in the mixed preliminary batch and passed when rerun in isolation on both the original and updated builds. Some mixed runs emitted a delayed Tk resume callback warning. No actual Windows or NVForever game traversal was tested. Evidence: ReleaseEvidence/travel-arrival-redesign.

# 0.9.4-preview.25 — Local doors and automatic interior navigation

Bathroom, restroom, toilet and shower stall doors are normal interactive DOOR assets, not travel entrances. They remain placeable and retain their original base records, but are excluded from new travel connections, unlinked overlays and house entrance selection. Copied furnished interiors and connected player homes automatically generate an editable layered navigation draft from installed model geometry, including combined structural room kits. Native export is enabled when the existing writer validates the generated geometry and all source models are available. Missing models or incomplete geometry can leave an editable draft without native export; open Navigation to inspect or regenerate. Existing manual drafts are preserved; subsequent geometry edits can make the mesh stale and require review/regeneration. Empty interiors and existing untouched rooms are not modified, and original Mojave navmeshes are not replaced. Creation and its draft are saved and undone together. Generation is synchronous within the existing progress indicator with a cooperative eight-second time budget (individual model reads may exceed it). Visual geometry is not verified engine collision or pathfinding. No new dependencies or format changes. Windows and engine verification remain outstanding.

28/28 reported tests passed in the first isolated Linux/Xvfb batch and 31/31 in the follow-up batch (overlap), no callback warnings. A preliminary direct unittest run without Xvfb failed two GUI tests due to an unavailable display; both passed in the isolated run. Evidence: ReleaseEvidence/auto-interior-nav and ReleaseEvidence/auto-interior-nav-final.

# 0.9.4-preview.24 — House workflow visual choices

29 reported tests passed across six archived modules on Linux/Xvfb, no detected callback warnings. New tests cover name/path filtering (including BLD11CorIn01 and Bld10Mid02), read-only original cell preview and modal grab restoration, independent native indoor/outdoor door models and reciprocal links, and draft door replacement without moving it. Initial filter test caught warehouse matching the house substring; corrected and reran all selected tests. Evidence: ReleaseEvidence/home-visual-choices-final. Earlier attempt retained in ReleaseEvidence/home-visual-choices. Windows and in-game testing remain outstanding; filter is heuristic rather than mesh-certified.

# 0.9.4-preview.18 — Remove project content

Home Contents now removes authored interiors, exteriors, and project NPCs, including NPCs without custom appearance edits. Original game records are not deleted. NPCs, quests, factions and dialogue can also be removed from Home’s NPCs & Quests tab. Dependent content must be moved or cleared before deletion. Door connections are removed with deleted locations; exterior removal retains a hidden storage namespace and any existing interiors, and excludes its terrain from native publishing. Changes are undoable. Deleted interior IDs may be reused by later creation; use a fresh test save when removing published content. Includes preview.17 outdoor-only creation and cell explanation. No new dependencies. Linux/Xvfb: 58 reported regression tests passed and 10 follow-up tests passed (overlap), including native export without removed terrain and dependency rejection. Windows/NVForever runtime unverified. See ReleaseEvidence/content-removal.

# 0.9.4-preview.17 — Outdoor creation usability

35 reported tests passed across four modules on Linux/Xvfb, including two new UI tests for dedicated exterior mode, size selection, advanced-size retention, actual creation, and the shared dialog. Evidence: ReleaseEvidence/exterior-creation/test.log. Windows and runtime testing remain outstanding. Previous unrelated World Builder hotkey fixture failure was not retested.

# 0.9.4-preview.16 — Game Preview editing

Five regression modules passed completely; overall 50 of 51 reported tests passed, with one existing World Builder hotkey fixture failing identically in unmodified Preview 15. Evidence: ReleaseEvidence/preview-editing/report.json and baseline-hotkeys.log. Seven new targeted tests passed for project interior/exterior deletion, duplication, shared undo/redo, depth-based surface placement, browser and cancel, original reference protection, remote-world editing and linked door cleanup/native export. No skips or detected callback warnings. Windows and NVForever runtime remain unverified. No project schema changes or dependencies.

# 0.9.4-preview.15 — Original interior layouts

50 reported regression tests passed across seven modules (overlapping core fixtures). New tests cover source-relative transforms, disabled and helper exclusion, separate native CELL and REFR identities, stripped teleport links, save/reopen, undo/redo, cancellation, and the embedded preview path. Evidence: ReleaseEvidence/housing-copy/test.log. Tests use synthetic game data; real game layouts and runtime behavior remain unverified. No additional diagnostics features.

# 0.9.4-preview.14 — Visual room selection

Five targeted modules, 21 reported tests passed, zero skips or callback warnings. Tests exercise rejecting unsuitable suggested geometry, matching kit ceilings, open ceiling fallback, visual browsing, light swatches, and previous room creation/undo/export paths. Evidence: ReleaseEvidence/visual-room-final. Actual Windows, game asset fit and runtime remain unverified. No new diagnostics features.

# 0.9.4-preview.8 — Voice preservation

Six Linux/Xvfb regression modules, 39 reported tests passed, zero skips and callback warnings. Updated tests cover edited recruitment, trade, service and quest dialogue, WAV/LIP preservation, explicit removal, MO2 republishing, and inline recording status. Evidence: `ReleaseEvidence/voice-preservation/`. Existing synthetic tests do not establish real NVForever playback.

# 0.9.4-preview.5 — Dialogue recording and Sound Studio

Linux/Xvfb: 63 reported tests across 9 modules passed; compact-control follow-up 38 across 4 modules passed (overlapping tests), zero detected callback warnings. Six new focused tests exercise capture format, mocked WinMM buffer capture and cleanup, inline dialogue recording, cancellation, stale-text handling, Sound Studio editing and undo. Existing native voice export regression passed. TestSuite.zip contains 334 modules. Real microphone hardware and NVForever runtime playback are unverified. Evidence: `ReleaseEvidence/sound-studio/` and `ReleaseEvidence/sound-studio-compact/`.

# 0.9.4-preview.4 — NPC placement and companion creation

Ten Linux/Xvfb regression modules passed, 70 reported tests, zero failures/skips/detected callback warnings. Six new focused tests verify visual draft proxy and transform adjustments, original exterior companion creation via the beginner wizard, saved project reload and native persistent ACHR/dialogue links, coexistence with multiworld entrance gates, preservation of winning source CELL context, and atomic rejection of missing persistent cells. Evidence: `ReleaseEvidence/npc-visual-placement/`. TestSuite.zip contains 333 modules. Tests use synthetic game records and software rendering; Windows, real NVForever behavior and first-time-user acceptance remain unverified. No project format changes.

# 0.9.4-preview.3 — NPC inventory and personality

Four Linux/Xvfb modules passed, 32 reported tests, zero skips or detected callback warnings. Two new tests in the existing archived wizard module verify the enabled item controls, adding a weapon and ammunition, quantity changes, retaining gear across clothing changes, native synthetic export and descriptions matching native presets/advanced settings. No new diagnostics features or project format changes. Windows, actual NVForever behavior and novice acceptance remain unverified. See `ReleaseEvidence/npc-inventory-personality/`.

# 0.9.4-preview.2 — NPC creation usability

Eight Linux/Xvfb modules passed, 75 reported tests (including imported overlapping fixtures), no skips/failures/detected callback warnings. Four new journey tests cover direct Home entry, required name, Back/Next draft, clothing changes after inventory customization, visual placement confirmation/cancellation, save/reopen and native synthetic export, merchant preselection, and advanced mode. Existing guide tests were updated for direct NPC entry. TestSuite.zip contains 332 modules. No project format changes, Windows, actual NVForever runtime or novice acceptance certification. Focus has returned to creation usability; no new diagnostics or Doctor features.

# 0.9.4-preview.1 — World Builder navigation workflow

Six Linux/Xvfb test modules passed, 62 tests reported (includes overlapping imported fixtures; four new focused tests), no skips, failures or detected callback warnings. Evidence: `ReleaseEvidence/navigation-workflow/`. Verified missing-only generation and undo/redo, read-only diagnostics and exclusions, interior-only guide and Mod Doctor routing, and prior native navigation topology and readiness tests. TestSuite.zip contains 331 modules. No full-suite, Windows, actual NVForever, novice or runtime pathfinding certification. No change to project format.

# 0.9.3-preview.2 — Native deployment safety

Five Linux/Xvfb modules, 44 tests reported, zero skips/failures/recognized callback warnings. See `ReleaseEvidence/deployment-safety/`. New synthetic tests inject an I/O failure during activation and verify that both prior build contents and load-order files are restored, including failed first publication; test disabling, reactivation, save preservation, stale revision detection and unresolved recovery protection. Existing native GUI smoke and MO2 resource regression tests passed. No real-game, Windows, power-loss or novice certification. TestSuite.zip includes 330 modules. No project format changes. Additional Mod Doctor repairs and NVForever v0.9 runtime capability certification remain open.

# 0.9.3-preview.1 — NVForever bridge / Mod Doctor

New static terrain and authored-door reachability checks, explicit undoable missing-ground repair, native build revision and plugin hashes, launch executable fingerprints and matching revision evidence labels. No engine APIs assumed; actual v0.9 support still requires Windows and in-game testing. Existing playtest isolation/ownership retained. No automatic repair of unavailable or explicitly selected materials, no scripted travel analysis, and no automatic runtime certification. Beginner onboarding and room shells are still open from 0.9.2; milestone gates are not certified.

Final Linux/Xvfb regression: 6 modules, 41 reported tests, no failures or recognized callback warnings (`ReleaseEvidence/mod-doctor-final/`). Earlier run: 40 reported tests including overlapping imported fixtures (`ReleaseEvidence/mod-doctor/`). Synthetic game and executable fixtures, not actual NVForever. TestSuite.zip includes 329 test modules. New test module is part of the foundation suite. No full-suite, Windows, novice or NVForever certification.

# Guided NPC authoring — 0.9.2-preview.3

Added project-first draft placement, original Mojave map and indoor chooser, equipped clothing preview with slot replacement, optional generated-role voice assets, and custom dialogue with quest/inventory action support. See README for limits. Native voice archive and placement tested with synthetic records; actual NVForever playback, model rendering, pathfinding, and novice acceptance remain release gates.

# FTT ModTool 0.9.2-preview.2 — 1.0 preparation

**Target:** beginner-friendly standalone creation of original mods for Fallout: New Vegas / NVForever, with NVForever v0.9 as the intended compatibility target. This preview does not claim compatibility with an untested engine build. The existing project format, dependency requirements and authoring studios are retained.

## This foundation preview

- Home → Project safety → Save named checkpoint: save committed project changes, then create a separate verified `.ftt` copy. Open that file as a project to resume from the checkpoint. The copy is not a version-control history or a read-only backup: keep it closed if you want it preserved.
- Home → Project safety → Recover saved session: select a current, previous or archived recovery session and create a new ordinary `.ftt` project. The current project and source recovery are not replaced. Verification checks the decoded project and embedded content, not game runtime behavior. Invalid or unreadable data is rejected; this is not a corrupt-file repair tool.
- Both copy operations use the existing background operation dialog, with cancellation before finalization. Copying a large project requires additional disk space and temporarily holds decoded data in memory. Existing destinations are rejected, even if a file dialog offers overwrite.
- The shared activity monitor rejects new timer requests after shutdown.
- `Run_Release_Check.bat` runs the foundation regression modules in separate processes, with temporary settings, per-module timeouts and JSON/log reports. `Run_Release_Check.bat --suite all` selects all shipped test modules; `--module test_project_store` selects one, `--timeout 120` changes the per-module limit. Any failure, timeout, no-tests result or recognized Tcl callback warning is nonzero. Skips are explicitly reported. This is a developer tool, not required for mod authoring.
- `Run_Performance_Baseline.bat` measures startup, synthetic master indexing, initial/incremental storage, reopen, viewport redraw and archive publishing with small and larger deterministic scenes. `--runs 3` controls repetitions. Logs and timings do not represent real DLC or asset-heavy projects; measure those separately on the target PC.
- Linux equivalents: `xvfb-run -a python release_check.py` and `NVF_SOFTWARE=1 xvfb-run -a python release_baseline.py`.

## Consolidated test distribution

`TestSuite.zip` contains all 318 original modules, with four resource-path adjustments for archive imports. The release runner discovers archived modules, runs each in its own process, and supports `--list`. The performance runner uses the same archive. Tests remain separate internally so shared fixtures and isolation are retained. No game or project changes. A fresh extraction avoids retaining old loose tests; loose tests override archive members for development.

## Release gates (from the unified roadmap)

| Gate | Status / remaining work |
|---|---|
| 0.9.0 Foundation | In progress. Verified copies and reproducible synthetic checks shipped. Real Windows profiling, asset-heavy projects, full regression coverage, broader task lifecycle and registry migration remain open. |
| 0.9.1 Unified workspace | Persistent shared selection/navigation, consistent pickers, contextual creation and Problems panel. |
| 0.9.2 Beginner workflows | Guided setup, bundled runtime, starter projects and no-code onboarding. |
| 0.9.3 Engine bridge / Mod Doctor | Verify the actual NVForever build, deployment/rollback, runtime evidence and useful repairs. |
| 0.9.4 World & navigation | Runtime traversal, NPC pathing and visual fidelity; new worldspace/interior focus. |
| 0.9.5 Gameplay & narrative | Complete visual scripting, actor behavior, quests, dialogue and persistence for benchmark projects. |
| 0.9.6 Distribution | Portable publishing, templates, tutorials, dependency and storage checks. |
| 1.0 Certification | Five reference projects, clean install, actual NVForever v0.9 testing, novice usability and no release blockers. |

## Evidence

`ReleaseEvidence/foundation/` contains the 15-module run before the final small checkpoint UI and monitor test additions. `ReleaseEvidence/final-checkpoint/` contains the focused final rerun of the affected checkpoint, processing and Home modules. These batches overlap and must not be added as a unique test total. `ReleaseEvidence/synthetic-baseline.json` records the earlier synthetic baseline (two runs, Linux/Xvfb, software renderer). No Windows, clean installation, real-game or first-time-user certification was performed. No application installer or engine dependency changes in this preview.

## Scope control

Keep new original content and the selected official-game connections needed for it in scope. Existing third-party mod editing, arbitrary binary editing, exhaustive GECK parity, optional AI expansion, and future games are not 1.0 gates. Do not certify a milestone on implementation or automated tests alone. Use the player home, companion, gameplay/equipment, interactive outpost and mini-DLC projects as acceptance fixtures and tutorials.

## Preview 2 archive verification

All 318 archived modules compile and are discoverable. All 15 foundation modules passed (107 reported tests), and the single-run synthetic performance baseline completed without reported callback errors. Additional targeted run: 58 of 59 tests passed. The pre-existing `test_edit_priority.Audit.test_no_interactive_full_snapshot_or_autosave_calls` failure flags `model_import_ui.py:69` (`open_import` unscoped snapshot); confirmed with the previous build. This packaging-only change does not suppress or repair that failure. Evidence: `ReleaseEvidence/test-archive-verification.zip`. Full suite, Windows and runtime testing remain outstanding.


## Preview 3 — Developer Diagnostics and scoped undo

- Integrated diagnostics window under Help, with per-module progress, cancellation, persistent per-user history, individual logs, and selected-run ZIP export. No manual BAT execution is needed. Test settings are isolated and no open project is passed to the runner. Performance measurement includes UI update time for viewport redraw and has a new comparison schema; earlier benchmarks are not comparable. The complete archive contains 319 modules. The foundation set now includes the edit-priority audit and diagnostic tests.
- Asset import, variant creation/removal, unique placements, and navigation finalization now use multi-location scoped undo journals rather than full-project history snapshots. Existing project format unchanged. Candidate preparation still uses detached copies where required; this is not a claim that all large-project bottlenecks are resolved.
- Evidence: `ReleaseEvidence/preview3.zip` contains the first 15 passing foundation modules, a separately completed rerun of the final two foundation modules, targeted tests, and the three-run synthetic benchmark. The combined foundation invocation was interrupted by the development container's time limit; the final two modules were run separately, both passed. No failures were reported in these final batches. Full archive execution, Windows performance, real-game asset-heavy performance and NVForever runtime certification remain outstanding. Do not treat these results as a completed 0.9.0 exit gate.


## Preview 4 — Named projects and first-time workflows

- Named empty projects, default project saves directory, guided task launcher and empty World Builder state. Eight workflow introductions route to existing task-specific creation tools. Legacy internal root remains for ID compatibility; excluded from publication and normal location selection. New projects use an additional optional local `draft_anchor` field; older projects remain readable in this build, but new projects should not be opened in older builds.
- `test_project_start` adds new-path validation, duplicate prevention, persisted folder selection, named save, exterior-free interior export, subsequent exterior creation, combined archive output, and undo/redo of first exterior. Added to foundation checks. Existing viewport/history/session tests explicitly create real terrain or call named project creation to reflect the new contract. The final six-module batch passed 52 reported tests (includes imported fixture tests). Earlier setup/location-creation/export-selection modules passed 31 tests before the final fixture and guard updates. Evidence in `ReleaseEvidence/preview4.zip`. Batches overlap; not a unique-test total. Full archive execution, Windows, in-game and novice certification remain outstanding.
- Follow-up: deeper guided workflows (including safe entrance creation for independent interiors), template content, further travel/legacy root cleanup, and installer/Windows usability testing.

## Preview 5 — Terrain creation and viewport regressions

- Required exterior base ground selection uses indexed game landscape records, preferring records with resolved texture paths; existing areas remain unchanged. Direct internal creation without a master still supports synthetic fixtures. Texture file availability and appearance in actual game assets require Windows verification.
- Centered transactional dialogs; independent Night preview; decimated paint visibility and brush feedback. New tests added to foundation; toolbar fixture explicitly creates an exterior. 322 archived test modules.
- Evidence: `ReleaseEvidence/preview5.zip` includes earlier viewport tests, post-change terrain creation and viewport tests (6 passed), project start and location creation (25 passed), initial toolbar failures caused by an obsolete empty-project fixture, corrected toolbar tests (4 passed), and archived rerun (6 passed). These batches overlap. Linux/Xvfb synthetic testing only; no full-suite or actual Windows/NVForever certification.


## 0.9.1 Preview 1 — Shared workspace navigation

- Expanded Ctrl+K command search into a project-wide content and command finder with scope filtering, stable routes, and revalidation at activation. Existing location, narrative, gameplay, asset/appearance and record editors remain authoritative. Search is metadata-only with respect to project state; it does not save, duplicate or reformat content. Refresh by reopening Find. Personal library and unmodified game content are still browsed in their existing dedicated tools.
- Added a global Problems button and Build & Publish menu action. The existing project readiness/rehearsal/runtime evidence window now has an application lifetime independent of narrative-panel destruction. Shared editor routes are reused by Home narrative actions, Record Studio relationship actions and Problems. Stale reports are rejected for issue navigation and new runtime evidence using a revision fingerprint; refresh after changes. Project replacement closes old report/search windows. Issues with no known editor target remain manual review items. No automatic repair or new runtime claims.
- Actor and environment project record selectors share multi-word filtering, project-first ordering, source labels and explicit selected/hidden feedback. Actor assignment refuses hidden selections. Broader picker consolidation and inline creation remain open.
- Evidence: `ReleaseEvidence/preview-0.9.1.1.zip`. Six targeted modules passed 42 reported tests (includes imported fixture tests). Two outdated UI fixture expectations were corrected: blank projects no longer have an automatically visible terrain canvas and the asset entry is already named Open Record Studio. All 323 test modules remain archived; new navigation regression module added to foundation. Linux/Xvfb synthetic checks only. Windows, full-suite, runtime and first-time-user certification outstanding; 0.9.0 foundation gate remains open in parallel. Persistent explorer across studios, deeper workflows, unified inspectors and full contextual creation are not complete.


## 0.9.1 preview 2 — Project navigator

- Persistent modeless project navigation, grouped search, favorites, recent navigation, direct relationship links, and contextual task launch. Named project navigation preferences are local and path-scoped; no project format or payload changes. Opening a different project closes stale navigation UI. Related content is a metadata-only subset of project relationships, not a full dependency scan. Existing modal authoring/dirty guards remain in use.
- Targeted Linux/Xvfb regression: 5 modules, 34 reported tests, all passed, no callback warnings. Includes overlapping fixture tests. Evidence: `ReleaseEvidence/preview-0.9.1.2.zip`. Test archive contains 324 modules, including navigator regression checks in the foundation suite. Full suite, Windows, in-game and novice certification remain outstanding.
- Shared inspector consistency, typed inline record creation, deeper guided workflows and the 0.9.1 merchant end-to-end exit gate remain open.


## 0.9.1-preview.3 contextual authoring evidence

- `ReleaseEvidence/contextual-creation/`: 11 modules, 91 assertions/tests reported, all unit-test assertions passed; visual gameplay was flagged for pending Tk resize callbacks. `ReleaseEvidence/contextual-creation-followup/`: after coalescing and canceling graph resize callbacks, all three rerun modules passed (16 tests, overlapping the initial batch), without recognized callback warnings. The new archived contextual creation module has seven tests covering compatible type restriction, unique names, canceled and stale-project creation, NPC inventory/merchant draft retention, environment assignments and native export, quest reward actions, and visual gameplay reward compilation/export.
- Scope: official template duplication and existing versioned creation presets only; no new binary layouts, arbitrary mod imports, or full inline property editing. Creating the record and assigning it are intentionally separate undoable steps. Tests use synthetic game fixtures, Linux/Xvfb and software rendering; no Windows/NVForever runtime or novice certification. The full 0.9.1 exit gate remains open, including full shared inspector parity, complete cross-studio contextual creation, and runtime/usability validation.


## 0.9.2-preview.1 — Resumable beginner guides

- All ten Home tasks now use a modeless, project-scoped guide with explicit content selection, step navigation, direct editor actions, and local resume preferences. New player-home and merchant workflows supplement the original eight. Merchant creation pre-enables the existing merchant role; other content is still authored through the established editors. One guide is open at a time; closing it does not close its associated editor or discard committed project content. No project schema changes. Progress is not an acceptance result, and steps may be visited out of order. More detailed starter templates, installation and novice usability remain open.
- Synthetic regression evidence in `ReleaseEvidence/guided-workflows/`, `ReleaseEvidence/guided-workflows-followup/`, and `ReleaseEvidence/guided-workflows-archive/`. The first final batch passed 49 reported tests across four modules; the follow-up passed 50 across four modules, including the new saved merchant creation case. Test counts overlap and include imported fixtures. An earlier scope-switch test was interrupted because it did not answer an existing project replacement confirmation; the corrected fixture explicitly answers it. No claim of a full suite pass or actual Windows/NVForever verification. The 0.9.0 and 0.9.1 certification gates remain open.

## 0.9.2-preview.2 — Starter templates

- Added three editable interior furnishing layouts, resolving official asset candidates from loaded game records rather than fixed IDs. Empty interiors only; no destructive replacement. Placement offsets are illustrative, not mesh-aware. The user still creates the room shell, entrance and navigation.
- Exposed four editable quest presets through the existing guided quest form and the existing gameplay example library directly through the gameplay guide. No automatic save or runtime execution of quest/gameplay drafts.
- Added `test_starter_templates` to the foundation suite, archived in TestSuite.zip (327 modules). Six archived targeted modules reported 52 passing tests, no skips, no callback warnings; evidence in `ReleaseEvidence/starter-templates/`. Verified interior-only synthetic plugin output, save/reopen and undo/redo, cancellation, invalid asset selection, quest preconditions and gameplay draft saving.
- No project schema changes. Actual game asset fit, Windows GUI behavior, NVForever runtime and first-time-user acceptance remain unverified. Beginner milestone remains open; installer and complete playable starter projects remain to be addressed.

### 0.9.4-preview.6 — Home input and character daily life
- Home/right column no longer treats ancestor FocusIn notifications as scroll requests. Clickable visible controls retain their position; keyboard navigation to fully hidden controls still scrolls into view. Explicit reveal calls retain full-target behavior.
- Optional daily routine presets and friendly, project-first faction membership selection edit the same existing NPC draft. No new project schema, no new diagnostics feature. Daily routines are native packages near the placed actor, not guaranteed pathing or shop-hour enforcement.
- Reduced Character Studio vertical padding for the wrapped toolbar at compact window sizes.
- Final selected checks: NPC creation 6, schedule 11, factions 11, workflows 16, Home Explorer 8, new Home/life workflow 3 (55 reported tests; imported fixtures may overlap). Initial layout assertion reproduced with previous scroll implementation, then corrected; initial explicit-reveal regression corrected before final packaging. Synthetic Linux/Xvfb only; Windows and engine behavior pending.

### 0.9.4-preview.7 — Native plugin type migration
- Allow an owned same-project ESM to ESP transition; archive the old plugin, owned assets, manifest and activation lists, and replace the active plugin in the rollback journal. Keep ESP identity on subsequent native updates. No changes to saves, project format or MO2 compatibility publishing.
- Four new synthetic tests cover NPC creation after ESM publication, sticky ESP identity, failure rollback, destination collision and externally changed old files. 40 selected regression tests passed under Linux/Xvfb. Windows and actual NVForever save compatibility are unverified; start a fresh test game after transition.
