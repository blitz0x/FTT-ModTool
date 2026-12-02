# Visual asset selection audit — 0.9.4-preview.19

## Updated in this pass
- Exterior creation (`location_creation.py`): selected texture swatch and constrained searchable visual chooser. Preview the actual diffuse texture or a 2 × 2 repeat. Preserves existing ground material IDs and selection validation.
- Original landscape editor (`original_landscape_ui.py`): same visual chooser; retains its original base-master restrictions and separate draft commit.
- NPC carried items (`npc_inventory_ui.py`): persistent preview of the highlighted available or carried item.
- Quest, merchant and gameplay item selector (`quest_item_picker.py`): shared item preview; also used by older quest forms when the application can be resolved. Model-less items with an icon display the icon instead.
- Contextual record creation (`contextual_creation.py`): actual template model or texture/icon when supported by the record index. Blank presets are not misrepresented as models.

## Existing visual support verified by source inspection
- Main World Builder libraries (`world_library_ui.py`), asset gallery and scatter palette already have model previews.
- Terrain paint palette (`terrain_palette_ui.py`) already has thumbnails, selected swatch, repeat and inspect actions. Its add/change selectors use the shared inspector. Fixed a pre-existing two-pixel compact-layout clipping failure.
- Original housing layouts, door appearance selectors, guided armor picker, record creation chooser, Character Studio's selected texture/mesh tab, Sound Studio playback and PBR library/editor have dedicated preview mechanisms. Material brush selector shows the selected material thumbnail. Prefab sidebar has an assembly preview.

## Remaining opportunities
- Character Studio's larger outfit-browse dialog: the applied outfit is previewed in Character Studio, but browsing alternatives could show a live equipped model before acceptance.
- Asset-bearing reference pickers: add visual inspection of the selected placed reference where it is not already available, not just location and record metadata.
- Model import texture mapping: preview each source/replacement image alongside the mapping.
- Extend visual support for model-less effects, weather, spells and other records where the game supplies appropriate data. No invented visual for abstract gameplay values.
- Extend project item previews to blank-created records or other custom sources where their actual asset path can be resolved safely. Current project-copy preview uses the available official template with the edited MODL path, not a guarantee of final in-game appearance.

## Design rules
Use the real installed game data, a search field and a preview before commitment. Preserve the actual FormID/record identity internally. Technical IDs remain available for disambiguation. Use bounded asynchronous asset reads and cancel callbacks when windows close. Do not decode the entire game catalog at dialog startup. Missing assets should say so. Keep model, texture, map, audio and abstract metadata controls appropriate to the selected content. No general UI framework rewrite or new dependency.

## Verification
77 reported tests passed in ten modules, including three new visual-selection checks (some inherited test fixtures overlap). Previous compact terrain palette failure reproduced on unmodified preview.18 and passed after padding adjustment. Synthetic Linux/Xvfb verification only; Windows and real NVForever visual fidelity remain unverified.
