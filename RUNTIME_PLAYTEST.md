# NVForever runtime verification protocol

## Prepare a disposable test environment

Use a separate test project and back up your NVForever saves. Test with the same native test home (or optional MO2 profile) and load order throughout a run. Do not use a valuable save for character exclusion or selective location publishing. Character restoration can reset an original actor's inventory; removing a location can invalidate a save inside it.

Build a small repeatable project using the existing World Builder and NPCs & Quests workflows:

1. Create one small exterior and two independent interiors. Add a reachable original-world entrance and link placed doors between the interiors. Include a cross-exterior-storage connection if testing that feature.
2. Place an independent NPC and build a guided quest with a known reward (for example 125 XP and 69 caps), a completion stage and an objective marker. Use the quest's reward controls to confirm the exact amounts.
3. Configure a companion with a recruitment requirement and a merchant with stock and an enabled service. Use existing supported wizard options. They can be separate actors.
4. Optionally add a customized original NPC, a separately customized clone, and a shared body with fitted outfits. Keep the source settings and an initial backed-up save for restoration tests.
5. Save the project. Open **NPCs & Quests → Project readiness…** and run **Rehearse full publish**. Resolve errors before deploying. This rehearsal does not install or run the game.
6. Publish and launch normally. In **NVForever runtime verification**, enter an identifiable test label including the plugin/build, native test home or optional MO2 profile, NVForever version and disposable save identifier. Reuse that exact label for observations of the same build and test environment.
7. Select each case. Follow its procedure, compare the expected result, enter the actual observation (including numeric deltas, error messages, or blocked reasons), choose Pass, Fail, Blocked or Not applicable, then record the result. Never mark a case passed solely because the export rehearsal passed.
8. Save the project or close normally to flush recorded evidence. Refresh checks after committed project edits. A different content revision or ModTool version starts a separate set of not-run cases; historical evidence remains available. Use a new build label if the installed plugin, save, or profile changes. Multi-build scenarios (e.g. character exclusion) should identify each transitional build and save in the observation.

## Evidence and limitations

The runtime checklist is generated from committed project content and export inclusion. A project-wide test also covers generated travel connections. The revision fingerprint represents project content (not the actual installed binary or game data). Build/profile/save labels and runtime observations are supplied by the tester, not independently verified by the tool. Recording a result does not alter game records, launch the game or change installed mods. Historical evidence is stored in the project and copied as plain text from Runtime evidence history.

Previous development observations: the caps payment was reported as 9,850 → 9,919, and Sunny Smiles's armor restoration was reported successful in an ongoing save. These are useful starting points, not new certified results or automatically imported passes. Re-test XP, armor fitting and restoration, companion behavior, merchant stock and services, linked doors, and selective publishing with the actual current build.

### Experimental exterior navigation (0.8.90+)

Use a disposable project and save. Generate mesh in at least two neighboring exterior cells, refine blocked areas, place a connected door and inspect its landing. Enable NAVM export and optionally the separate door-triangle metadata flag. Rehearse export; inspect reported missing/blocked/elevated markers. In game, observe NPC pathing across cell borders and around obstacles; record each segment and repeat after reload. Door traversal is not certified by green markers and requires valid destination navigation; mark the door test blocked if the other side lacks finalized navigation. Record actual observations in Project Readiness. Optional experimental NVGD grids can be included with NAVM export in 0.8.110; NAVI finalization is not implemented. Record grid option state and use a disposable save.

### Experimental interior geometry (0.8.111)
In a disposable project, create two rooms and a ramp. Generate/edit interior navigation, run Native geometry preflight, then enable experimental interior NAVM + NVGD. Verify exact connected regions match the intended path; step gaps are not linked. Publish the full project and inspect the output records. Record actual NPC movement before/after save/reload only in a disposable profile. NAVI and interior door links remain unfinalized, so runtime failure is not evidence of a complete native navigation system.

### 0.8.128 convex and compound collision acceptance (pending runtime)
- Import a textured static convex prop; generate Convex Hull and publish. Verify player collision follows sloped sides and compare to Box.
- Import two disconnected convex props with a clear walkable gap; choose Compound (Mesh Islands). Verify each part collides and the gap is traversable after save/reload.
- Test a planar panel with chosen minimum thickness; inspect orientation and collision.
- Verify physical surface feedback and that unrelated original models are unchanged. Record game build and plugin identity. Internal NIF validation is not game acceptance.
