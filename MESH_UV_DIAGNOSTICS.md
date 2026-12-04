# Mesh & UV diagnostics (preview.68)

Use **Asset Studio > Material Painting > Reflect > Mesh & UV diagnostics**. This is a static-asset workflow, not an automatic NIF repair utility.

## Engine conventions

The NVForever NIF and authored-material specifications and desktop mesh-building implementation are the reference:

- https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/nif.md
- https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/pbr-materials.md

The first UV set is used as stored; U and V repeat. Do not flip UV V or rewrite the mesh to compensate for a preview discrepancy. NIF names its +U direction `bitangent` and +V direction `tangent`; NVForever accounts for these conventions and its -V bitangent and DirectX-style normal maps. The material preview now interpolates stored vertex normals and uses the stored tangent frame on valid static ranges. Invalid/missing frames use an approximate derived frame. Two-channel DDS normals reconstruct positive Z. New material defaults use the native 12x metallic gain; existing explicit material values are retained.

## Compare the actual game

1. Pick the texture on the model. Select **UV checker**. Look for discontinuities, stretching, tiling and inconsistent checker density. Red marks the first U column; blue marks the first V row. **Inspect selected texture UVs** reports approximate overlap, winding, degeneracy and texel density for this mesh. The red overlap overlay is an estimate; mirroring/overlap may be intentional.
2. **Test UV checker in game** publishes a temporary checker material for that resolved DDS path to its own isolated diagnostic profile. Compare the same model in NVForever; the checker is lit in game, so compare pattern placement rather than brightness.
3. **Test uniform chrome in game** temporarily replaces the color, ORM, normal and height material with uniform values and disables parallax. If boundaries remain, inspect vertex normals, mesh geometry and the renderer; if they vanish, inspect authored channels. This does not prove a single cause.
4. Apply desired material edits and choose **Compare current material in game**. Launch once with stored tangents and once with generated tangents, from the same camera and lighting. The comparison uses NVForever's documented `NVF_STORED_TANGENTS` environment variable, so a supporting engine version is required. It is not written into your project or regular profile. This test is most useful with a non-flat normal map.

Diagnostic views inside the editor do not alter the saved material; starting a brush stroke exits the checker/chrome/normal/tangent view. Native test resources are generated on a detached project copy, not applied to your working project. The usual project save and export-selection workflow still applies; include the target asset in the test export. Any other object referencing the same target texture may also show the diagnostic material. The diagnostic profile is separate from the normal isolated playtest and normal installation; use a consistent location and lighting.

## Padding

**Pad active material pass** adds 2, 4, 8 or 16 pixels of coverage to unused UV gutters adjacent to the current pass, without entering occupied UV texels on the loaded mesh. It is an explicit, undoable edit and may extend outside a polygon into unused space. Shared textures on other meshes can use these texels, so inspect before applying. This is coverage padding, not a global texture-atlas analysis or a full mip-by-mip dilation algorithm.

## Limits

The preview remains an approximation, especially missing-frame tangent generation, environment lighting, mip filtering, and parallax. The broader existing NIF transform convention has not been changed in this release; it requires a coordinated importer/exporter and character regression audit. No source NIF, UV layout, normals or tangents are rewritten. Static source frames are not an animation/skinning solution. No live NVForever render of the user's truck or comparison with its original NIF was available during automated testing. The isolated native comparison is the authority for visual results.

## Rebuild existing painted edges (preview.69)

Open Material Painting for the affected texture, select the **Material** tab, then **Repair saved painted edges & apply…**. This replays the saved layer stack, extends paint into empty UV gutters, and regenerates published DDS textures and mip chains. It cannot repair missing paint on occupied faces; it does not change the UV coordinates, mesh normals, or tangent data. Rebuild and test normally after saving. **Protect painted edges on Apply** is enabled by default for subsequent painting; turn it off for shared texture atlases where another mesh may use the apparent empty space. The separate repair command is needed for already-saved materials with no new strokes. The project can undo the resulting material edit. A four-pixel gutter is not guaranteed to prevent bleeding at all mip levels, particularly when maps have different resolutions. Existing flattened materials without editable layers cannot be reconstructed.

The current-material native comparison now accepts clean saved layer stacks. Compare the same location and camera if reflections still differ; the edge repair does not establish whether the engine, material channels or mesh geometry causes the reflection discontinuities.
