# Cell-addressed exterior storage — preview.93

## What changes for users

The project is still a single `.ftt` file. No additional folders, sidecars, manual conversion or per-cell publishing are required. Normal Save, autosave, recovery, checkpoints, project copies and compressed copies use the updated store. Opening a previous `.ftt` file is supported; the next save upgrades its container in the same SQLite transaction as the edit. **Back up your project before opening it in preview.93**: earlier releases reject the new format, and automatic conversion does not create a second backup copy. Legacy JSON input and explicit JSON exports remain supported.

## On-disk representation

Container versions 3 (ordinary) and 4 (compressed assets) replace versions 1 and 2 on successful write. Asset content-addressing and compression behavior are unchanged. Sections are addressed by persistent world slot, field and cell coordinates. The active world's location and all other worlds use identical storage keys, so switching the editor's active exterior does not rewrite terrain or references. Each exterior stores:

- `cell:<slot>:layout`: dimensions, field manifest, paint count.
- `cell:<slot>:h:<x>:<y>`: owned height vertices, 32 × 32 except the final column/row includes the outer edge. Shared vertices are never duplicated.
- `cell:<slot>:p:<x>:<y>`: sparse paint weights, addressed by local row × 33 + column.
- `cell:<slot>:o:<x>:<y>`: placed references in that cell. Their existing slots and all fields are retained.
- `cell:<slot>:order`: existing reference order, independent of which cell owns a reference. Moving between cells does not change order or identity.

Empty paint/reference cells do not require payload rows. Changing terrain or paint rewrites only affected rows and any changed manifest metadata; moving an object across cells updates its old and new cells, removing empty rows. A detached saved baseline lets the writer compare unchanged rows without encoding them. Full reads reconstruct the established JSON-shaped World model and verify required terrain tiles, reference order, manifest and paint counts; malformed payloads are rejected. Migration, section changes, deletion and binary changes commit together or roll back. Existing IDs and complete project publication are unchanged.

## Foundation for selective loading

`project_store.read_cells(path, slot, (x0,y0,x1,y1), kind='project')` loads selected committed exterior cell payloads directly, without reading unrelated terrain or assets. This is a read-only storage primitive, not an editable live region. The result is keyed by `(x,y)` with `heights`, `objects` and `paint`. The owned vertex layout means rendering a complete boundary cell may require its north/east neighbors. Full-editor loads still reconstruct every world, and save snapshots/validation still work with dense in-memory data. Interior data, roads, water, navigation, gameplay, and other metadata retain their current layouts. No LOD changes.

## Performance and verification

Run `python cell_storage_benchmark.py --size 64 --runs 5` to reproduce the new storage benchmark. An unmodified previous `project_store.py` can be passed using `--baseline`. Results in `packaging/evidence/preview93-cell-storage/benchmark.json` compare preview.92 and preview.93 on the same synthetic flat 4,096-cell exterior. The one-vertex median transaction improved from 168.437 ms to 40.811 ms (4.13×); initial file size increased from 12,656,640 to 16,957,440 bytes, and a single name-only save took 7.573 versus 30.246 ms. These are storage-only measurements, not measured application responsiveness, full-save latency or game performance. Individual timings depend on hardware, filesystem, world contents and the exact saved baseline.

All 24 targeted tests passed (10 new and 14 existing); all 145 broader regression tests passed under Linux/Xvfb. Regression evidence covers migration of ordinary/compressed containers and recovery, rollback, same-cell edits, cross-cell movement, object order, terrain/paint borders, expansion, world switching/removal, corruption detection, direct regional reads, and byte-identical synthetic native export after reload. Earlier tests are retained; one synthetic performance fixture now supplies a real cell coordinate and expects a new order record plus the changed cell payload. See evidence logs. No Windows executable or NVForever runtime verification.

## Preview.94 follow-up

Large exterior height grids now use live terrain paging and copy-on-write snapshots while retaining the same v3/v4 on-disk format. See [Terrain paging](TERRAIN_PAGING.md). Object and paint storage are still cell-addressed on disk but fully resident in the editor.
