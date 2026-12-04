## Preview.65 workspace

Material Paint opens maximized. F11 switches fullscreen on/off; F10 hides or restores the right tool column. The Apply material paint and Close buttons are always outside the workspace. Choose Brush, Material, Reflect or Mask on the tool column; the column alone scrolls on smaller screens. Drag the divider between the 3D model and UV view to redistribute the working space.

The Reflect tab starts with an actual preview point light. Enable/disable it or change X, Y, Z and Power to inspect reflection highlights from different positions. Coordinates are offsets from the model center in units of its largest dimension. The preview shader calculates diffuse illumination and GGX specular highlights with distance attenuation; the light stays fixed in model space as the camera orbits. A marker is visible when the source is in the viewport. The light does not add a game-world light or alter exported material settings. Native NVForever diagnostics remain the authoritative runtime comparison.

# Reflection Studio

Open **Asset Studio → Material Painting / Reflections**. Select a diffuse texture and use the Reflection Studio panel inside Material Painting.

## Painting reflections

Choose a reflection brush (Polished metal, Brushed steel, Rusted metal, Glossy paint, Weathered paint, Rubber, Polish only, Dull only, Expose metal or Suppress metallic). These are locally generated starting points, not sampled material values from a third-party pack. No personal material library is needed. Reflection presets start with only Roughness and/or Metallic enabled. They do not paint Base Color, AO, Normal or Height unless the user deliberately selects an available channel. Existing brush opacity, hardness, UV selection, polygon work area, fill/erase, mirror and editable layer operations remain available. Block compression and mip filtering can soften fine boundaries in exported textures; the authoring coverage itself is clipped to the polygon.

The three sliders are whole-texture settings, not brush properties:

- Roughness ×: multiplies the stored perceptual roughness, 0–2.
- Non-metal reflectance: 0–1; NVForever's dielectric F0 is `0.16 * reflectance^2`.
- Metal brightness ×: gain 1–40, capped by the brightest linear base-color channel in NVForever.

Reset restores the settings from the last Apply/open. Paint a material map before saving settings on a texture that has no PBR maps. Apply saves the edited material maps and scalar file to the project; the editor's lighting/view choices are not shipped. On an existing material, a scalar-only edit preserves the exact baked DDS bytes and existing editable layers. Whole-texture sliders are independent of the polygon selection; use the presets for local reflection edits.

## Preview and diagnosis

Choose Studio, Mojave daylight, Interior, Neutral, Sunset or Night. The asset preview uses a synthetic directional environment, display-space diffuse lighting and the documented material scalars. It is not a capture of the game's reflection cube, and cannot reproduce its dynamic environment, lighting, exposure, geometry or rendering settings exactly.

Choose Final material, Environment reflection (synthetic mirror), Material reflection (synthetic specular contribution), Roughness, Metallic, Occlusion, Normal, PBR coverage or Before active pass. The latter compares the active coverage with the previous material passes, keeping the current scalar settings. The 3D diagnostic modes require OpenGL. The UV map still displays base color or the coverage mask. Beginning another stroke exits Before active pass automatically.

Use **In-game views… → Build & inspect** to open an isolated NVForever build using its native `NVF_PBR_VIEW` setting. Native views include reflection, authored, roughness, metallic, occlusion, normal and height. In-game reflection shows the engine's mirror environment; the ModTool view is only a guide. Enable Authored materials and Reflections on authored materials in the game where appropriate. These diagnostics are separate from the normal Playtest / Launcher interface. Native executable support depends on the installed engine version. Save/Apply the painting draft before building.

## FNV PBR by spooknik

Dataset: https://huggingface.co/datasets/spooknik/fnv-pbr
Engine format: https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/pbr-materials.md

The dataset contains separate upscaled diffuse/normal, authored ORM/TOML and optional parallax packs. Import local ZIPs or extracted folders via Home → Globals → Texture Packs. Choose either the full or light edition, not both. In the project source list (low to high priority): upscaled textures, PBR maps, optional parallax packs, then the project overrides automatically. Parallax packs intentionally override the matching scalar files. The pack viewer discovers diffuse targets from ORM/height filenames; the diffuse must exist in the selected packs or game data. Existing editable layer histories keep their saved source snapshots, rather than silently changing when a texture pack changes.

NVForever's authored path is `textures/pbr/<diffuse-relative-stem>_orm.dds` (R occlusion, G roughness, B metallic; linear), optional `_n.dds`, `_p.dds` height and `.toml`. The dataset uses BC7 ORM and BC4 height, while ModTool's existing DDS encoder writes compatible BC1 ORM and BC4 height with full mip chains. A scalar-only edit preserves the source map format. The existing encoder's BC1 quantization can reduce detail in repainted ORM channels compared with BC7. No third-party data has been bundled or downloaded. The real full/light archives have not been tested in this environment; tests use locally generated maps and split packs with the documented structure. Disk space is needed for the original archive, the imported library copy and installed profile copies.

The dataset card requests credit to **spooknik (FNV PBR)** and prohibits selling the resource. Include that credit and comply with its LICENSE.md if distributing work derived from it; do not redistribute the dataset without observing its terms. The code change includes no dataset textures. Unchanged source packs are not bundled wholesale with project exports. If a source pack material is edited, the project's saved authored set and editable layer base may contain source map data for that edited texture, so the same attribution requirements still apply.


Preview.68: See [Mesh & UV diagnostics](MESH_UV_DIAGNOSTICS.md) for the native comparison workflow and corrected new-material metal gain.
