# Source layout

Domain packages use explicit Python imports. Launchers, shared core and infrastructure remain at the application root. Existing project data remains readable. Preview.88 adds project-level world allocation metadata; preview.89 permits overflow allocations in legacy worlds; preview.90 adds optional local `size_y` (north/south cell count) while keeping `size` as east/west count; legacy projects default to square terrain. Preview.91 adds optional per-interior `extent` and optional saved interior navigation draft `extent` metadata; legacy data defaults to 8192. User settings paths are unchanged.

## `ftt/actors/`

`actor_placement`, `actor_schema`, `behavior_schema`, `companion_requirements_ui`, `companion_setup`, `companion_wizard_ui`, `daily_routine`, `daily_routine_ui`, `equipment_schema`, `merchant_setup`, `merchant_setup_ui`, `npc_behavior`, `npc_behavior_ui`, `npc_companion`, `npc_creation_wizard`, `npc_design`, `npc_events`, `npc_events_ui`, `npc_factions`, `npc_factions_ui`, `npc_guided_ui`, `npc_inventory`, `npc_inventory_ui`, `npc_life_ui`, `npc_placement`, `npc_placement_proxy`, `npc_record_links`, `npc_record_links_ui`, `npc_role_voice`, `npc_roles`, `npc_roles_ui`, `npc_schedule`, `npc_schedule_ui`, `npc_services`, `npc_services_ui`, `npc_stats`, `npc_stats_ui`, `npc_world_preview`

## `ftt/narrative/`

`custom_quest_items`, `dialogue_branches`, `dialogue_branches_ui`, `dialogue_conditions`, `dialogue_conditions_ui`, `dialogue_graph`, `dialogue_graph_ui`, `dialogue_voice`, `dialogue_voice_ui`, `inherited_voice`, `lip_sync`, `persistent_quests`, `quest_actions`, `quest_actions_ui`, `quest_builder`, `quest_builder_ui`, `quest_item_picker`, `quest_outcomes`, `quest_outcomes_ui`, `quest_rewards`, `quest_rows_ui`, `quest_sequence`, `quest_sequence_ui`, `quest_starters`, `quest_targets`, `sound_studio`, `voice_capture`, `voice_capture_ui`, `voice_eligibility`

## `ftt/gameplay/`

`attachment_graph_ui`, `gameplay_catalog`, `gameplay_dataflow`, `gameplay_debugger`, `gameplay_debugger_ui`, `gameplay_event_ui`, `gameplay_events`, `gameplay_examples`, `gameplay_graph`, `gameplay_studio`, `gameplay_template_options`, `gameplay_template_ui`, `gameplay_timers`, `native_gameplay_calls`, `native_script`, `script_inventory`, `script_record_calls`, `script_reference_picker`, `script_references`, `visual_gameplay`

## `ftt/navigation/`

`auto_exterior_nav`, `auto_interior_nav`, `automatic_navigation`, `interior_nav_brush`, `interior_nav_doors`, `interior_nav_export`, `interior_nav_overlay`, `interior_nav_regions`, `interior_navigation`, `interior_navigation_ui`, `manual_nav`, `native_nav_evidence`, `native_nav_grid`, `native_nav_map`, `native_nav_publish`, `nav_doors`, `nav_finalize`, `nav_geometry`, `nav_paint_stroke`, `navi_export_ui`, `navigation`, `navigation_project`, `navigation_project_ui`, `navigation_ui`, `original_nav_check`

## `ftt/travel/`

`arrival`, `arrival_controls`, `door_network`, `door_network_ui`, `generated_door_edit`, `landing_visual`, `map_markers`, `map_marker_ui`, `original_home_links`, `original_travel`, `travel`, `travel_door_picker`, `travel_endpoints`, `travel_ui`, `vanilla_travel_ui`

## `ftt/characters/`

