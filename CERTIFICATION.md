# Development preview certification — 0.9.6-preview.14

This is a development verification plan, not release certification. The synthetic tests use invented records and do not need game files. Actual game certification requires a legally supplied Fallout: New Vegas installation and a supported NVForever build. GECK is not required.

## Automated checks

Open **Help → Developer Diagnostics → Reference workflows** to run the targeted reference suite without using the open project. Foundation checks and Complete suite remain separate choices. Source checkout equivalent:

```
python release_check.py --suite reference
python release_check.py --suite foundation
python release_check.py --suite all
```

Each test module uses a separate process and temporary home/settings folders. Results, skips, timeouts, missing tests and Tk callback warnings are retained. Skips and warnings do not qualify as a passing module. Save the diagnostic report ZIP for each target OS; do not substitute a source check for native-package testing.

| Reference workflow | Synthetic automated coverage | Required in-game acceptance |
|---|---|---|
| Player home | Original-world home wizard, reciprocal doors, raised-floor detection, native export (`test_player_home_original`, `test_interior_floor_coverage`) | Build and furnish in Mojave; generate and inspect navmesh, discover marker, enter and return with a follower, save/reload. |
| Companion | Recruitment, role records, packages, voice publishing (`test_npc_companion`, `test_dialogue_voice`) | Customize, recruit, follow, fight, wait, dismiss, return to routine, verify equipment and recorded speech after reload. |
| Gameplay/equipment | Typed record references, script compilation, saved gameplay examples (`test_record_equipment`, `test_gameplay_examples`) | Create equipment or consumable, add loot/recipe, demonstrate one-time reward and repeating event; record actual quantities. |
| Interactive outpost | Merchant hours and services, quest sequence/alternate endings (`test_merchant_setup`, `test_quest_sequence`, `test_quest_outcomes`) | Build connected spaces, merchant stock/hours, encounter, branching quest; verify success/failure paths, rewards, NPC navigation and persistence. |
| Mini-DLC | Multiple worlds, doors, combined companion/merchant/script project save and portable ZIP integrity (`test_multiworld`, `test_preview_certification`, `test_portable_release`) | Create full multi-location story project with assets; distribute ZIP, install in disposable profile without editor/Python, traverse, save/reload, verify uninstall in disposable profile. |

The integrated synthetic test creates two exteriors and one interior, two reciprocal door pairs, a companion, a merchant and a once-only reward script; it reloads the saved .ftt and inspects the exported plugin and ZIP hashes. It is not an engine simulation or a substitute for the five actual projects. Synthetic fixture masters must not be installed in a real game.

## Runtime run sheet

For each reference project record: ModTool version and source revision, NVForever engine build and executable hash, plugin and archive SHA-256, OS, graphics mode, load order, disposable save label, exact scenario steps, expected and observed results, outcome (Pass/Fail/Blocked/Not applicable), tester and date. Use the existing Mod Doctor/Project readiness runtime verification interface for project-dependent scenarios. Preserve separate build labels for changed plugins or profiles. Do not count an export rehearsal as runtime success.

## Before declaring an RC

- Run Complete suite in both target environments; triage all non-passing modules. Separate window-manager limitations from real interaction defects using reproducible steps. A suite with unexplained skips, timeouts or callback warnings is not certified.
- Build both native packages from the same source. Test clean startup without a Python install, game setup, safe rendering and normal GPU rendering, dialogs, input, fullscreen, scaling and a large project. Review redistribution rights and notices.
- Execute all five in-game reference workflows on the exact supported NVForever revision; address P0 failures and document supported limitations. Confirm new users can complete creation and playtest without coaching. Do not assume that navigation warnings prove engine behavior.
- Keep development versions as preview builds. Only select RC numbering when ready for release certification and review the resulting native artifacts before manual publication.
