"""Editable, opt-in examples using the same compiler as authored scripts."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Example:
    key:str
    name:str
    category:str
    description:str
    test:str
    action:str
    mode:str='once'
    target:str='Player'
    amount:int=0
    decl:str=''
    target_command:str|None=None
    recurring:bool=False
    start:bool=True

EXAMPLES=(
    Example('starter','Starting allowance','Player progression','A one-time starting allowance with two action nodes. Demonstrates a persistent guard and sequential execution.','On a disposable save, receive 50 caps and 25 XP once. Reload the save to verify that neither is granted again.','Player.AddItem Caps001 50\nRewardXP 25'),
    Example('standard_read','Read inventory and branch','Data connections','Read the player’s cap count into a persistent numeric variable using standard bytecode, then branch on the result. No source backend is needed.','On a disposable save, start below 100 caps to receive 25 XP once; otherwise no reward. Inspect the Number wire between the read and condition nodes.','Set CapCount to Player.GetItemCount Caps001\nIf CapCount < 100\n    RewardXP 25\nEndIf',decl='long CapCount'),
    Example('savings','Savings milestone','Inventory','Reward the player for reaching 500 caps. Demonstrates an inventory threshold and a persistent latch.','Start below 500 caps; cross the threshold and receive 100 XP once.','RewardXP 100','Inventory threshold reached','Caps001',500),
    Example('level','Level milestone','Player progression','Award a bonus when the player reaches level 5. Demonstrates a level trigger.','On reaching level 5 (or if already level 5), receive 75 caps once.','Player.AddItem Caps001 75','Player level reached','Player',5),
    Example('combat','Combat initiation bonus','Combat','A small first-combat reward. Demonstrates a combat-state trigger, including active pursuit.','Enter combat and receive 25 XP once.','RewardXP 25','Player combat state','Player',1),
    Example('delay','Delayed delivery','Timing','Deliver a small allowance after 30 gameplay seconds. Demonstrates the native gameplay clock.','Wait 30 active gameplay seconds for 40 caps; menus do not count. Native timer behavior requires engine testing.','Player.AddItem Caps001 40','delay','Player',30),
    Example('branch','Conditional starting bonus','Conditions','Choose different rewards based on the player’s existing caps. Demonstrates True and False branches.','Below 100 caps, receive 50; otherwise receive 25 XP. Runs once.','If Player.GetItemCount Caps001 < 100\n    Player.AddItem Caps001 50\nElse\n    RewardXP 25\nEndIf'),
    Example('stats','Strength-based reward','Native functions','Read Strength into a numeric variable, then branch on that value. Demonstrates a native query and typed data connections.','Strength of 5 or more grants 50 XP; lower Strength grants 20 XP. Runs once; native source compilation is required.','Let StrengthScore := Player.GetActorValue Strength\nIf StrengthScore >= 5\n    RewardXP 50\nElse\n    RewardXP 20\nEndIf',decl='string_var SourceMarker\nfloat StrengthScore'),
    Example('carry','Travel allowance','Player progression','Increase the player’s carry weight once by 15. Demonstrates native actor-value modification.','Check carry weight before and after enabling this mod on a disposable save. Expect a one-time +15; native mutation needs engine testing.','Player.ModActorValue CarryWeight 15',decl='string_var SourceMarker'),
    Example('recovery','Emergency recovery','Survival','Every 30 gameplay seconds, read health and restore 10 points if health is below 35%. Demonstrates timers, typed data and stat actions.','On a disposable save, drop below 35% health and wait for the interval; recovery should stop above the threshold. Native timing and health mutation need engine testing.','Let HealthFraction := Player.GetHealthPercentage\nIf HealthFraction < 0.35\n    Player.RestoreActorValue Health 10\nEndIf','timer','Player',30,'string_var SourceMarker\nfloat HealthFraction'),
    Example('actor','Supply a companion','Actor inventory','Select a persistent NPC and give that individual actor 10 caps if they carry fewer than 10. Demonstrates cross-reference inventory conditions and actions, not base NPC edits.','Choose a companion carrying fewer than 10 caps. Inspect their inventory before and after activation; 10 caps should be added once. New actor targeting requires engine testing.','If {actor}.GetItemCount Caps001 < 10\n    {actor}.AddItem Caps001 10\nEndIf'),
    Example('actor_heal','Field medic','Actor health','When first active, check the chosen NPC is alive and has fewer than 50 health points, then restore up to 20 points of existing health damage.','Choose an injured, living NPC with fewer than 50 health points before activating the mod on a disposable save. Verify the health change once. This is a one-time check, not a continuously monitoring medic.','If {actor}.GetDead == 0\n    If {actor}.GetActorValue Health < 50\n        {actor}.RestoreActorValue Health 20\n    EndIf\nEndIf',target_command='RestoreActorValue'),
    Example('actor_training','Companion training','Actor attributes','Give an individual NPC a permanent +5 Guns modifier once if their base Guns skill is below 50. Demonstrates base-stat conditions and signed modifiers.','Choose a disposable NPC with base Guns below 50; record the base and permanent stat, then activate the mod. The permanent value should increase by five once.','If {actor}.GetBaseActorValue Guns < 50\n    {actor}.ModActorValue Guns 5\nEndIf',target_command='ModActorValue'),
    Example('actor_release','Free a restrained actor','Actor behavior','Check whether the chosen NPC is restrained and clear that flag once. Demonstrates an actor-specific state condition and behavior action.','On a disposable save with a restrained project NPC, activate the script and verify the restraint flag clears. Does not change AI packages or guarantee pathfinding.','If {actor}.GetRestrained == 1\n    {actor}.SetRestrained 0\nEndIf',target_command='SetRestrained'),
    Example('travel_level','Level-gated travel','Scripted travel','When the player reaches level 5, travel once to a chosen destination. Demonstrates a gameplay trigger driving a cross-cell travel action.','Choose a safe landing reference. On a disposable save below level 5, reach level 5 and verify a single teleport. If already level 5 or higher, the move occurs when the script becomes active.','Player.MoveTo {actor} 0 0 32','Player level reached','Player',5,target_command='MoveTo'),
    Example('exchange','Caps for experience','Inventory','Exchange a configurable amount of caps for experience once the player can afford it.','Start below 100 caps; acquire enough caps and verify that 100 caps are removed and 75 XP awarded once.','Player.RemoveItem Caps001 100\nRewardXP 75','Inventory threshold reached','Caps001',100),
    Example('resupply','Periodic travel stipend','Timing','Grant a small cap stipend at a configurable gameplay interval. This is deliberately repeatable.','On a disposable save, wait 120 active gameplay seconds and check for 10 caps. Repeat to verify another payment.','Player.AddItem Caps001 10','timer','Player',120),
    Example('combat_exit','Combat recovery bonus','Combat','Give a small experience reward on each transition out of combat. An initially out-of-combat player also qualifies.','Start out of combat and receive 10 XP, then enter and leave combat to verify another reward.','RewardXP 10','Player combat state','Player',0,recurring=True),
    Example('skip_tutorial','Skip optional tutorial / alternate start','Scripted travel','Wait until Doc Mitchell completes character creation, then give starting caps and move the player once. Bypasses the optional Goodsprings training by leaving the area.','Finish Doc Mitchell normally; the script should wait until VCG01 is complete. Then verify travel and caps once, save and reload. Does not mark optional quests complete or interrupt character creation.','Player.AddItem Caps001 100\nPlayer.MoveTo {actor} 0 0 32','Character creation finished','VCG01',1,target_command='MoveTo'),
    Example('new_game_start','Skip introduction — custom new game (experimental)','Scripted travel','Stop the original opening quests at New Game entry, travel away from the opening cell, open the SPECIAL review page, choose tagged skills and traits, grant caps, then restore controls. The saved script automatically becomes this project’s New Game quest when installed or playtested.','Save and build the project, then select New Game. No separate startup switch. Verify the character attributes page offers 40 total SPECIAL points, choose three tagged skills and up to two traits, then check controls, equipment and progression. Full character creation and main quest initialization still require runtime testing.','EnablePlayerControls\nPlayer.AddItem Caps001 100\nPlayer.MoveTo {actor} 0 0 32\nSetSPECIALPoints 40',target_command='MoveTo',start=False),
    Example('travel','Alternate starting location','Scripted travel','Move the player once to a chosen placed reference, using a 32-unit vertical offset. Demonstrates cross-cell travel and persistent execution.','Select a reference in a safe open area, preferably a marker, and adjust XYZ offsets if necessary. Publish to an isolated test profile and activate on a disposable save. This does not initialize the main quest or skip character creation.','Player.MoveTo {actor} 0 0 32',target_command='MoveTo'),
)

def build(example,actor=None):
    from ftt.gameplay.visual_gameplay import once
    from ftt.gameplay.gameplay_events import wrap as event
    from ftt.gameplay.gameplay_timers import wrap as timer
    action=example.action
    if '{actor}' in action:
        if actor is None:raise ValueError('Choose a placed reference for this example.')
        from ftt.gameplay.script_references import token
        action=action.replace('{actor}',token(actor))
    if example.key=='new_game_start':
        from ftt.gameplay.alternate_start import phased_body
        _,caps,move,special=action.splitlines()
        return 'short FTT_Granted',phased_body('FTT_Granted',caps,move,special)
    if example.mode=='once':return once(example.decl,action)
    if example.mode in ('delay','timer'):return timer(example.decl,action,example.amount,example.mode)
    return event(example.decl,action,example.mode,example.target,example.amount,example.recurring)


def open_library(studio):
    from ftt.gameplay.gameplay_template_ui import TemplateLibrary
    return TemplateLibrary(studio)
