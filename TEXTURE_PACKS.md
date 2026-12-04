# Texture packs and project overrides

## Start here

1. Open a project and load the normal Fallout: New Vegas game Data source.
2. In Project contents, select Globals → Texture Packs.
3. Install ZIP or Install folder. For a 7z/RAR, extract it first; for an installer or optional variants, select the resolved texture folder. Import reads loose DDS files and optional PBR TOML under a single textures root. Non-texture files are not installed. It does not execute an installer.
4. Add installed packs to the current project. Move packs up or down; the bottom pack wins overlaps. Your project always comes after the selected packs when publishing. The left list is reusable across projects.
5. Edit pack textures opens the ordinary texture editor with a searchable list of effective pack textures, preview and source name. Paint texture, Material brush, Import replacement, Export PNG and Reset to source are available for supported paths. Shared game texture categories also include pack paths. Saved edits replace the same game path without modifying the pack. Reset removes the project's edit, revealing the active pack or original game texture again.
6. Build & start test game installs selected packs and the project into the isolated profile. Install / update mod does the same in the normal profile, preserving unrelated mod enabled states and their relative order. The project and selected packs are placed at highest priority. A pack is plugin-free; its ordering is a resource-folder priority, not an ESM dependency.

## Files and portability

- Library: `<regular NVForever home>/ftt-texture-packs`. Packs are copied into this library, not embedded in the project database. Reuse a library entry rather than importing it again. Pack IDs and ordering are saved in the project. Back up the library separately; restore the same pack directories on another machine.
- Builds copy the selected packs into their respective profile `mods` folders. Normal and isolated copies consume separate disk space, but unchanged installed copies are not recopied. Manifests check source and installed file hashes; changed packs must be imported as new entries. Source files and original Data are never overwritten. Project install and new pack copies participate in the rollback journal.
- Removing a pack from the project removes its reference, not the library files or project edits. In isolated profiles unselected previously installed packs are disabled on rebuild; in normal profiles already installed packs remain available and retain their prior enabled state, since other projects may use them. Disable unwanted normal packs in the NVForever launcher.
- The project's export ZIP contains only project records/resources, not full third-party packs. The distribution report and companion instructions list the selected dependencies and order. Install original texture packs separately, and respect redistribution permissions for edited textures too.
- Native NVForever deployment supports these selected packs. For MO2, export the ZIP and manually install the sources with the project at higher resource priority; automatic MO2 deployment of projects with selected packs is blocked.

## Priority and supported files

NVForever's current launcher writes `mod-order.txt` with highest priority first; the game receives explicit `--mod-layer` arguments lowest priority first. ModTool writes the actual list and a compatibility `modlist.txt` mirror. Direct game launches now pass ordered enabled layers, including a mod's nested `Data` directory where present. Do not reorder the project below its packs in the launcher. Starting the engine externally without a launcher or layer arguments can ignore the enabled-folder list.

Loose DDS (up to 128 MiB per file) and PBR TOML under `textures/pbr` are copied; the ordinary global texture editor supports editable non-PBR DDS paths and uses the existing DDS writer. Newer DDS formats may be readable but edits are encoded as supported legacy DXT5; unsupported cubemaps/volume formats and PBR sidecar direct editing are not part of this pass. Mixed mesh/plugin/FOMOD packages are not fully installed. Character-specific generation still uses its existing source pipeline. Live game visual verification is required.

Upstream references: https://wiki.nv-forever.com/mods/mod-support and https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/mod-manager.md
