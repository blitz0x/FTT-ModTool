# Construction layers (preview.92)

Custom exteriors and custom interiors now support independent, saved organizational layers for ordinary placed objects. Use **Layers…** on the exterior toolbar or **Construction layers…** in interior Location settings. The manager is non-modal and location-scoped.

1. Select the objects to organize in the viewport or Placed objects list.
2. Open the layer manager, create a named layer, and choose **Assign selection**.
3. Use **Show / hide** to change viewport visibility, **Lock / unlock** to exclude objects from normal construction selection, and **Select layer objects** to select editable members. Layer membership is shown in the Placed objects list; hidden and locked members are omitted from that list.
4. Rename or remove a layer. Removing a layer returns its members to Unassigned; it never deletes references. Changes can be undone/redone. Refresh from editor updates counts after other editing actions.

Unassigned is the default for objects without a layer. Newly placed objects normally begin there; keep it shown and unlocked when placing new objects, then assign them. Duplication and ordinary array helpers preserve source assignments where they copy the object metadata. Layer visibility does not affect native export, navigation, or game playtest. Layers do not modify FormIDs. Regional isolation and layer visibility combine in the exterior viewport.

Scope: ordinary references in custom interiors and custom exteriors. Original-game location editing, generated entrances, separately managed NPCs, terrain, roads, water, map markers, and navmesh overlays are not layer-managed. Layer locks are normal construction selection safeguards, not project-wide write protection: separate record/travel workflows and other whole-project operations can still modify content. Hidden lights are excluded from the construction viewport lighting preview, and hidden objects may still be considered in snapping and navigation geometry. Layer definitions are location-local. Layer metadata is stored in the project; keep a preview.91 backup for downgrade compatibility.

Validation: five new tests cover layer lifecycle, stable index filtering, per-world and interior save/reload, byte-identical synthetic plugin export, validation and GUI assignment/locking/visibility/undo. A 64-test editor regression run passed 61, failed two existing small-window layout assertions reproduced in preview.91, and skipped one native Windows graphics test. A final 21-test run passed all tests, including the five new tests, core export and Cell Planner. No Windows executable or NVForever runtime test. LOD unchanged.
