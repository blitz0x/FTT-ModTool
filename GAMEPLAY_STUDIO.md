# 0.9.5-preview.10 — Visual gameplay debugger

- Gameplay Studio → Events & actions → Debug… opens a read-only draft inspection window, also accessible through Diagnostics & playtest and attached NPC/object event graphs. The existing compiler or source validator checks the unsaved draft. Invalid drafts cannot run the walkthrough. Native source validation is not engine compilation.
- The walkthrough assumes one eligible trigger invocation, follows existing graph control-flow edges, stops at every decision, and lets the user explicitly choose True or False. Step, Run to decision and Restart never execute game commands or simulate variable, inventory, timer or quest state. The graph follows the current node, highlights visited connections, offers Fit and independent pan/zoom, and logs selected branches. Locate returns to a chosen source node in the authoring graph.
- Static findings identify unreachable nodes, empty action sets, potentially per-pass repeating side effects, recurring teleportation, and edits to managed trigger state. Amber node borders/markers surface warnings in the main graph. Conditions may intentionally limit repetition; warnings are advisory and not proof of a bug. The full compiler validation remains the authority for export eligibility. No project data or save format changes, no new dependencies, no automatic source changes.
- Verification: 72 selected tests and 109 subtests passed under Linux/Xvfb, including read-only draft and attached event walkthroughs, nested branch routing, invalid drafts, warnings and template regression. Inspected 1180×760 and 840×690 layouts. Live runtime state, breakpoints, log tracing, Windows high-DPI and NVForever execution remain unverified/not implemented. See ReleaseEvidence/visual-gameplay-debugger/tests.log.

# 0.9.5-preview.9 — Visual gameplay template library

- Gameplay Studio → Templates… opens a searchable gallery of 19 templates, categorized with accent colors, recurrence and compiler-backend labels. Select a card to see its description, editable numeric settings, structured behavior preview, generated source and default test instructions. Cards adapt to window width, and the graph scrolls rather than shrinking its labels. The preview collapses structural Else/EndIf nodes but retains branch edges; it does not execute the script or simulate data wires.
- Three new mechanics: Caps for experience (one-time threshold and matching deduction), Periodic travel stipend (repeating gameplay timer), Combat recovery bonus (out-of-combat state, rearms on observed combat; initial out-of-combat state also qualifies). The latter two deliberately repeat. The timer uses experimental NVForever source compilation. Older templates remain available with configurable quantities, thresholds, timing and landing offsets where appropriate.
- Numeric input is bounded and cannot insert source text. Load editable graph uses the existing validated draft path and reference picker, and never commits the project until Save to project. Cancel preserves the project. Templates are built-in presets; authoring/saving custom template definitions is not implemented. No new dependencies or project schema changes.
- Verification: 80 selected regression tests and 133 subtests passed under Linux/Xvfb, including all 19 default and customized templates, branch edges, matching cap spending, timer recurrence, draft saving and cancellation protections. Inspected standard and minimum-size Linux layouts. Windows high-DPI and actual NVForever gameplay remain unverified. See ReleaseEvidence/visual-gameplay-templates/tests.log.

# 0.8.187 — Scripted player travel

- Two visual nodes: Move player to destination (XYZ offsets in world game units), Move player to reference origin (no offsets). Both compile ordinary player-prefixed `MoveTo` (0x109E) with symbolic destination SCRO and optional floating-point offsets. The engine supports crossing cells with this call; source evidence: https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/functions/refs.rs and https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/functions/mod.rs ; bytecode: https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/scripts.md §2.4.
- Use Browse to choose a stationary project reference or eligible persistent official reference; existing reference protection, master remapping, and persistence apply. Actors, containers and unsupported reference categories are excluded. Choose a safe landing point, preferably a marker, and test on a disposable save. The editor does not check collision clearance or automatically place a new landing marker. Zero offsets may place the player inside a solid object. The offset form defaults to Z=32. Background scripts and attached event graphs both support the nodes; do not use repeated teleportation unless intentional. Extended-source script declarations cannot be mixed with travel nodes in this version.
- Examples library: 15 editable examples, including Alternate starting location (once per save) and Level-gated travel (once upon level 5, or immediately if already eligible). Neither modifies intro quests or performs character initialization. Test on an isolated disposable save and disable other examples. Actual engine behavior remains unverified.
- No new dependencies or project schema fields; new commands require 0.8.187 or newer. The 75-entry function catalogue includes Player.MoveTo. Linux/Xvfb regression: 79 tests and 87 subtests passed, including byte-level checks, exports, attachment and original destination support, graph recognition, picker, invalid destinations, and persistence. Native Windows and actual in-game testing outstanding. AI packages, perks/effects and runtime debugging remain pending.

