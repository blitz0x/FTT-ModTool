## Task-focused startup (v0.7.83)

Home offers task-focused workflows: Characters, Assets & records and World Builder. Keep shared project, game data, tool registry and modeless windows intact across workflow switches. Character-only export must not create an unused worldspace. Keep unrelated tools discoverable in menus and command search rather than forcing them into the foreground. Skip rendering the hidden exterior viewport and preserve its camera. Remember workflow choice independently of project data.

# Public interface standards (v0.4.0)

- Keep project data, plugin encoding and rendering independent of UI styling.
- Use `design_ui.py` for theme tokens, shared headings, action definitions and primary button styles. Existing custom canvases and legacy dialogs are migrated incrementally.
- Use verbs for actions, clear task names for workspaces, and include technical terms where useful to experienced modders.
- Prefer inline properties and searchable compatible reference lists. Make advanced information available without making it mandatory.
- Every icon-only control should have a tooltip; provide keyboard equivalents where appropriate. Keep mouse-wheel interaction limited to scrolling or viewport zoom, not incidental value changes.
- Clearly distinguish saved, staged, experimental, invalid and exported states. Never claim a plugin is validated in-game merely because it passed internal checks.
- Keep destructive actions behind existing confirmations, and continue to preserve autosave recovery and source files.
- Use a common command registry for menus, search and navigation. New workspaces should register their actions here.

## Public interface roadmap

Actual sequence: 0.4.1 — exterior visual gallery; 0.4.2 — interior construction usability and independent interior asset gallery. The originally planned home screen and first-run setup are deferred. Keep separate placement context, search, and favorites for interior versus exterior workspaces. Reuse the virtualized gallery instead of creating another thumbnail renderer.


- 0.4.0 — Shared theme, main menu, workspace launcher, command search and contextual hints.
- 0.4.1 — Home screen and project manager, named projects and resume-last-project preference.
- 0.4.2 — First-run setup and automatic discovery.
- 0.4.3 — Unified workspace navigation and lifecycle.
- 0.4.4 — Resizable/collapsible panels and World Explorer.
- 0.4.5 — Context-sensitive properties and tools.
- 0.4.6 — Integrated visual asset browser.
- 0.4.7 — Record Studio usability redesign.
- 0.4.8 — Expanded command palette, shortcuts and context menus.
- 0.4.9 — Unified publishing and validation.
- 0.4.10 — Integrated tutorials and documentation.
- 0.4.11 — Public alpha packaging and usability testing.

## Qt decision

Keep the tested Tk/OpenGL implementation for the present release. PySide6 is not installed in the build environment, and the current scene presentation, mouse bindings, dialog parenting and image objects depend on Tk. A later Qt experiment should create a separate, read-only viewport/workspace prototype backed by the existing core/project modules. Do not replace the current launch path until rendering, input, autosave and plugin export have passed regression and Windows tests. No Qt implementation is included in v0.4.0.

## Interior construction snapping (0.4.4)

Expose grid and edge snap controls above the interior viewport, with independent persistent preferences. Preview the destination footprint without re-rendering the 3D scene on pointer hover. Green indicates edge alignment; blue indicates the candidate/grid placement. Explain that snapping is based on model bounds and does not guarantee collision-free placement. Numeric transforms remain precise.

## Placement previews and transform scrubbing (0.4.5)

Show a transient ghost in both 3D workspaces while placing; never add it to project data or picking geometry. Resolve snapping and rotation through the same candidate calculation used by placement. Keep placement ghosts always enabled with a bounded software fallback; do not expose a Ghost checkbox. Drag transform labels for continuous adjustments; Alt-drag numeric fields without sacrificing direct typing. One undo snapshot per gesture. Shift and Ctrl vary sensitivity. Do not claim collision detection from model bounds.

## Interior transform toolbar and snapping (0.4.6)

Reuse exterior icons, selection highlight and axis colors. Keep tools visible above viewport and allow direct XYZ movement, rotation-axis selection and uniform scale. Snap feedback should show actual committed coordinates, not only a checkbox. Adapt edge attraction to the viewport zoom with a bounded world-unit limit; try grid-rounded candidates when necessary. Keep snapping optional and support Alt bypass. Do not claim collision-free placement.

## Top-down and floor alignment (0.4.7)

- T toggles the 3D camera in both control presets; retain pan/zoom and restore the previous orientation.
- Snap to floor is a one-shot action in the interior Object inspector. Explain success, missing support, unloaded meshes and possible overlaps in the status area. Do not perform expensive overlap work during idle rendering or pointer movement.

## Game Preview (0.4.8)

- Use a perspective fly-through camera separate from the editor orbit camera. Retain typed numerical speed, provide visible movement instructions, and leave the editor view unchanged on return. Distinguish this from actual game execution.
- Optional draggable toolbar offers selection and transforms without cluttering a clean preview. Only committed drag edits enter autosave and undo. Keep continuous redraw limited to active interaction or bounded loading retries.

## Shared editing shortcuts (0.4.9)

