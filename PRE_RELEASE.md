# FTT ModTool 0.9.6-preview.102 — development preview

## World Builder and public source

Open a location, enable **Show NPCs & enemies**, select an actor and open **Patrol route…**. Existing residents and enemy spawns come from the loaded game files. Saving creates a project edit keyed to that placement. Loading or inspecting an original location does not create a project edit.

The public source contains editable tests in `tests/`. FTT-owned code is distributed under GPL-3.0-or-later. Native build instructions are in BUILD_RC.md.

## Optional AI voice cloning — responsible use

Voice cloning is optional, installed only on request. You can build, record dialogue, playtest and publish mods without AI voice support.

Use only reference recordings you have the right to use for voice cloning, and obtain the speaker’s explicit consent or other valid authorization. Owning a recording, game or copy of a sound does not grant permission to clone a voice or redistribute the result.

Do not publish, upload, sell or share cloned voices or sounds unless you have all necessary permissions for that use and distribution, including applicable recording, performance and voice rights. Unauthorized distribution can violate copyright, personality/publicity rights, contracts or other laws and is not responsible use. Free mods and private sharing are not automatic exceptions. Clearly disclose AI-generated audio to recipients.

Generated recordings are embedded in project files and may be included in exported mods. Do not share project files or mod packages containing audio you are not authorized to distribute.

FTT does not verify ownership or consent. The author is responsible for obtaining and retaining permissions. If rights are unclear, omit the audio from anything you distribute. The app’s confirmation is not a license or legal clearance.

Voice generation and mod builds containing custom dialogue audio require explicit confirmation in the editor. These are self-attestations, not automated rights checks. Existing projects do not require migration.

## Recent improvements
- Larger rectangular worlds, expandable interiors, persistent reference allocation, cell-addressed storage, terrain paging, regional editing and construction layers.
- Heightmaps, procedural terrain and advanced sculpt brushes inside World Builder. Stable terrain detail during brush strokes and timing diagnostics.
- Creation actions add content to the current project; Terrain closes at normal height exaggeration.
- LOD unchanged. Windows executable, actual game runtime and optional voice inference require native testing. This is a development preview, not a certified RC.

