# World building capacity — preview.94

| Capacity | preview.84 | preview.85 | preview.86 |
| --- | ---: | ---: | ---: |
| Square exterior cells per side | 16 | 32 | 64 |
| Exterior cells per worldspace | 256 | 1,024 | 4,096 |
| Ordinary exterior placed references | 4,096 | 32,768 | 32,768 |
| Interiors per exterior group | 32 | 48 | 48 |
| Placed references per interior | 1,024 | 2,048 | 2,048 |
| Reserved worldspace slots per project | 16 | 18 | 18 |

## Cell planner

Open World Builder → Location settings → Worldspace → **Cell planner…**. Choose a custom world in the dropdown. Switch the map between object density, center-sampled terrain elevation, saved navigation draft presence, and configured water cells. Click or drag a rectangular group of cells; double-click to focus a single cell. Search the selected region's placed-reference list and double-click a reference to focus it. **Select all references in area** explicitly replaces the editor selection with ordinary references whose origins fall inside the selected region; transforms and deletion affect that selection as usual. **Focus selected cells in 3D** clears selection and moves the camera to the selected area. The map is not an edit lock or streaming system. Preview.87 adds an explicit render isolation action described below. Generated entrances, separately placed narrative NPCs and export-time generated navigation are not included in its counts. Changes are reconciled on focus or Refresh. If the project changes between selection and activation, the action is blocked until the refreshed selection is reviewed.

## Expand an existing outdoor area

Open World Builder → Location settings → Worldspace. Enter a larger Size, up to 64, and select **Expand terrain (keep edits)**. New land extends north and east, repeating border elevations. Existing terrain geometry, paint, road patches, water, references, arrival transforms and navigation are retained at their original coordinates. Expansion now remaps the sparse paint and saved road patches to the new vertex-grid width, and undo/redo restores all four affected fields. If paint or roads were already shifted by an expansion saved in preview.85, the original intended positions cannot be reconstructed automatically; use an earlier backup if available. Tracked exterior navigation drafts may become stale and require review/regeneration.

## Identity and compatibility

The 400,000-ID world stride is unchanged. All previous preview.84 and preview.85 cell, navmesh and ordinary/generated reference IDs remain stable. The outer ring uses reserved offsets 0x59000–0x5b3ff. The prior world file schema is unchanged; preview.85 cannot open new 64-cell worlds. Existing capacities for reference count, interior size/count and world slot allocation remain unchanged. No LOD changes.

## Verification and limitations

42 targeted tests passed using Linux/Xvfb. Included exhaustive capacity ID uniqueness, preservation of all previous terrain IDs, full 64 × 64 export with 32,768 references, road/paint remapping and undo, integrated cell planner selection and cross-world focus, road editing and multi-world export. Logs: `packaging/evidence/preview86-cell-planner/`. The earlier non-Xvfb run failed four GUI tests because it lacked a display; all passed on rerun. The master used for export tests is synthetic. No Windows executable built or NVForever runtime tested. Square-only terrain, dense grid storage, fixed FormID reservations and 18 monotonic world slots remain. Cell planning does not implement selective streaming or dynamic allocation. Larger terrain increases memory, save and export costs. Keep project backups and validate in NVForever before publishing.

## Regional reference isolation (preview.87)

From the exterior toolbar, open **Cell planner…**, select a rectangle, and click **Isolate selected cells in 3D**. Ordinary references whose origins are outside that rectangle are omitted from scenery rendering, mesh requests, preview light sources, and ordinary reference markers. The on-canvas amber status shows the region and number of reference candidates versus the total. Explicitly selected references remain eligible for rendering, even when moved outside the region or selected from the full placed-object list. Ctrl+A in isolated 3D selects only references inside the chosen rectangle. The regular placed-object list remains complete. Choose **Show all references**, Fit view, or Map to exit isolation; switching worlds also clears it. Ordinary planner focus/selection actions exit isolation.

This is a temporary rendering preference, not an edit lock. Terrain remains editable everywhere, generated entrances and narrative NPCs remain available, and snapping/other operations can still consult the complete world. Large models whose origins are outside the chosen cells may be hidden despite extending into them. Lighting may differ from full-world preview. The project data and plugin exporter are unchanged. All references remain resident in memory; the region filter scans the list on each frame and only reduces downstream rendering work. In a synthetic evenly populated 32,768-reference scene, a single cell out of 64 reduced ordinary render candidates to 512. This is not an FPS measurement.