# 0.8.186 — Targeted actor attributes and behavior

- Gameplay Studio adds 12 visual node forms covering 11 native functions: target actor base/current/permanent stat comparisons, set/modify/force/damage/restore stats, alive/dead and restraint conditions, restrain/release. Actor-specific nodes default to the project NPC picker and filter original targets to compatible persistent NPC/creature references. They work in standard background scripts and attached events. The 74-entry authoring catalogue records engine implementation separately from playtest evidence.
- Actor attributes use the observed enum codes from NVForever's `crates/fnv-script/data/encodings.json`, encoded as bare little-endian u16 arguments. Numeric values are explicit finite literals, encoded using integer or floating-point value tokens. This implementation does not inject private extender bytecode. Actor-specific commands require a selected placed target; original records are not overridden. Existing master and reference validation is retained.
- Gameplay → Events & actions → Examples now contains 13 editable examples. New: Field medic (check living actor health points, restore existing damage), Companion training (conditional permanent Guns modifier), Free a restrained actor (clear restraint flag if set). Each requests an actual placed actor, creates an unsaved draft, and explains its expected test. The examples are one-time checks at activation; if the condition is false at activation, they do not wait for it to become true later. Test on disposable saves. Healing is not resurrection, restraint is not an AI package system, and stat modifiers persist in the save.
- No new dependencies or project schema fields. Existing standard/extended-source scripts retain their separate paths. The new targeted actor operations are standard compiled bytecode only, not extended-source scripts. Actor-value choices intentionally include only the observed subset, not every possible attribute. Existing restrictions on original and project reference eligibility apply. Full AI package manipulation, teleportation and runtime debugger remain pending.
- Engine evidence: https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/functions/mod.rs ; https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/functions/actor.rs ; https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-script/data/encodings.json ; https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/scripts.md
- Linux/Xvfb regression run: 96 tests and 93 subtests passed. Includes bytecode inspection, reference compatibility, original FormID preservation, NPC persistence, attachment exports, save/reopen, example compilation, and target picker interaction. Native Windows and actual NVForever execution of the new functions remain unverified.

# 0.8.185 — Gameplay examples and actor inventory
- **Gameplay → Events & actions → Examples…** (also in Scripts) opens an example browser with ten editable templates, explanations, source previews, and suggested in-game tests. Loading creates a new, unsaved draft, never adds a script automatically; it respects unsaved-draft confirmation and validates against the current project. The previous NVF probes are still available under Scripts → Test probes….
- Examples: Starting allowance, Savings milestone, Level milestone, Combat initiation bonus, Delayed delivery, Conditional starting bonus, Strength-based reward, Travel allowance, Emergency recovery, Supply a companion. All are optional; use a disposable save and exclude other example scripts when testing. The companion example requests a real placed actor rather than hardcoding an original reference. The timed recovery example uses a recurring 30-second native clock and restores health only when below 35%. Actual timing and native mutation are not yet verified in-game.
- New nodes: Give target actor an item, Remove target actor item, If target actor has items. These use ordinary reference-prefixed AddItem (0x1002), RemoveItem (0x1052), GetItemCount (0x102F) bytecode and symbolic item/actor references. The target browser defaults to project NPCs for these operations and filters by compatible actor type. Original persistent NPCs are available when official game data is connected. Notes do not count with GetItemCount. Giving equipment may cause NVForever to review the actor's equipped gear. Existing reference/official-master safeguards remain intact. These nodes are not native extender-only functions.
- Targeted actor inventory requires standard scripts, not extended-source declarations. Existing actor reference limitations apply. No new project schema fields or dependencies. Projects using the new nodes require 0.8.185 or newer. Engine evidence: https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/functions/items.rs
- Linux/Xvfb regression testing: 74 tests and 83 subtests passed in the broad batch. Native Windows and in-game execution of the new examples remain unverified.

# 0.8.181 — Native reference manipulation