Maintain `hotkeys.py` as the canonical scene-tool mapping. Never assign a different tool to the same key in another workspace; unsupported tools stay unavailable. All tooltips and the shared F1 reference derive tool labels from that registry. Number keys 1–4 always select, move, rotate and scale. 5 places where supported. Preserve camera presets, WASD and placement gestures. Do not activate tools while typing or interrupt an unfinished transform. Future editors should reuse the registry rather than inventing another key scheme.

## Shared editor camera movement (0.4.10)

WASD/arrows pan both orthographic scene editors relative to yaw; speed adapts to zoom. Keep movement independent of edit history and text inputs. Stop timers when idle or unfocused, and pause translation during drag edits. GECK wireframe/deselect use Shift+W/Shift+D to reserve unmodified WASD for camera travel. The first-person preview retains independent actor speed.

## Visual lighting (0.4.11)
- Both editors use the same native light preset index, light marker convention, ghost placement and existing universal tool associations. Lighting and Night controls change visualization only; placement commits normal references. Use the saved cell ambient setting for interior illumination.
- Meshless light sources receive a color/radius tile, not a missing-model warning. The viewport shows a colored source marker and selected/ghost radius guide. Game Preview hides those guides unless editing tools are visible.
- Lighting must reuse existing geometry buffers, have a bounded active-light budget, and fall back to existing shading if GLSL cannot initialize. No continuous redraw when idle.

## Cross-platform input (0.4.12)

- Use `hotkeys.shortcut_modified` and `hotkeys.alt_pressed` rather than assuming Tk Mod1 means Alt. Lock flags must not suppress normal shortcuts or snapping. Keep text-input focus protected.

## Game Preview rotation (0.4.13)

- Selecting Rotate defaults to Z (horizontal orientation); allow explicit X/Y selection afterward. Other tool behavior remains unchanged.

## Project-owned custom objects (0.5.0)

- Record Studio has an explicit Add / update in world action. Keep staged standalone changes separate from the active world until the user requests transfer; no surprise propagation to unrelated projects.
- Custom objects are searchable in the existing asset libraries and galleries and under a dedicated Custom objects category. Maintain the same placement tools, preview behavior, transform hotkeys and favorites workflow.
- Updating a definition retains its project-local identity, and catalog/mesh caches refresh when the definition changes. Never remove a definition while placed instances still refer to it. World changes participate in the normal project recovery and history system.
- Build one world plugin with the definitions and references together. Fail with a meaningful message when a dependency cannot be safely resolved.

## Project travel (0.5.1)

Use a project-first searchable location index rather than the complete game CELL list for ordinary travel. Display connection health, prioritize already placed and unlinked interior doors, and edit saved connections from either workspace. Keep draft entrance edits separate from committed world data; show saved endpoints and proposed endpoints in different colors. Provide direct navigation to both endpoints and avoid altering binary record identity when moving a connection.

## Door connections (v0.5.3)

- Project-first door pairing, not coordinate-only entrance creation. Both endpoints remain real placed objects; show destination and link status directly in the scene.
- Graph of reachable and disconnected locations, with click-through to door lists; keep existing legacy creation separate and explicitly label its generated entrance behavior.

## Unified Travel (v0.5.4)

- Single Travel window, project door pairing first; location graph, optional generated exterior doors and optional vanilla entry are tabs. Keep manual arrival settings collapsed until requested.
- Vanilla entry uses searchable named records and explicit coordinate inputs. Warn before creating a CELL override; preserve the original single arrival-pad route and ESP export rules. Existing project data and exporter identities remain unchanged.
- Shared history and close handling must retain or explicitly discard unsaved entrance drafts.

## World entry & exit (v0.5.5)
- A direct sidebar shortcut selects the unified Travel tab. Project terrain map is the primary placement input; numeric values permit precise edits. Arrival-only save never adds a vanilla override. A saved connection places a generated gate on each side; the vanilla source can be an interior or the Mojave persistent world.
- The exported COC cell and marker, preview start and viewport share a single arrival transform. Existing default positions are preserved. Gate marker double-click opens the same Travel tab.


## Landing previews (v0.5.6)

The two endpoint cards display incoming landing positions, not the outgoing door target. Mint dot = exact exported position; mint arrow = player heading; amber bar = door schematic; gray dots = nearby project object centers. Side and facing are independent. The original-game gate preview is schematic only. Saved landings are overlaid in the exterior and interior editors when Doors is enabled.

## Consistency pass (v0.5.13)

- All four scene editors reuse `scene_toolbar.build_toolbar`; shared styling lives in `design_ui.configure_theme`. Wheel events over value controls must not change their values. Preview canvases retain their own zoom gestures.
- Pin commit/cancel actions outside scrollable inspectors. Keep model thumbnails and list rows visible at reduced viewport sizes. Travel instructions describe the current tab, not an unrelated tool.
- Preserve unsaved project-door settings through filtering and confirm before discarding them. Changing the original-game source invalidates the source placement; require a fresh placement instead of reusing coordinates from a different cell.

## Connection-first Travel (v0.6.2)