Verification: 27 targeted Linux/Xvfb tests and 7 OpenGL/material tests passed (`packaging/evidence/preview87-regional-view/`). No Windows executable or NVForever runtime was tested. Dynamic FormID allocation, cell streaming/storage and rectangular worldspaces remain pending. LOD untouched.


## Persistent worldspace allocation (preview.88)

The first 18 world slots retain the existing fixed 400,000-ID ranges, including legacy exported FormIDs. Starting with slot 18 (the nineteenth world), new worldspaces reserve 100-ID pages only for the canonical local record ranges they actually need. The allocator can use 6,116 pages (611,600 IDs) in previously unused tails of the legacy reservations and the remaining gap below `0x700000`. Decimal page alignment preserves existing interior CELL grouping and paired records. Automatic navigation reserves possible NAVM IDs in advance. This is not a claim of unlimited plugin IDs: the shared pool is finite, and page usage depends on the size, contents and edit history of each world. Deletion and undo retain allocated pages, so later worlds cannot inherit those IDs. Existing reuse of deleted local object slots is unchanged.

The allocator is part of the project data (`world_allocations`), independent of the active world, and saved with the normal project and recovery data. Publishing with new reservations requires saving the project first in the desktop UI; API callers should save the updated World after allocating/exporting. If the pool runs out, saving remains possible but publication of new unallocated content is blocked. The allocator never silently renumbers previous pages. Keep a pre-upgrade backup; new saves are not intended to open in earlier builds.

The Cell planner now shows the number of project worldspaces and reserved extended ID pages. The previous fixed per-world limits remain: 64 × 64 cells, 32,768 exterior references, 48 interiors, 2,048 references per interior, and fixed interior dimensions. Rectangular terrain, cell storage/streaming and fully dynamic per-object allocation are not implemented. The old range tails now belong to the extended allocator and must not be reused by future legacy capacity expansions. LOD remains out of scope.

Verification: new tests cover 21-world structural export, 25-world save/reload, stable IDs during expansion, retired slots, reciprocal travel and navigation, quest markers, scripts, NPC schedules, DLC relocation, map markers, environmental assignments, exclusion, exhaustion, and publication save safeguards. Regression evidence is in `packaging/evidence/preview88-world-allocation/`. Windows and NVForever runtime were not tested.


## Persistent reference overflow allocation (preview.89)

| Capacity | preview.88 | preview.89 |
| --- | ---: | ---: |
| Ordinary exterior references per world | 32,768 | 100,000 |
| Interiors per world | 48 | 192 |
| Ordinary references per interior | 2,048 | 4,096 |
| Terrain cells per side | 64 | 64 |
| Worldspaces per project | Shared allocation | Shared allocation |

Overflow references are represented by a virtual world-local ID, mapped to the existing persistent project page table before plugin emission. This includes the first 18 legacy worlds. Newly allocated ordinary references reserve 100-ID pages as needed; overflow generated exterior entrances reserve separate pages only when linked. Page reservations are never recycled on deletion or disconnection. Empty new legacy rooms use previously unused offsets for their cell, marker and navigation identities. Existing preview.88 canonical reference and render-only door identities are unchanged. Formerly extended worlds retain every prior page. The shared pool remains 6,116 pages (611,600 IDs), and is shared with worlds beyond slot 17. A fully populated 100,000-reference legacy exterior requires 673 additional pages. Per-world editor identity bounds still exist to maintain disjoint identities for ordinary scenery, generated entrances and gate previews; capacities are not a guarantee that every world can simultaneously reach every maximum.

Single-world projects with overflow can still export ESP or ESM where allowed; original game routes and multiple exteriors retain the existing ESP restrictions. Generated plugin records and references are relocated together, including reciprocal teleports from unchanged legacy IDs to overflow IDs. Save new allocations before publishing. Existing undo/deletion page-history safeguards and pool-exhaustion checks remain. Local object and room slot reuse after deletion is unchanged. Earlier builds cannot load legacy-world overflow reservations or new slot ranges; retain a pre-upgrade backup. The current world dimensions, interior bounds, dense terrain data and render isolation architecture remain unchanged. LOD is excluded.