- Attached NPC and activator event graphs now support Enable, Disable, SetScale, SetPos and SetAngle. They target the instance executing the event, not all copies of the base. Scale is absolute (0.1–10), position is an absolute coordinate in game units (±10,000,000), and angles are absolute degrees (±360). Disable can prevent further events; do not rely on the disabled object's own event to re-enable it.
- Conditions can test an attached reference's scale, position, angle, disabled state and loaded 3D state. Explicit Player.GetScale, Player.GetPos, Player.GetAngle, Player.GetDisabled and Player.HasLoaded3D are also available in ordinary script expressions. The function catalogue marks attachment-only calls and does not offer insertion of those examples into background scripts. Implicit reference operations are rejected outside attached event scripts. All use the standard bytecode path; no extender source marker is required.
- Acceptance test: on a disposable project/save, place a script-free custom ACTI. In Gameplay → Script attachments → Object event attachments → OnActivate → Edit node graph, add If attached reference scale matches (< 1.5). Connect Set attached reference scale (2) to True and Set attached reference scale (1) to False. Apply event, save to project, publish and activate twice. Expect the activated object to alternate between double and original size (including collision if supported by the running engine). This test has not been executed in NVForever yet.
- 124 tests and 86 subtests passed under Linux/Xvfb, including bytecode payloads, reference scope and argument validation, node creation, persistence, ACTI/SCRI linking and existing quest/graph regressions. No new dependencies or new project fields; scripts containing these new actions/expressions require 0.8.181 or newer. Native Windows and in-game behavior remain unverified. Cross-object target selection, door/container attachments, and full extender registry import remain pending.
- Engine evidence: https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/functions/mod.rs ; https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/functions/refs.rs ; https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/functions/objects.rs ; https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/scripts.md ; https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-script/data/encodings.json

# 0.8.180 — Native object interactions and attached-event node graphs

- Gameplay → Script attachments now lists independent project NPCs and script-free, project-owned custom activators. Create an eligible activator by duplicating an ACTI record in Game records and using Add to world; place it using World Builder. Original records, variants, inherited nonzero SCRI, doors and containers are deliberately excluded. Each placed instance of the same custom base uses the same script. No original game data is changed.
- Select the attachment, select an event, and use Edit node graph. The same graph canvas supports node insertion, conditional branches, execution wiring, inline parameter editing and generated source preview. Apply event, then Save to project. NPC events continue to use the existing object-script compiler. The list editor is retained as an alternative. The attached-event subset does not yet support local variable declarations, extended-source functions or saved custom node layouts; graph structure comes from the saved action source.
- Custom activators support OnActivate (any activator, replaces native default action), OnLoad and GameMode. These are real event blocks, not background quests. OnActivate runs each time the object is activated; there is no automatic one-time guard. Script conditions or quest-state checks can limit repeated effects. The standard SCPT/ACTI SCRI linking path preserves master dependencies and refuses to replace inherited scripts. Object script metadata is stored in the optional narrative.object_events collection; use 0.8.180 or newer to preserve it during export. Clearing all attached events removes the script; detach scripts before removing the associated object or exterior.
- Acceptance test: use a disposable project/save, exclude earlier reward scripts, select a script-free custom activator, choose OnActivate, add Give player an item (Caps001, quantity 283), Apply event, Save to project, publish. Activate the placed object; expect +283 caps on each activation, none merely for loading (unless you also authored a load event). Engine execution remains unverified.
- Regression batches: 61 tests and 32 subtests, then 78 tests and 27 subtests passed under Linux/Xvfb. Includes object bytecode/linking, multi-world and DLC dependency tests, attachment graph editing, draft protection, and existing world/quest/graph regressions. Native Windows and actual NVForever execution are pending. No new dependencies.
- Engine evidence: [script event codes](https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/script-functions.md), [event parameter encoding](https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-script/data/encodings.json), [runtime activation semantics](https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/scripts.md).

# 0.8.179 — Player-state triggers and NPC attachments

- WHEN → Event… now includes player combat state (in/out), equipped weapon or armor, and player level threshold. These are polled GameMode predicates using standard compiled bytecode; once-only and rearming guards remain available. Conditions already true on activation count as the first occurrence. NVForever's player combat state includes enemies actively hunting the player.
- Gameplay → Script attachments lists independent project NPCs and opens the existing native event-block editor for load, hit, death, combat start/end and loaded gameplay. NPC attachments no longer require a project quest for quest-independent actions. Existing event IDs and publishing behavior are retained. NPC event actions still use the action editor rather than the node canvas.
- Test: Gameplay → Scripts → NVF examples → Combat state probe (269 caps). Exclude earlier reward scripts. Use a disposable save; publish and enter combat or enemy pursuit. Expect +269 caps once, with no repeat on continued combat or reload. This is not a direct player combat callback.
- 66 tests and 52 subtests passed under Linux/Xvfb, including all new trigger forms, project round trips, script record exports and NPC attachment creation without quests. Native Windows and actual engine execution are pending. Object activation, item and magic-effect attachments remain unimplemented. No new dependencies or project format changes.

