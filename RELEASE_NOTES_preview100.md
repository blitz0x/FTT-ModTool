# FTT ModTool 0.9.6-preview.100 — Development preview

FTT ModTool is a standalone mod-authoring tool for Fallout: New Vegas / NVForever. This preview is not a final 1.0 release or a certification of engine compatibility.

## Optional voice cloning and responsible use

**Voice cloning is completely optional.** The editor, conventional dialogue recording, world creation, playtesting and publishing do not require AI. The local voice engine and model are installed only on request.

Use only reference recordings that you have permission to use for cloning, with the speaker’s explicit consent or other valid authorization. Do not publish, upload, sell or share cloned voices or sounds without all required permissions for the intended use and distribution. Unauthorized distribution can violate copyright, personality/publicity rights, contracts or other laws and is not responsible use. Owning the game or a copy of a recording does not grant those rights. Free mods and private sharing are not automatic exceptions. Disclose AI-generated audio to recipients.

Generated dialogue can be embedded in project files as well as exported mod packages. If you lack permission to distribute it, do not share those files containing the audio. The creator is responsible for obtaining permission; the application's confirmation does not verify rights or constitute legal clearance.

Sound Studio now clearly labels cloning as optional and requests explicit confirmation before voice generation. Builds containing custom dialogue audio also require review, including older recordings that lack source provenance. Ordinary saves remain unaffected.

## World Builder improvements in recent previews

- Larger rectangular exteriors up to 64 × 64 cells, expandable interiors and persistent reference allocation.
- Cell Planner, regional isolation, construction layers, cell-based storage and terrain paging.
- Heightmap import/export, procedural terrain presets and advanced sculpt brushes inside World Builder.
- Faster full-detail terrain sculpting with stable geometry and timing diagnostics.
- Content creation stays within the active project; terrain exaggeration resets when Terrain closes.
- No changes to NVForever's LOD system.

## Before sharing

45 targeted synthetic regression tests passed in preview.100. Build and test the native executable on the target platform, verify game integration, and validate optional AI on supported hardware if you intend to use it. Existing projects do not require a new migration for preview.100. Keep backups. Native binaries are not included in the source build kit.