Verification: 104 export/allocation tests (13 new overflow tests) and 65 editor tests passed on Linux/Xvfb. Gameplay regression: 63 of 68 passed, with five alternate-start arrival errors reproduced on the unmodified preview.88 build due to missing quest condition records in synthetic test data. The regression artifacts are under `packaging/evidence/preview89-reference-overflow/`. Tested full 100,000-reference export, 192 rooms with 4,096 objects in one room, generated and cross-world doors, high-slot script targets, quest and schedule locations, DLC relocation, save/reload, undo and pool exhaustion. Tests use synthetic masters; no Windows executable build or NVForever runtime verification was performed.


## Rectangular worldspaces (preview.90)

Create a new outdoor area using Advanced terrain and technical options → Size, or open the existing World Builder → Location settings → Worldspace. Enter `12 x 4` (width east/west, height north/south) or `8` for an 8 × 8 square. Both axes accept 1–64 cells. For an existing landscape choose **Expand terrain (keep edits)**, for example `12 x 4` → `12 x 8` or `20 x 4`. Expansion may increase one or both axes and cannot shrink either. Border heights are extended north/east; no existing cell coordinates are translated. Existing sparse paint and road patches are reindexed only when the vertex stride changes. Water, objects, door links and saved navigation are retained. Tracked navigation may need review/regeneration after expansion.

Rectangles store `(32 * height + 1)` rows with `(32 * width + 1)` vertices per row; the exporter emits exactly width × height terrain cells. The Cell Planner, NPC region chooser and 3D viewport use independent axes; the older main 2D map and vanilla travel map retain normalized square display coordinates (distorted aspect, correct position conversion). Project copy/removal and export exclusion account for both axes. `size_y` defaults to the old square size on loading legacy data. Keep a backup because earlier builds do not understand the new field.

The maximum 64 × 64 terrain, finite shared FormID pool and prior reference counts are unchanged. No LOD changes, arbitrary negative coordinates, terrain shrinking, cell streaming or new interior extent controls in this pass.

Verification: 7 rectangular tests, 83 targeted legacy regressions and 57 additional regressions passed with Linux/Xvfb; evidence in `packaging/evidence/preview90-rectangular-worlds/`. Tests use synthetic masters. Windows and NVForever runtime behavior are unverified.

## Expandable interiors (preview.91)

Open a project-created interior in World Builder, select **Location settings**, then **Expand construction area…**. Enter a side length (whole game units, multiple of 128) between the current extent and 262,144. Existing projects default to 8,192. The expansion starts from the existing zero origin and extends the positive X/Y boundaries equally; other interiors are unaffected. It is an editor guide/placement boundary, not terrain creation, and does not generate floors, move objects or change plugin identities. Undo/redo includes the construction extent and existing navigation metadata.

Expanded areas are available to object transforms, placement, snapping, arrays, prefabs, NPC placement, scripted arrivals, door landings, Game Preview and sparse interior navmesh sampling. Existing draft geometry stays unchanged during expansion. Regenerate navigation after adding walkable geometry; the existing navigation face/vertex budgets still apply. Copied layouts may expand to contain their object origins.

The maximum side length is 32× the previous boundary (1,024× the horizontal area). The 4,096 placed-reference cap per interior, elevation range, one CELL per interior and local Game Preview draw distance remain unchanged. Expansion is square and positive-axis only. Older builds cannot safely edit content beyond the old coordinate boundary; retain a pre-upgrade backup. No LOD changes.

Testing: eight new tests passed, including export and save/reload at large coordinates, native navigation, actor placement and GUI history. A broader 157-test run passed 152; the same five arrival-destination tests fail on the unmodified preview.90 due to missing quest-condition fixture records. Windows and NVForever runtime performance remain unverified.

## Preview.93: Cell-addressed storage

Exterior terrain, sparse paint and ordinary references now use stable per-cell disk records within the existing `.ftt` file. Save upgrades the container format transactionally. Existing IDs and capacities are unchanged; full project reads still reconstruct dense in-memory worlds. Retain a backup for older versions. See [Cell storage](CELL_STORAGE.md). Selective live editor loading remains pending; LOD is out of scope.

## Live terrain paging (preview.94)

Large custom exterior height grids automatically use an immutable temporary backing and a bounded decoded-cell cache. The Cell Planner preloads a small region with neighbors, the viewport reads terrain as needed, and dirty cells survive eviction. Terrain history and saves share unchanged immutable pages. Full-project publication and existing IDs are preserved. This is the terrain portion of selective loading: ordinary reference and paint payloads remain fully resident. See [Terrain paging](TERRAIN_PAGING.md). No LOD changes.