# Gameplay Studio — 0.8.168 native quest source integration

The new **NVF example** in Scripts tests native xNVSE array and string functions in a real persistent quest. Start a fresh script in a disposable project or exclude other cap-granting scripts to isolate the result. The expected result is exactly +100 caps, once per saved quest state, after both native results are 3. Save/reload and confirm the reward does not repeat.

Supported first-pass native operations: `Let ArrayName := Ar_List 10, 20, 30` (1–64 signed integers), `Let NumberName := Ar_Size ArrayName`, `Let StringName := "FTT"`, `Let NumberName := sv_Length StringName`. Use `array_var` / `string_var` declarations and numeric locals. Ordinary quest actions, conditions, item and cell references are unchanged. The limited grammar does not accept arbitrary extender functions, dynamic forms, or raw source. Quest-stage, dialogue and NPC event result scripts remain standard-compiled. Existing variable slots cannot be removed or reordered; test on a fresh quest/save.

Source evidence: [runtime selection code](https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/source_compile.rs), [compiler specification §7](https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/script-compiler.md), [observed extender bytecode and variable kinds](https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/ext-bytecode.md). The selection code checks SCDA presence and real string/array declarations in SCTX. The exporter uses standard inert Return bytes with the complete source and stable SCRO/SLSD entries, not synthetic opcodes or the engine's private IR. The source compiler executes at load, not inside FTT; FTT Validate performs local structure/type/reference checks, not engine compilation. The engine must support this Auto selection path, and `[Extenders] CompileSource` must not be `never` (including an environment override). No settings are forced. A fallback is deliberately inactive, not a partially executing quest.

If the cap reward does not appear, use the existing NVForever console to read local help for `ext report`, then inspect the published plugin and its masters with the documented arguments. The engine logs source compile successes, retained bytes and unknown calls. The console is not yet automatically interpreting per-script reports. Send the relevant script report or launch log for investigation. Do not distribute experimental source scripts as verified release mods until tested in the target engine build.

## Previous foundation documentation (0.8.166)

# Gameplay Studio — 0.8.166 foundation

Open **Gameplay** in the workspace navigation. The studio is modeless and project-backed. The final intended layout is visible now; the left navigation explicitly identifies working, partial and planned pages. No separate mod project is created.

## Working today

- Scripts: select an existing project quest, or create a new quest-owned background script (name, Editor ID, start-enabled flag). Validate then Save to project. The existing native compiler emits standard QUST/SCPT records and full-project publishing includes them. No GECK required.
- The guarded example grants 100 caps once per persistent quest-variable state, not necessarily once per newly created game. The game must contain Caps001. The quest runs GameMode repeatedly while active. Verify behavior in NVForever. Existing quests' metadata is edited via NPCs & Quests.
- Persistent numeric variables: short, long, float; declaration slots are append-only. Existing structured source is normalized when saved (formatting and comments are not retained). Unsupported syntax fails validation; no private NVForever IR is placed in SCDA.
- Function library: 20 entries from the actual local native compiler subset. Signature examples are editable snippets, not automatic argument resolution. Reference-only entries cannot be inserted as supported commands.
- Quests/dialogue and game records link to existing project editors. Diagnostics links to the native console and full-project playtest. The Events & actions page now provides a visual editor for the shared script draft (see 0.8.172 below).
- Drafts are held in the editor until Save to project; they are not included in recovery or publication. Publishing is blocked while the Studio has unsaved changes. Closing/switching projects prompts for discard, and stale project drafts cannot overwrite newer narrative changes.

## Intended final product

| Page | Final direction | Current status |
|---|---|---|
| Scripts | Multiple script types, editor tabs, source retention, completion, context-aware references and compiler diagnostics | Native quest GameMode subset |
| Events & actions | Visual event/condition/action graphs, timers and extender callbacks | Working GameMode visual subset |
| Variables | Typed persistent variables, arrays and strings where supported | Numeric quest variables |
| Quests & dialogue | Stages, objectives, result scripts, dialogue, quest conditions | Existing project tools |
| Game records | Typed editing and safe overrides of original records | Existing partial record editor |
| Script attachments | Quest, object, actor, magic effect and other supported contexts | Quest only |
| Function library | Actual source registry and versioned runtime coverage, aliases, parameters and return types | Local compiler subset; normalized reference import |
| Diagnostics & playtest | Compiler errors, plugin validation, native engine logs, runtime state and event traces | Existing external console and native project launch; live debugging not implemented |

## Function-reference contract