- One row per saved two-way connection, not one row per endpoint in two duplicate lists. Unconnected doors are explicit available entries. Preserve a selected draft across search/filter changes; replacing an existing link requires explicit confirmation. A small project with one connection should open directly on it.
- Show the receiving location and arrival marker for both ends. Keep the normal actions visible; move advanced automatic offsets and naming to an optional dialog. Use the shared visual asset picker with location and status filters, not raw FormIDs or always-visible technical fields.

## Asset inspectors (v0.6.3)

- Use picker_visual.AssetInspector for record selectors: real 2D textures, real 3D models or metadata-only fallback. Keep source and FormID visible and never invent missing previews. Texture tile previews use the shared asynchronous asset cache, independent of viewport texturing. Keep primary accept/cancel controls outside the preview.
- Native window procedures must not synchronously call Tk; defer repaint requests to the UI event loop.

## Inline terrain palette (v0.6.4)
The Terrain tab shows the actual base texture and visible palette-row thumbnails, plus a larger selected-material tile and optional repeated preview. Painted materials are identified in the list. The same decoder and asynchronous source cache as the visual picker are used; no new file format or paint behavior. Keep paint/erase and removal actions outside the scrolling list, and never present color swatches as actual textures.

## Exterior focus view (v0.6.5)

F11 toggles fullscreen without creating a second workspace. F2 toggles the shared toolbar in fullscreen, with brush controls and an optional expanded set of existing controls. The right-edge drawer must reuse the actual notebook, overlay rather than resize the camera, allow pinning, and stay out of active strokes. Restore normal panel layout and sash positions on exit. Never reparent the native drawable to enter this mode.

## Interior ceiling cutaway (v0.6.6)

Custom and original-game interior editors use a horizontal geometry clip, not object-origin or filename heuristics. Keep Ceiling cutaway, Height, Lower and Raise consistent. Custom interiors use Placement Z as the reference level. Picking must respect the clip, and shared GPU state must be reset after rendering and picking. Never export the clip.

- 0.7.5: Game Assets replaces Record Studio in user-facing navigation. Default browsing must show useful base objects without a search; raw placed references are opt-in through All records (advanced). Keep preview, properties and raw inspection distinct. Saved changes are a separate workflow; explicit transfer/export remains necessary.

- 0.7.6: Character Workshop separates individual NPC appearance exports from explicitly shared race texture replacements. Always show original texture dimensions; only preview pixels may be resized.

- 0.7.7: Named character picker opens the preview-first comparison. Original and edited views share the camera, resource inspector remains a separate tab, and unsupported or incomplete character assembly must be explicitly labeled. Outfit selection is preview-only.

- 0.7.8: Character Workshop defaults to NPC-only appearance resources; shared path edits require an explicit category and confirmation. Keep scope visible even after an edit. Synchronized model cameras pan in screen space; F11 fullscreen and Escape restore the window. Reserve bottom action controls before expanding model views.

- 0.7.9: Keep NPC-only variants, shared resources and preview-only geometry distinct. Never imply preview sliders are exported as skinned NIFs; warn that private race variants may affect race-based conditions and FaceGen.

### Shared World Builder controls (0.9.6-preview.7)

The location strip owns the NPCs drawer for custom and original interiors and exteriors. Original locations do not add a second header toolbar. Travel & connections owns linked doors and original-world connections; the Travel overview offers a contextual Connect current original location action. F11 belongs to the shared workspace shell. Original coordinates are absolute, while custom exterior NPC Z is above terrain.

### Toolbar parity (0.9.6-preview.8)

All four editable location types use the shared view/history, camera/scene and construction controls in `scene_toolbar.py`. Keep labels and relative positions stable at equal viewport widths; context-specific controls may occupy additional rows. Global movement settings are not part of the World Builder toolbar. Keep Help and shortcut reference available from the menu. Stable Undo/Redo labels avoid horizontal jitter. Keep unavailable interior road/night slots disabled; do not imply unsupported editing capabilities. Original Focus arrival resolves the current Travel connection rather than creating a separate entrance workflow.

## Guided quest draft recovery

Publish & playtest is in the upper-right main toolbar; NVForever console is in Help and Find commands. Basic, multi-step and branching quest forms offer Save draft and Resume draft. A draft is a local checkpoint per saved project and wizard type, stored under the settings directory in wizard_drafts. It is not included in project files, archives or mods. Save explicitly before closing; there is no automatic checkpointing. Resuming replaces current fields only after confirmation and starts at setup for ordinary validation. Changed contact or location lists block recovery without deleting the checkpoint. Successful quest creation removes the checkpoint saved or resumed by that editor, provided it has not been replaced externally. NPC, companion, and home drafts are not covered by this implementation.

## Shared visual consistency (0.9.6-preview.46)

Keep common input and action focus borders visible; use the shared palette for tooltip text and chrome. Scrollable inspectors must reveal keyboard-focused controls and preserve native list/text scrolling. Nested inspectors own their wheel events. Bind new content through ScrollPanel.bind_children(), which also refreshes the scroll range. Keep confirmation actions aligned to the right and preserve safe defaults.
