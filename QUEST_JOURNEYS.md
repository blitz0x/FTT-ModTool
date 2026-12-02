# Multi-step quest journeys

Open Home → Create a quest → Explore multi-step quest templates, or Multi-step quest → Browse multi-step quest templates. Select the quest giver before choosing a template. Assign NPCs to each named role (noncombat roles can share an actor; defeat targets must be distinct and cannot be required conversation contacts), then fill in the highlighted destination and item requirements in the ordered task list. Edit objectives and dialogue, move or remove tasks, or add your own (maximum nine tasks). Set XP, caps and item rewards, then review and create. Quest creation commits once to the shared project.

Templates: Missing shipment (5), The supply chain (5), The investigation (6), Missing person search (6), Outpost preparations (7), Across the wastes (8), Bounty trail (5), Clear the outpost (6). Tasks support talk, collect and hand over, deliver supplied items, enter an interior, and defeat a named NPC. The final task requires conversation or handover. Items required by collection tasks must already be available to the player (for example, through placed loot); the template does not spawn them. Visit destinations must be available interiors. The missing-person template is a conversation-based search, not an escort mechanic. Suggested rewards may be changed. No NPCs, interiors or required items are created implicitly.

The compiler uses existing native stages, objectives, dialogue conditions, persistent visit scripts, and the guided completion reward path. Intermediate conversations have active-stage guards. Existing quests are unchanged. Branching dialogue templates are available separately. Escort and player-kill-only triggers are not implemented.

## Defeat NPC objectives

Choose Defeat NPC on the Tasks page. Select a placed independent NPC in a project-owned exterior or interior. Essential, respawning, companion and unplaced NPCs cannot be selected as defeat targets; original locations are not supported by this persistent reference path. Assign hostile behavior and equipment separately; templates do not create enemies or initiate combat. Any death counts, including before the objective is active. A persistent quest script checks GetDead only when the matching stage is active and the following stage has not already been completed. Multiple dead targets advance in order, on separate script updates. The final task still requires a conversation or handover, using the guarded reward system. Existing NPC scripts remain untouched.

For combat testing, defeat targets out of order, kill one before accepting, verify that an alive target does not advance its stage, save and reload before and after each death, and confirm that the report reward is only granted once. Do not use a required quest contact as a target.

## Runtime checks

Use different placed actors and interiors for each role where appropriate. Accept the quest, try speaking to later contacts prematurely, complete each objective, save and reload after each task, verify objective state and compass markers, verify that supplied items are given only once, and confirm that handovers consume the correct quantity and the final reward cannot repeat. Record actual NVForever version and results. Automated synthetic export checks do not establish in-game persistence.