Import a JSON file via **Import function reference**. This is an FTT normalization format, **not** the upstream schema. The supplied NVForever integration handoff describes diagnostics, but does not include the full registry or an arbitrary-source compilation endpoint. Imported data remains reference-only for the current Studio session; no claim is made that the local binary matches it. Unknown fields may be omitted. Do not invent opcodes, signatures or implementation status.

```json
{
  "schema": "ftt.gameplay.functions/1",
  "revision": null,
  "binary_sha256": null,
  "functions": [
    {
      "name": "ExampleFunction",
      "category": "Other",
      "origin": "Unknown",
      "aliases": [],
      "signature": null,
      "description": "Illustrative placeholder only",
      "runtime": "unknown",
      "opcode": null,
      "evidence": "Not supplied"
    }
  ]
}
```

Runtime values: `implemented`, `stubbed`, `unsupported`, `unknown`. A claimed implementation is not authoring support or proof of runtime behavior. Next integration step: obtain the actual local `schemas/script` registry and coverage artifacts, normalize metadata against a recorded source revision, fingerprint the compiled binary separately, then add validated native compilation support. `fnvtool script compile` is documented as a comparison of existing scripts, not as a general arbitrary-source compiler.

## Acceptance test

Create a script with a persistent variable and a guarded action, validate it, save to the project, save the project, reopen, publish and playtest. Inspect exported SCPT and its QUST attachment. Confirm in the game that the action fires once and persists across a save/reload. Do not assume arbitrary extender calls are supported based on catalogue presence.


## 0.8.170 — player source calls

Supported read queries: `Player.GetActorValue`, `Player.GetBaseActorValue`, `Player.GetPermanentActorValue`, `Player.GetHealthPercentage`, `Player.GetLevel`, `Player.GetEquipped`. Use `Let NumericLocal := Player.GetActorValue Strength` and declare the numeric local. Supported statements: `Player.SetActorValue`, `Player.ModActorValue`, `Player.ForceActorValue`, `Player.DamageActorValue`, `Player.RestoreActorValue`, `Player.EquipItem`, `Player.UnequipItem`. Common short AV aliases are accepted and normalized. See the function library for syntax. Choose real weapons/armor for equipment actions; the runtime determines whether an item can be equipped. Guard changes against repeated GameMode execution. Calls require persistent quest scripts and a string_var or array_var declaration; e.g. `string_var SourceMarker`. No changes to standard compilation, dialogue results or event attachment types.

Evidence: https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/functions/mod.rs (upstream registry entries marked Impl, Items/Actors/Player). Registry coverage does not establish the exact installed binary or prove source compilation. The existing integration package does not contain a full verified registry dump. These 13 functions are vanilla gameplay functions exposed through the native source path, not new xNVSE commands.

Playtest: create a fresh background script, select NVF examples → Player stats probe (137 caps), validate and save. Exclude both earlier 100-cap probes and use a disposable save. Check the cap count before/after loading. The guard is persistent per script state, not per launch. The source fallback is intentionally inactive if the engine cannot compile it.

## 0.8.171 — Home script removal

Select a standalone gameplay script in Home → Contents and click Remove. This also works for excluded scripts. The same removal path is used in Gameplay Studio. Dependencies are validated, open unsaved script drafts are protected, and undo restores the prior inclusion setting. Quest-owned scripts remain managed through the quest editor. Republish after deletion to update the installed mod; existing game saves may retain script effects. The 137-cap player-stat probe was reported successful in NVForever. No changes to script compilation.


## 0.8.172 — Visual gameplay authoring

Events & actions edits the same draft as Scripts, using the existing validated quest compiler. The WHEN block is GameMode, which repeats while its owning quest is active. The once-only helper adds a persistent numeric guard and sets it before user actions. Select End condition to insert guarded actions. It is not a true new-game callback, and a failed action does not reset the guard. To edit existing supported steps, select and double-click or use Edit. Unsupported visual forms (including raw Else/ElseIf) remain in the source editor; they are not discarded on switching views. Removing an If removes its entire nested block, with confirmation. Variables are append-only, even if their corresponding steps are removed.

Guided forms cover inventory, XP, numeric variables, quest stages/objectives, common player stats and equipment, array creation/size and text assignment/length. Use Browse to register real game item references. Native source forms can append typed output locals and automatically add a string source-mode marker if needed; removing such actions does not revert source mode. The existing compiler validates every applied visual edit and Save commits through project history. No separate graph metadata. Arbitrary callbacks, timers, general event attachments, and broader native syntax remain planned. If a manually edited draft is invalid, repair it in Scripts before applying visual changes.

