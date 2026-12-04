# Advanced material work areas (preview.71)

Open Asset Studio → Material Painting → Mask. All controls live in the existing dock; the 3D and UV viewports and fixed Apply footer are unchanged.

## Combine regions

1. Draw a polygon, close it with Done / paint, name it and Save.
2. Clear the active polygon (this does not delete saved regions or paint). Draw the primary region and close it, or Recall another saved area.
3. Choose a saved area from the name box and select Add (union), Subtract (remove its coverage), or Intersect (keep shared coverage). Repeat as needed. Remove last combination backs out the last operation.
4. Save the result under a new name and Apply to keep it in the project. Recall restores the complete selection recipe. A combination takes a snapshot of the saved area; changing or deleting that saved area later does not alter the combined recipe.

The primary polygon remains editable with draggable handles. Dashed outlines indicate the primary boundaries of added/subtracted/intersected operands; actual protection shading shows the result, including nested combinations and softened edges. Paint inside / Protect inside changes the primary polygon; Off temporarily disables the entire recipe. Clear resets all active geometry and edge settings but not saved work areas or existing paint.

## Refine the edge

Expand / contract accepts -64 to +64 original texture pixels. Positive grows coverage; negative shrinks it. Feather inward accepts 0–64 pixels and never adds paint beyond the adjusted region. Small narrow areas can disappear when contracted or heavily feathered. Apply edge (or Enter in a field) refreshes the selection; Reset edge restores the hard unadjusted edge. Preview resolution can quantize very small distances on large textures; full-resolution replay and fills use the original pixel distances.

Paint, erase, mirror, fill and material coverage filtering use the same selection recipe. Face and island selection still intersects the work area when Restrict strokes is enabled. Combining face/island selections by union or subtraction is not included yet. Existing UV overlaps still share texels; the mask does not split UVs or repair the mesh. Automatic UV gutter padding on Apply remains a separate export operation.

The recipe is editor-only and no new file is published to NVForever. Older simple polygons remain readable; older builds will not understand the new optional operations and edge settings. Maximum 16 operations per recipe, 64 nested nodes and eight nested levels. No new dependencies. Windows and in-game testing outstanding.