`body_studio`, `body_studio_ui`, `character_browser`, `character_camera`, `character_exclusion`, `character_material_shader`, `character_package`, `character_preview`, `character_rebuild`, `character_restore`, `character_save`, `character_variants`, `character_workshop`, `character_workshop_ui`, `eyebrow_parts`, `face_paint`, `face_paint_ui`, `facegen_color`, `facegen_preview`, `hair_fit`, `hair_material`, `hair_preview_fit`, `hair_studio`, `hair_studio_ui`, `native_facegen`, `native_facegen_ui`, `outfit_animation_inspection`, `outfit_auto_fit`, `outfit_correction`, `outfit_correction_ui`, `outfit_fit`, `outfit_inspection`, `outfit_inspection_ui`, `shared_bodies`

## `ftt/materials/`

`global_material_paint`, `global_texture_ui`, `global_textures`, `material_brush`, `material_brush_ui`, `material_layers`, `material_paint_tools`, `material_ui`, `paint_ai`, `paint_ai_ui`, `paint_layers`, `paint_preset_ui`, `paint_presets`, `paint_turntable`, `paint_turntable_ui`, `pbr_capabilities`, `pbr_creator`, `pbr_gpu`, `pbr_materials`, `pbr_project_ui`, `remaster_preferences`, `texture_export`, `texture_export_ui`, `texture_import`, `texture_paint`, `texture_paint_ui`, `texture_selector`, `texture_viewport`, `weathering`, `weathering_ui`

## `ftt/records/`

`record_condition_ui`, `record_conditions`, `record_creation`, `record_creation_ui`, `record_defaults`, `record_dependencies`, `record_index_service`, `record_list_ui`, `record_lists`, `record_management_ui`, `record_perks`, `record_properties_ui`, `record_schema`, `record_types`, `record_ui`, `record_usage`

## `ftt/projects/`

`project_asset_contents`, `project_characters`, `project_checkpoint`, `project_content_removal`, `project_door_links`, `project_explorer`, `project_landing_ui`, `project_navigator`, `project_npc_characters`, `project_optimize`, `project_optimize_ui`, `project_readiness`, `project_readiness_ui`, `project_record_ui`, `project_records`, `project_size`, `project_start`, `project_transfer`, `saved_projects`, `saved_projects_ui`, `transfer_dependencies`

## `ftt/construction/`

`advanced_construction`, `assembly_preview`, `assembly_ui`, `construction`, `construction_tools`, `construction_tools_ui`, `housing_templates`, `housing_templates_ui`, `interior_floor`, `interior_snap`, `player_home`, `player_home_ui`, `prefab_ui`, `prefabs`, `room_asset_preview`, `room_kit_snap`, `room_layouts`, `starter_layouts`, `starter_templates_ui`

Tests remain in `TestSuite.zip`; run `python release_check.py --list` or `python release_check.py --suite foundation`. Historical evidence is distributed separately and can be extracted beside the app to recover the original `ReleaseEvidence/` paths.

- `construction_layers.py` / `construction_layers_ui.py`: per-location organizational metadata, construction selection/visibility policies, and non-modal layer manager. See `CONSTRUCTION_LAYERS.md`.

- `cell_storage.py` / `project_store.py`: v3/v4 `.ftt` cell-addressed terrain, sparse paint and ordinary exterior references, transactional migration and direct regional read API. See `CELL_STORAGE.md`.

- `paged_terrain.py` / `paged_terrain_benchmark.py`: fixed-size row-compatible paged terrain adapter, immutable temporary backing, bounded decoded cache, dirty-page freezing and cheap detached snapshots. Used automatically for large exterior height grids; objects and paint remain dense. See `TERRAIN_PAGING.md`.

- `terrain_sculpt.py`: shared local terrain sculpting brushes with bounded LAND deltas, deterministic noise and sparse undo callbacks.
- `terrain_heightmaps.py` / `terrain_heightmaps_ui.py`: World Builder contextual heightmap exchange, deterministic terrain generation, LAND slope validation and undoable height replacement. See `LANDSCAPE_TOOLS.md`.