Acceptance test: create a new behavior, choose Run once per saved state, add Give player an item (Caps001, 211), validate/save, exclude prior caps probes and publish to a disposable save. Compare cap count and confirm persistence across a save/reload. The test is not yet confirmed in the actual NVForever executable.


## 0.8.173 — Explicit execution mode

New empty visual drafts default to once per saved game; the guard is materialized on the first Add action or when the Once option is clicked. Existing valid actions can be wrapped by choosing Once. The flag is set before executing actions, and all visual insertion points remain inside the guard. The protected guard rows cannot be edited or removed through visual step controls. To intentionally remove the guard, select Repeatedly during gameplay and confirm; the old variable slot remains allocated. Re-enabling creates a fresh flag. This is a source-derived mode, not additional project metadata. Custom source conditions are not automatically classified as one-time guards. No existing scripts are changed until explicitly edited and saved. This does not undo any prior in-game rewards.


## 0.8.174 — Node canvas

Events & actions now opens as a structured node graph rather than a linear list. Start/trigger, action, condition, join and end nodes show the actual generated source flow. Click an output to insert a node, or drag an output to another node to move that action or whole If block into the new path. A False connection without an Else creates the alternate branch; some existing ElseIf/Return connections are read-only. No arbitrary links or cycles are accepted. The script compiler remains the authority, and one-time guard lines are protected. The node chooser is searchable; double-click edits supported arguments. The text and list views remain available. Layout positions are optional project metadata keyed by the canonical source hash, never emitted into a plugin. Changing source structure can reset the layout. Dataflow ports, new engine events, timers and runtime tracing remain planned.

## 0.8.175 — Typed variable connections

Number, Text and Array sockets represent persistent local variables, not an independent execution engine. Drag a producer result onto a matching input to rewrite its argument; only an unambiguous preceding definition across all graph paths is accepted. Dashed wires are derived from the script, including after canonical source reload. Existing references without a unique reaching definition are still valid script reads but are not depicted as guaranteed links. Editing or moving nodes can change the reaching definition; inspect the generated source and revalidate. Numeric assignment and comparison plus array/text length operations support input links; inventory quantities and other literal-only parameters do not. Edit a node to replace a linked parameter. No new script syntax or runtime API. The 223-cap connected-values probe is available in Scripts → NVF examples.

## 0.8.176 — Inline node parameters

Click a parameter value on a graph node to edit it directly on the canvas. Text/numeric expressions use entry fields; comparisons, actor values and supported operation names use dropdowns. Existing variables are offered in editable dropdowns. Enter or Apply commits the change through the shared compiler; Escape or Cancel discards the field edit. Invalid edits remain open and do not modify the source draft. Validate and Save also attempt to commit the active field and stop on errors. Editing a linked input changes the underlying variable reference and the corresponding wire is recalculated. The graph layout and zoom remain stable on ordinary field edits; saved positions are retained using existing graph metadata. Double-click a node for the full editor, including the game item browser or node-type selection. Use Auto arrange if taller nodes overlap older saved layouts. This is a UI iteration, not an expansion of engine events or native function support.


## 0.8.177 — Gameplay timers and initial fit

The graph initially fits to its actual mapped viewport rather than to an unrealized Tk widget. Fit and Auto arrange re-enable automatic fitting on resize; explicit panning, zooming or moving a node disables that behavior until the next fit/structural reload.

`WHEN → Timer…` provides a delay-once or periodic trigger. A generated persistent float accumulates `GetSecondsPassed` (a native engine query); the one-shot variant uses a persistent short flag, set before actions execute. A periodic timer resets its accumulator before executing actions. The timer is evaluated while its owning background quest or quest script is running, is limited to one action pass per evaluation, and does not catch up missed intervals. The underlying engine's quest evaluation cadence determines timing precision. Paused menus/loading do not advance the engine's gameplay clock according to its source/spec. Actual saved-state and timing behavior still need to be verified on the user's engine build.

The graph treats the generated prefix/suffix as managed trigger code, leaving the user actions editable. Source remains authoritative; advanced manual edits that change the wrapper can turn it back into ordinary script nodes. Changing intervals of the same type reuses locals; changing trigger type can create fresh flags and restart behavior; old slots are kept for save compatibility. `GetSecondsPassed` is also available as a float-valued node in native source mode. Existing script source export and safe inactive fallback remain unchanged in principle. The engine callbacks and attachments roadmap remains outstanding.

Engine evidence: https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/scripts.md (quest timing, §5); https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/functions/misc.rs (`get_seconds_passed`); `functions/mod.rs` (registry 0x100C). The engine's private bytecode is not emitted. Use CompileSource=auto or always. Test the delayed reward probe on a disposable save with previous reward scripts excluded.


