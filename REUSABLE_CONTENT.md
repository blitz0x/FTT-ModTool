# Reusable content — development preview 0.9.6-preview.11

## Reusable gameplay

1. In Gameplay Studio, save your background script normally. Select the saved script.
2. Click **Save reusable script…**. Review the copied dependency list and follow-up work. Choose a new `.ftt` filename. The source remains unchanged. Your file appears in Project Library under Reusable content.
3. In a named receiving project, open Gameplay Studio and choose **Import reusable content…**. Select the `.ftt` file. Review the actual additions and confirm. Import copies all transferable content in that file (including any dependencies); use Project Library for selective import. The first new background script opens as an editable graph. Save the receiving project to retain changes.

## Reusable locations, characters and other records

Open Project Library, select a different saved project and load its contents. Select the items to reuse. Optionally include connected locations and their resident NPCs. **Save selected content as reusable project…** builds a separate compressed `.ftt` project containing the selection and supported dependencies. Review the actual additions and follow-up notes before choosing a new filename. To use this file in another mod, add it to Project Library and use Review and copy into open project. The transfer is undoable; copies do not stay linked to the source.

## Prefabs

World Builder → Prefabs displays a model-based thumbnail for the selected assembly. Up to 24 available model instances are drawn subject to a total 3,500-face and 12,000-vertex budget. Blue origin markers represent geometry not shown, including asynchronous loading or rendering-budget limits. Red markers indicate unresolved assets. Refresh preview after models load. Dependencies lists each distinct required record and its source and status. Placement is disabled until all references resolve. A differing high-byte index can be remapped only when the source master, local FormID, record type and EDID match uniquely. No name-only substitution.

Existing `.nvfprefab` files remain readable. These are reference-only scenery assemblies; they do not contain NIFs, textures, scripts or project records. Project-owned or unsupported plugin references cannot be safely reused through that format. Use Project Library to transfer a location containing those assets instead. If an older prefab contains project-owned references, its missing dependency is explicitly identified; it cannot be placed by guessing at another project's local IDs.

## Limits and redistribution

- Reusable `.ftt` projects are normal editable projects, not installable mods. Publish the receiving project normally.
- Supported dependency closure is not a universal third-party mod importer. Original-world modifications and project-wide textures/body/material overrides are not automatically copied. Navigation drafts are intentionally regenerated, and links whose other endpoint is missing need reconnecting. Directly copied NPCs without their location need placement. Unsupported custom binary references and conflicting appearance assets fail rather than silently corrupting a copy.
- Official game data is referenced, not included. Use matching FalloutNV/DLC data. Original reference and script item validation checks loaded data; it does not certify all gameplay dependencies or engine execution.
- Recorded voice and LIP bytes, custom record data and eligible model variants may be included; verify redistribution rights yourself. Stale subtitle/speaker recordings remain stale after copying. Do not distribute original game resources or assets you do not have permission to share.
- Repeated imports create independent content and can trigger duplicate gameplay behavior. Review before publishing. An already-used customized appearance token may prevent a repeated import until a separate appearance variant is created.
- Existing files are never overwritten by Save reusable content. No source or destination project format changes. Native builds, live game behavior and actual large-prefab rendering performance still require verification.
