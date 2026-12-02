# Quest stage graph

Open NPCs & Quests → Quests, select a project quest and choose **Stage graph…**. Existing journeys, simple quests and hand-authored quests use the same native records.

## Edit progression

1. Select a stage. Blue cards are normal stages, green cards complete the quest, and red cards fail it. Stage 0 is the acceptance entry.
2. Use **+ Stage** to add a stable numeric stage ID, journal text, optional matching objective and outcome. Existing IDs are not renumbered.
3. Select a source, choose **Connect stages…**, then click a higher destination. Choose an NPC, player choice and response. The tool creates a real dialogue topic, guarded by the current stage and destination not already done. Matching source/destination objective actions are optional.
4. For alternatives, connect the same source to different higher stages. For convergence, connect alternative stages to a common higher stage. No rewards are copied automatically. Use the outgoing transition's **Edit dialogue actions…** control to author explicit rewards or further actions. For speaker, response, conditions, voices and linked dialogue editing use Dialogue graph after saving.
5. Edit journal text, outcome and matching objective text using the inspector, and click **Apply stage edits** before selecting another card. A blank objective field does not delete an existing objective. Unused stages can be removed only if validation permits; existing objectives, actions and transitions must be managed separately.
6. **Review paths…** lists detected transitions, missing known paths and alternative-route review reminders. Save to project commits one normal narrative edit; Cancel discards the draft.

## Scope

Graph edges are extracted from existing native SetStage actions. Positive exact GetStage guards and dialogue stage filters identify known sources. Unknown or ambiguous sources are listed in path review rather than guessed. Other quest scripts and attached events may also affect stages. This is a conservative static overview, not a complete execution analysis; conditions, external engine behavior, arbitrary script order and actual reward persistence require playtesting.

New connections are forward dialogue transitions only. Existing automatic visit/event/script paths can be inspected and their existing authoring tools remain available. Stage 0 is reserved in this editor; terminal stages cannot be used as sources for new links. Complex objectives, combat/escort triggers, branching quest templates and in-game persistence tests are future development. Node dragging and zoom are session-only; auto layout is regenerated on reopen. No project format changes or new dependencies.