## 0.8.178 — State-change triggers

WHEN → Event… wraps user actions in a validated GameMode predicate and a persistent short latch. Inventory threshold uses `Player.GetItemCount ItemEditorID >= Quantity`; interior uses `Player.GetInCell CellEditorID == 1`; exact project quest stage uses `GetStage QuestEditorID == Stage`. Once is the default; repeating events reset the latch when the predicate is observed false, so they fire once per observed true interval, not on every update. An initially true condition counts. Changes between evaluations can be missed. This is not an OnAdd, OnLoad or engine event callback. The original or project interior and item selectors register stable references in the project only when the draft is saved. Quest stages are selected from existing story quests. The same trigger is recognized after canonical compilation and reopening; its wrapper and latch are managed by the graph. Changing trigger type or settings can create a fresh flag. Manual source edits can remove managed classification. Existing compiler and native source path are unchanged; scripts with extender actions still require engine source compilation. The registry lists `IsInCombat` as implemented, but its player-specific runtime behavior was not established here, so combat was not enabled. Interior entry does not cover exterior cells.

Acceptance test: the 257-cap inventory probe should award exactly 257 once when the player first has at least 500 caps. Exclude old reward probes. Save/reload should retain the latch. Verify on the installed engine; tests here exercise compiler, graph, project persistence and export, not actual gameplay execution.


## 0.8.182 — Cross-object script targets

- New graph nodes: Enable target, Disable target, Set target scale/position/rotation, and conditions for target scale/position/rotation, disabled state and loaded 3D. Browse selects an individual placed object across constructed exteriors and interiors. The node displays its asset name; the picker shows location, slot and XY. Available in background, quest and attached-event graphs where those existing graph workflows are supported.
- Selecting a previously unbound target assigns an undoable project-only UUID (`script_uid`) and may dirty the project even if the node draft is canceled. Duplicate/array operations do not inherit the identity. Moving an object within its location preserves it. Source uses the generated `FTT_Ref_...` Editor ID. The exporter maps that identity to the final plugin's placed REFR, promotes it into the appropriate persistent cell group, and emits standard reference-prefixed bytecode/SCRO. No arbitrary original references or base-form substitutions. Existing saves should not be relied upon after changing the placed reference's FormID, especially when moving between cells/worlds or reusing slots.
- World Builder blocks removal of targeted objects and locations until their scripts are changed. Selective export detects missing/excluded targets; a removed target cannot silently redirect a script to a replacement with the same slot. Undo the deletion or reselect the correct target before exporting if a dependency is missing.
- Acceptance: on a disposable save, place a custom script-free ACTI switch and a separate static object. In the switch's OnActivate graph, add If target disabled; select the separate object. True → Enable target; False → Disable target. Apply event, save to project, publish, and activate the switch twice. Expect the target to disappear and reappear while the switch stays enabled. Actual engine behavior, including unloaded references and lights/doors, remains unverified; no dedicated open/close or lock/unlock commands, no original-location targets or NPC targeting in this release.
- Linux/Xvfb: 119 tests and 65 subtests passed in the broad regression batch; the final focused batch after picker refinements passed 40 tests and 17 subtests (overlapping tests). No new dependencies. Projects using these targets require 0.8.182 or newer; native Windows and NVForever execution remain unverified.


## 0.8.183 — Door and lock interaction nodes

- New target actions: Lock, Unlock, Open target door / activator, Close target door / activator, Activate target as player. New conditions: lock state, lock difficulty and open state. These compile to standard reference-prefixed script bytecode with symbolic SCRO resolution; no new project fields or dependencies.
- The target picker filters by compatible base record type: DOOR/CONT/TERM for lock operations; DOOR/ACTI for open state; DOOR/CONT/TERM/ACTI for activation. The same compatibility is checked during graph editing and export. Activators need suitable open/close animations. Lock levels offered are 0 (keep current difficulty), 25, 50, 75, 100 and 255. Open state codes: 0 none, 1 open, 2 opening, 3 closed, 4 closing. Lock state codes: 0 unlocked, 1 locked, 2 broken. Activation uses explicit `Activate Player 0`, invoking the default interaction rather than dispatching the target's OnActivate block; this may open menus or move the player through linked doors. SetOpenState is not a travel command.
- Acceptance: place a custom script-free ACTI switch and a separate physical, non-travel door in a constructed location. In the switch's OnActivate graph add If target open state matches (== 3), then Open target door / activator on True, Close target door / activator on False; select the same door for all nodes. Apply and save, publish, and activate twice on a disposable save after each animation completes. For lock testing, use Lock target (25) and Unlock target, with a separate condition GetLocked > 0. Engine behavior on the user's build remains untested.
- Existing stable reference identities and deletion protections are retained. Original-game placed references, NPC targets, direct door/container script attachments and arbitrary activation callbacks remain outside this release. Projects using the new commands require 0.8.183 or newer. Native Windows and real NVForever execution remain unverified.
- Engine evidence: https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/functions/mod.rs ; https://github.com/LootJunkieAzza/NVForever/blob/main/crates/fnv-game/src/functions/refs.rs
- Final Linux/Xvfb regression batch: 81 tests and 84 subtests passed.


