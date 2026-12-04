# Live terrain-cell paging — preview.94

## What users see

No setup or migration is required beyond opening the project in this build. Custom exteriors containing at least 64 cells automatically use terrain paging. Smaller worlds keep the ordinary dense height grid. World Builder's 3D terrain information displays how many terrain cells are decoded in the cache, and Cell Planner includes a cache summary. **Focus selected cells in 3D** and **Isolate selected cells in 3D** preload a small selection and a one-cell border where it fits the cache. Larger regions continue to load terrain on demand as the viewport, placement and other tools access it. This preserves the previous regional reference-isolation behavior; there is no new edit lock or export filter.

The cache holds a maximum of 128 decoded height cells per paged terrain grid. Unchanged terrain is staged as compact signed integers in a private temporary file that is independent of the mutable `.ftt` database and removed when no snapshot needs it. A 64 × 64 terrain requires roughly 16.8 MB of temporary backing. Initial project opening still reads and validates the entire project. Thereafter, only requested height cells are decoded. When the active world changes, the previous active world's decoded cache is cleared; project opening/recovery also releases validation caches. If temporary backing cannot be created or staged, the application can retain ordinary dense terrain and logs the fallback. No temporary file is required to recover or open a successfully saved project.

## Data safety

The established rectangular height-grid coordinate API is retained through fixed-size row views. Shared cell-edge vertices have exactly one owner, as in preview.93. Mutated height cells are frozen into immutable packed values before eviction or snapshots; these compact edited pages can remain resident until the project is closed. Undo, autosave, manual save and export snapshots share unchanged immutable pages and have independent decoded caches. They cannot overwrite each other's mutable edits. The named project and recovery remain full, transactional, self-contained v3/v4 `.ftt` containers. No FormID or on-disk schema changes were introduced. Earlier preview.93 builds can still read the saved project format. Usual backups are recommended.

Whole-landscape operations (terrain generation, expansion, roads, validation, maps, navigation, complete export) may read or materialize more terrain than a local edit, and the initial staging has an I/O cost. LAND export reads a small neighboring height halo to preserve normals and edges. Full publish/playtest is independent of the active cache or isolated region.

**Scope:** This release implements live selective loading for **height terrain**, not all world data. Ordinary placed references, landscape paint, water, roads, interiors, NPCs, navigation and other project metadata still use their established in-memory models. Terrain edits and snapshots are optimized; object/paint history and memory overhead are not eliminated. LOD is unchanged and outside scope.

## Reproducible benchmark

Run `python paged_terrain_benchmark.py --size 64 --runs 5`. The recorded synthetic terrain-only comparison is in `packaging/evidence/preview94-paged-terrain/benchmark.json`.

| Metric | Dense grid | Paged grid |
|---|---:|---:|
| Initial project storage read | 704.575 ms | 727.783 ms |
| Median terrain snapshot (five runs) | 14.805 ms | 0.849 ms |
| Peak newly traced Python allocations in one snapshot | 33,720,232 bytes | 148,552 bytes |

On the 4,096-cell fixture, selecting an interior cell preloaded nine decoded cells including its neighbors. Moving to a distant region evicted the old cells; returning to an edited cell preserved its value. The cache limit was 128 cells. Timings exclude UI, project validation, game assets and the engine. Tracemalloc measures incremental Python allocations during the isolated snapshot, not total application RSS, disk space or GPU usage. Results depend on the machine and project content.

## Verification

`TestSuite.zip` includes `test_paged_terrain.py` (11 tests). Run `python release_check.py --suite foundation` or extract the suite and run `python -m unittest test_paged_terrain` with the application and tests on the Python path. The final targeted 69-test regression run and broader 163-test run passed under Linux/Xvfb. The latter included the first eight paging tests; later tests add temporary-storage fallback, corruption rejection, background save isolation and named-project baseline checks. The full 64 × 64 synthetic paged export emitted 4,096 LAND records and 4,097 CELL records with edited vertices at opposite ends of the map preserved. A smaller native export matched its dense counterpart byte-for-byte. Evidence and a reproducible full-size test script are in `packaging/evidence/preview94-paged-terrain/`.

No Windows executable or NVForever in-game test was performed. This is a development preview, not a certified release.
