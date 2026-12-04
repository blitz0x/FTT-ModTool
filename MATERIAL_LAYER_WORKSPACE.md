# Material painting workspace (preview.70)

The right-hand dock stays visible while switching between brush, material, reflection, inspection and masking properties. Drag its horizontal divider to allocate more height to the layer stack or properties. F10 hides the dock; F11 toggles fullscreen. Apply and Close remain in the footer.

## Layers

The list is top-to-bottom (the topmost visible layer wins). The protected original texture is at the bottom. The active paint mask is labelled Active; selecting another row for its properties does not switch the active brush. Double-click a visible unlocked layer or choose Edit mask to edit it in place, without moving it above other layers. Upper layers are composited over live edits and are retained in the same order at Apply.

- + Paint seals the current mask and starts an empty pass with the current material.
- + Fill seals any current mask, then fills a new active pass with the current material. Face and polygon restrictions are respected; without a restriction it fills the whole texture. Change the material first if needed.
- Show/hide changes both preview and published maps. Lock prevents mask, order and property editing and automatic padding until unlocked; a locked layer may still be shown/hidden or duplicated. Duplicate creates an unlocked copy. Use the arrows to change the order.
- Rename, opacity and Base Color blend are per-layer. Select a row, enter values and use Rename or Set. Material channels, UV scale and rotation for an active layer are in Material properties. Existing brush settings, masks, edge padding, camera controls and in-game comparison are retained.
- Brush strokes are undoable; sealing passes retains bounded undo history. Structural stack operations are not individually undoable before Apply. Applying changes retains project-level undo.

## Saved polygon work areas

On Mask, draw and close a polygon, enter a name and click Save. Recall restores the normalized vertices and Paint inside/Protect inside mode; Delete removes the named work area. Apply saves the editor-only definitions in that texture's material layer document. They are not published as files. Names are per texture, not global. Saving a selection before any material paint currently retains a source-color snapshot in the material entry; the generated file is the original source DDS. Older projects with no saved areas or layer flags open normally; prior builds may not understand these new optional editor-only fields.

## Scope

This is the first modern workspace increment. Editable arbitrary layers, basic fills, visibility/locking, and persistent named polygons are supported. Geometry-aware generators, triplanar projection, multi-polygon Boolean editing, gradients, layer groups/linked masks, and BC7 are not included in this build. Preview overlays above an edited layer are cached at preview resolution; very deep stacks of large materials may require additional performance work. The game still receives baked NVForever-compatible DDS and scalar TOML files, not the editor's layer records.

## Always-visible active material preview (preview.74)

The floating panel in the upper-right of the 3D viewport shows the actual active paint stamp and pattern, material name, current tool, enabled paint channels and brush settings even with the sidebar hidden. Click the map button to cycle the enabled channels. Drag its header to move it out of the way, or double-click to reset its position. The thumbnail is a bounded UV preview, not an additional game texture or a render of the destination material.