## 0.8.184 — Broader gameplay reference targeting
- The target browser now separates constructed project objects, placed project NPCs and original game / DLC references. Search includes reference identity, location, type and source master for original targets.
- Existing official references must already be persistent REFR/ACHR records. Later overrides, deleted references, temporary references and map markers are excluded; no original record is rewritten to make it targetable.
- Original targets use canonical official FormIDs and contribute the required master dependencies. Placed project NPCs in constructed locations retain their allocated ACHR identity and are promoted to persistent references when targeted. Removing or unplacing a targeted NPC is rejected by narrative validation.
- Existing reference actions and conditions work with compatible targets; door/lock actions cannot target actors. New target aliases are supported by standard compiled bytecode, not extended-source scripts.
- Limitations: project NPCs placed in original cells, temporary original refs, third-party-owned refs and overridden original refs are not supported. The original index is built lazily and cached; first use may take time on large installations. Native Windows and in-game behavior are unverified.

## 0.8.206 — Project records and standard-bytecode data connections

Create or duplicate the needed definition in Record Studio first. In Events & actions add a node such as Show project message, Give player a note, Give player a perk, Give player an ability or Play project sound, then Browse to select the project record. The same selected ID can be used by source commands after registration. Custom project inventory items are available in the usual item picker, including threshold and equipment triggers. Save the script to the project and publish the full project. Editing the record's properties preserves its identity; deleting or renaming a record used by a saved script is rejected until the references are removed. A reference must be registered through the picker; typing an arbitrary unregistered Editor ID is not accepted.

Read nodes (without the `(NVF)` suffix) use ordinary `Set Local to Query` bytecode and may declare a long or float output automatically. No string/array source marker is needed. Their Number outputs can feed the existing variable conditions and assignments. The new Read inventory and branch example demonstrates this in the examples library.

Test a project message on a disposable save: create a MESG with message-box enabled and two buttons, choose Show project message in a once-only background graph and publish. Confirm the prompt is displayed exactly once. For button handling use a separate repeating script or an explicit state machine in a repeating script (not a once-only block). Register your message through the visual picker before using the following illustrative source. `PromptState` and `Choice` are `long` locals. The button result is polled on a later evaluation; do not show the prompt every pass or assume synchronous execution. Test only one prompt at a time. The exact NVForever installed runtime's support for button polling is not verified.

```text
If PromptState == 0
    Set PromptState to 1
    ShowMessage FTTWelcome
ElseIf PromptState == 1
    Set Choice to GetButtonPressed
    If Choice >= 0
        Set PromptState to 2
        If Choice == 0
            RewardXP 25
        EndIf
    EndIf
EndIf
```

Native opcodes/signatures: https://mod.gib.me/fonv/functions.html and https://github.com/Mnehmos/fallout-new-vegas-modding/blob/master/docs/fnv-script-bytecode-format.md . Catalogue entries are compiler-supported with unknown runtime status; these are not claims about the installed NVForever executable. No arbitrary reference variables or general message formatting supported. Notes use AddNote/RemoveNote rather than relying on inventory semantics. Perks/abilities and messages are project-owned definitions, not arbitrary official-form arguments in these new calls. Windows and actual runtime tests are outstanding.

### Visual travel destinations (preview.52)
All Move player actions and travel templates now open a location chooser. Choose a project outdoor area or room, the original Mojave map, or a supported original interior; confirm a floor/terrain point in 3D. A private XMarkerHeading reference is created as an undoable project edit, not a public Pip-Boy destination. The graph's configured XYZ offsets still apply. The Advanced reference list remains available for existing persistent objects. Collision and live travel need in-game testing. Cancel the 3D picker before confirming to leave the project unchanged; after confirming, use Undo to remove an unused marker if the graph is discarded. Original-location private markers are not transferable across projects in this version.
