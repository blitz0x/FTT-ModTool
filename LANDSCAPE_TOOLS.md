# World Builder terrain generation and heightmaps

In the existing exterior editor, open **Location settings → Heightmaps & generation…** or use **Heightmaps** in the terrain toolbar. This is a contextual tool, not a separate studio. The same world, viewport, layers, project, and undo history remain in use.

## Procedural terrain

Choose Rolling hills, Mountain ranges, Canyon, Plateaus or Flat. Set the seed, minimum and maximum elevations (game units), feature frequency (1–24), detail layers (1–6) and roughness (0–1). The optional arrival pad flattens the initial cell's center; it does not relocate an authored arrival point. The existing generator remains available. Procedural generation is reproducible for the same inputs and dimensions; settings other than the terrain surface are not persisted as new project metadata. Steep generated terrain is smoothed when necessary to fit the LAND height-delta encoding; excessive slopes are rejected if smoothing cannot resolve them.

## Import and export

- Import grayscale images; 16-bit grayscale PNG/TIFF are supported, and other images are converted to 8-bit grayscale. Black maps to minimum elevation and white to maximum. The image is bilinearly resampled to the current vertex dimensions, without resizing the world.
- North is the top of the image by default. Flip north/south if required by the source.
- Export 16-bit grayscale PNG with dimensions `(width cells × 32 + 1) × (height cells × 32 + 1)`. FTT stores the elevation range as `FTT_MinHeight` and `FTT_MaxHeight` text fields, read automatically when selecting an exported image. Very large elevation ranges can lose precision in 16-bit quantization.
- The engine stores height increments of eight game units; imported slopes that exceed LAND's signed byte delta range are rejected. Reduce the height range or smooth the source image.

## Safety and limitations

Replacing terrain is undoable. Ordinary objects, their stored transforms, water, paint, interior content, travel identities, and construction layers remain. Ground-relative elevations may move. The replacement discards saved road definitions and exterior navigation drafts with confirmation; painted road textures remain. Review arrivals, structures, and navigation before publishing. The existing project schema is unchanged. Whole-world generation and image exchange temporarily allocate a dense terrain grid; ordinary editing retains the existing live paging system. No LOD work. Hydraulic erosion, stamps, and rule-based painting are not implemented.

Source execution needs Pillow and NumPy; these are included in the existing native build requirements. For a source setup missing them, use `Install_Image_Support.bat`.

## Exterior creation diagnostics

The creation dialog logs exceptions and shows a useful inline error rather than allowing an uncaught callback. If the world was committed but opening failed, the dialog closes to prevent duplicate creation. Default, 8×8 paged and rectangular creation after reopening passed synthetic UI tests; Preview.96 removes the unrelated New Project redirect that occurred when the active project was unnamed; both Home and World Builder now open the location creation dialog directly. Windows and real NVForever runtime behavior remain unverified.

## Advanced sculpting (preview.96)

Open **Terrain → Advanced…** in World Builder. Choose Erosion (local thermal-style slope relaxation, not a water simulation), Noise (repeatable coordinate-based detail using the world seed), Ramp (heading measured clockwise from north; grade is percent rise), or Terrace (height interval in game units). Ramp uses the elevation and position at the beginning of each stroke. The radius and power controls, brush preview, normal drag workflow, sparse undo and LAND slope limits are shared with the existing brushes. Ground-relative objects may change elevation; review navigation and road patches after sculpting. No new project schema or LOD changes.

## Responsive sculpting (preview.97)

All exterior sculpt brushes retain the original full-resolution height changes, history and LAND limits. During a stroke the 3D editor uses a smaller adaptive render mesh (OpenGL target 48 intervals rather than 128; software target 32 rather than 48). At close zoom the preview still uses the native vertex spacing. The usual render resolution and exact world elevation bounds return on release. Distant terrain or narrow brush changes may temporarily look less detailed.

The sculpt path keeps conservative elevation bounds during the stroke instead of scanning/finalizing all pages after every dab. Cached material weights are reused for unchanged paint and sample grids. Direct paged vertex access avoids repeated row proxies. Paint, export, saving and the underlying terrain resolution are unchanged.

When a sculpt tool is active, the lower-left of the 3D viewport shows the last brush processing time and vertex count, terrain pick time, and (OpenGL only) CPU scene preparation, GL submission, readback/Tk transfer and native present times. The existing header shows the last frame render duration and estimated render capacity, not measured continuous FPS. GL submission and readback timings are wall-clock times, not GPU utilization. Graphics diagnostics also retains the last brush and pick values.

Synthetic Linux benchmark: 1200 × 800 top-down viewport, fitted 4 × 4 and 16 × 16 flat terrains, a small painted patch, Raise radius 8/power 4, median of eight warmed updates. CPU brush + bounds + mesh/material preparation + CPU normals was 131.06 → 5.43 ms (4 × 4) and 193.20 → 8.17 ms (16 × 16). The preview submitted 2,048 terrain triangles rather than 32,768 in these examples; this is a CPU-only microbenchmark, not an end-to-end GPU/frame-rate test. Native Windows runtime and NVForever were not exercised. No project schema or LOD changes.

## Stable sculpt preview (preview.98)

Replaces preview.97's temporary coarse brush preview. Mouse down and release no longer select different terrain sampling resolutions in either World Builder 3D rendering path. At a stationary camera, the normal sampling step is retained even when the elevation bounds change; coverage can expand as needed. Camera movement, zoom, viewport size and world dimensions can still change the view-dependent sampling. The actual height grid and native export resolution remain unchanged.

The OpenGL path caches sampling topology, updates sampled elevations within the brush footprint, reuses texture-layer topology and static UV/index arrays, and uses optional NumPy acceleration for area-weighted normal, color and client-array preparation. Without NumPy it falls back to the original scalar calculations. The existing timing overlay remains available and now indicates stable terrain detail while sculpting. The software viewport also uses stable sampling; it does not receive the OpenGL vectorized preparation speedup.

See the preview.98 evidence directory for synthetic timings and test logs. The full-detail CPU preparation path is slightly slower than preview.97's deliberately coarse stroke path, but much faster than rebuilding preview.97's full-detail mesh. These are CPU-only timings, not end-to-end Windows viewport measurements. No NVForever LOD or project-format changes.

## Height exaggeration (preview.99)

The labeled Height exaggeration control changes the editor camera only. Closing Terrain resets it to 1×. Saved camera states are synchronized when switching exterior tabs or recovering a session; when Terrain is closed, the multiplier is always 1×.
