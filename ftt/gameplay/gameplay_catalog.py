"""Versioned authoring catalogue. Compiler support and runtime evidence are separate."""
from dataclasses import dataclass
from pathlib import Path
import json,re
from ftt.gameplay.native_script import FUNCTIONS,QUERIES

SCHEMA='ftt.gameplay.functions/1'
@dataclass(frozen=True)
class Function:
    name:str
    category:str
    signature:str|None
    description:str
    origin:str
    compiler:bool=False
    runtime:str='unknown'
    opcode:int|None=None
    evidence:str='FTT native_script.py / quest_actions.py'
    aliases:tuple=()
    revision:str|None=None
    binary_sha256:str|None=None
    source_backend:bool=False
    attachment_only:bool=False


def builtin():
    descriptions={
        'StartQuest':'Start a project quest.', 'StopQuest':'Stop a project quest, or the original VCG00/VCG01 opening quests for a custom New Game.',
        'CompleteAllObjectives':'Complete all objectives of a project quest.',
        'SetStage':'Set a project quest to an existing stage.', 'SetObjectiveDisplayed':'Show or hide an existing objective (0 or 1).',
        'SetObjectiveCompleted':'Mark an objective complete or incomplete (0 or 1).',
        'GetQuestRunning':'Test whether a quest is running.', 'GetStage':'Read the current quest stage.', 'GetStageDone':'Test whether a quest stage has run.',
        'GetObjectiveCompleted':'Test whether an objective is complete.', 'GetObjectiveDisplayed':'Test whether an objective is displayed.', 'GetQuestCompleted':'Test whether a project quest is complete. VCG01 is also supported as a read-only original character-creation trigger.'}
    rows=[]
    for name,(op,n) in {**FUNCTIONS,**QUERIES}.items():
        args=' QuestEditorID'+(' ObjectiveIndex' if 'Objective' in name and n else ' StageIndex' if n else '')+(' 0|1' if n==2 else '')
        rows.append(Function(name,'Quest queries' if name in QUERIES else 'Quest actions',name+args,descriptions[name],'Vanilla',True,opcode=op))
    for name,cat,sig,desc,op in [
        ('Player.AddItem','Inventory','Player.AddItem Caps001 100','Give a registered concrete item to the player.',0x1002),
        ('Player.RemoveItem','Inventory','Player.RemoveItem Caps001 1','Remove a registered concrete item from the player.',0x1052),
        ('Player.GetItemCount','Inventory','Player.GetItemCount Caps001','Read the count of a registered item in an expression.',0x102f),
        ('Player.GetInCell','World queries','Player.GetInCell CellEditorID','Test a registered cell in an expression.',0x1043),
        ('Player.IsInCombat','Combat','If Player.IsInCombat == 1\nEndIf','True while enemies fight or actively hunt the player; a polled state, not a callback.',0x1121),
        ('RewardXP','Player','RewardXP 100','Grant experience. Guard against repeat rewards.',0x1177),
        ('SetSPECIALPoints','Player','SetSPECIALPoints 40','Open the character attributes review page (not the Vigor Tester); distribute the absolute SPECIAL budget.',0x1218),
        ('SetTagSkills','Player','SetTagSkills 3','Open the native tag skills menu; choose the specified total number of tagged skills (normally three).',0x121A),
        ('ShowTraitMenu','Player','ShowTraitMenu','Open the native trait selection menu, including Wild Wasteland when available.',0x1268),
        ('ShowLoveTesterMenuParams','Player','ShowLoveTesterMenuParams 40','Open the Vigor Tester to allocate the total SPECIAL budget (40 for a normal new game).',0x1245),
        ('EnablePlayerControls','Player','EnablePlayerControls','Enable all seven standard player control flags (no arguments). Intended for explicit startup/recovery actions; does not initialize vanilla quests or grant a Pip-Boy.',0x1060),
        ('Set','Language','Set VariableName to Expression','Assign a declared numeric quest variable.',None),
        ('If','Language','If Expression\n    ; actions\nEndIf','Run actions conditionally; ElseIf and Else are supported.',None),
        ('Return','Language','Return','Exit this script body.',None)]:
        verified=name in ('SetTagSkills','ShowTraitMenu')
        rows.append(Function(name,cat,sig,desc,'Vanilla',True,'implemented' if verified else 'unknown',op,
            'NVForever crates/fnv-game/src/functions/{mod,misc}.rs; local binary untested' if verified else 'FTT native_script.py / quest_actions.py'))
    for name,sig,desc,op in [
        ('GetSecondsPassed','Let Elapsed := GetSecondsPassed','Read gameplay seconds since the previous script pass; declare a float and enable NVForever source mode.',0x100C),
        ('Ar_List','Let Rewards := Ar_List 10, 20, 30','Create an array from integer values. Declare array_var Rewards.',0x1567),
        ('Ar_Size','Let Count := Ar_Size Rewards','Read array length into a numeric local. Declare array_var Rewards and long Count.',0x1550),
        ('sv_Length','Let Count := sv_Length Label','Read string length into a numeric local. Declare string_var Label and long Count.',0x156E)]:
        rows.append(Function(name,'NVForever source',sig,desc,'Vanilla via NVForever source' if name=='GetSecondsPassed' else 'xNVSE (native NVForever)',False,'implemented' if name=='GetSecondsPassed' else 'unknown',op,'NVForever docs/spec-notes/scripts.md §5; functions/misc.rs' if name=='GetSecondsPassed' else 'NVForever docs/spec-notes/ext-bytecode.md §§2,6; source_compile.rs Auto selection',source_backend=True))
    from ftt.gameplay.native_gameplay_calls import CALLS,ALIASES
    for name,(kind,query,opcode,desc,arg) in CALLS.items():
        full='Player.'+name
        sig=('Let Stat := ' if query else '')+full+(' '+arg if arg else '')
        aliases=tuple('Player.'+a for a,n in ALIASES.items() if n==name)
        rows.append(Function(full,'Player inventory' if kind=='item' else 'Player stats',sig,
            desc+(' Can also be used directly in standard If expressions without an extender declaration.' if name in ('GetLevel','GetEquipped') else '')+' The Let example requires a string_var/array_var declaration; numeric queries need a declared local Stat.',
            'Vanilla function via NVForever source',False,'implemented',opcode,
            'NVForever crates/fnv-game/src/functions/mod.rs (registry Impl; local binary untested)',aliases,source_backend=True))
    from reference_script import ACTIONS as REFERENCE_ACTIONS, QUERIES as REFERENCE_QUERIES
    evidence='NVForever fnv-game/src/functions/{mod,refs,objects}.rs; spec-notes/scripts.md §2.4'
    from reference_script import INTERACTIONS, ACTOR_ACTIONS, ACTOR_QUERIES
    actor_evidence='NVForever fnv-game/src/functions/{mod,actor}.rs; fnv-script/data/encodings.json; spec-notes/scripts.md §2.4'
    for name,(op,kind) in REFERENCE_ACTIONS.items():
        if name=='MoveTo':
            rows.append(Function('Player.MoveTo','Scripted travel',None,'Move the player to a selected persistent placed reference, optionally with XYZ world-axis offsets. Select a safe landing position through a visual node.','Vanilla',True,'implemented',op,evidence));continue
        if name in ACTOR_ACTIONS:
            from ftt.gameplay.visual_gameplay import INTERACTION_HELP
            args=' 1' if kind=='flag' else ' Health 5'
            rows.append(Function(name,'Target actor actions',None,INTERACTION_HELP[name]+' Select the actor using a target node. Syntax: Target.'+name+args,'Vanilla',True,'implemented',op,actor_evidence));continue
        if name in INTERACTIONS:
            args={'AddItem':' Caps001 10','RemoveItem':' Caps001 1','Lock':' 25','Unlock':'','SetOpenState':' 1','Activate':' Player 0'}[name]
            desc={'AddItem':'Give a concrete item to a selected actor.','RemoveItem':'Remove a concrete item from a selected actor.','Lock':'Lock a placed door, container or terminal. Zero retains difficulty.','Unlock':'Unlock a placed door, container or terminal.','SetOpenState':'Open (1) or close (0) a compatible physical door or activator.','Activate':'Perform default player activation, bypassing OnActivate; may open menus or travel.'}[name]
            rows.append(Function(name,'Placed target interactions',None,desc+' Use a visual target node to select the placed reference. Syntax: Target.'+name+args,'Vanilla',True,'implemented',op,evidence));continue
        args={'optional':'','scale':' 1.5','position':' Z 128','angle':' Z 90'}[kind]
        desc={'Enable':'Enable the reference running this event.','Disable':'Disable the reference running this event; it may stop receiving further events.','SetScale':'Set absolute uniform scale (0.1–10).','SetPos':'Set absolute position on X, Y or Z, in game units.','SetAngle':'Set absolute rotation on X, Y or Z, in degrees.'}[name]
        rows.append(Function(name,'Attached reference actions',name+args,desc+' Only available in an attached NPC/object script.','Vanilla',True,'implemented',op,evidence,attachment_only=True))
    for name,(op,has_axis) in REFERENCE_QUERIES.items():
        if name in ACTOR_QUERIES:
            from ftt.gameplay.visual_gameplay import INTERACTION_HELP
            rows.append(Function(name,'Target actor queries',None,INTERACTION_HELP[name]+' Select the actor using a condition node.','Vanilla',True,'implemented',op,actor_evidence));continue
        if name in INTERACTIONS:
            desc={'GetItemCount':'Read the selected actor inventory count (notes do not count).','GetLocked':'Read lock state: 0 unlocked, 1 locked, 2 broken.','GetLockLevel':'Read lock difficulty.','GetOpenState':'Read open state: 0 none, 1 open, 2 opening, 3 closed, 4 closing.'}[name]
            rows.append(Function(name,'Placed target interactions',None,desc+' Select the placed target using a condition node.','Vanilla',True,'implemented',op,evidence));continue
        for player in (False,True):
            full=('Player.' if player else '')+name
            desc={'GetDisabled':'Read whether the reference is disabled.','GetScale':'Read the reference scale multiplier.','GetPos':'Read absolute position along an axis.','GetAngle':'Read rotation in degrees along an axis.','HasLoaded3D':'Read whether reference 3D is loaded.'}[name]
            rows.append(Function(full,'Player queries' if player else 'Attached reference queries','If '+full+(' Z' if has_axis else '')+' > 0\nEndIf',desc+(' Attached scripts only.' if not player else ''),'Vanilla',True,'implemented',op,evidence,attachment_only=not player))
    from ftt.gameplay.script_record_calls import CALLS as FORM_CALLS
    for name,(op,typ,player,query) in FORM_CALLS.items():
        sig=name+' ProjectEditorID';sig='If '+sig+' == 1\nEndIf' if query else sig
        rows.append(Function(name,'Project record calls',sig,'Choose a project-created '+typ+' definition. Standard bytecode; runtime verification required.','Vanilla',True,'unknown',op,'New Vegas opcode table; project registry validation'))
    rows.append(Function('GetButtonPressed','Message queries','If GetButtonPressed == 0\nEndIf','Read the selected message button. Poll separately after showing the message; runtime verification required.','Vanilla',True,'unknown',0x101f,'New Vegas opcode table'))
    return sorted(rows,key=lambda r:r.name.casefold())


def load_reference(path):
    """Read a deliberately normalized, user-provided reference, never executable data.
    Reports are evidence from the file, not verified claims about the installed binary.
    """
    p=Path(path)
    if p.stat().st_size>8*1024*1024:raise ValueError('Function reference exceeds 8 MiB')
    d=json.loads(p.read_text(encoding='utf-8-sig'))
    if not isinstance(d,dict) or d.get('schema')!=SCHEMA:raise ValueError('Expected '+SCHEMA+' (see GAMEPLAY_STUDIO.md). Raw fnvtool reports are not this schema.')
    rev=d.get('revision');sha=d.get('binary_sha256')
    if rev is not None and (not isinstance(rev,str) or not re.fullmatch(r'[a-fA-F0-9]{7,64}',rev)):raise ValueError('Invalid source revision')
    if sha is not None and (not isinstance(sha,str) or not re.fullmatch(r'[a-fA-F0-9]{64}',sha)):raise ValueError('Invalid binary SHA-256')
    rows=d.get('functions');seen=set();out=[]
    if not isinstance(rows,list) or len(rows)>20000:raise ValueError('Invalid function list')
    def field(r,k,default=None,limit=1000):
        v=r.get(k,default)
        if v is not None and (not isinstance(v,str) or len(v)>limit or '\0' in v):raise ValueError('Invalid '+k)
        return v
    for r in rows:
        if not isinstance(r,dict):raise ValueError('Invalid function entry')
        name=field(r,'name',limit=128)
        if not name or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]*',name) or name.casefold() in seen:raise ValueError('Invalid or duplicate function name')
        seen.add(name.casefold());status=field(r,'runtime','unknown')
        if status not in ('implemented','stubbed','unsupported','unknown'):raise ValueError('Invalid runtime status')
        opcode=r.get('opcode')
        if opcode is not None and (type(opcode)!=int or not 0<=opcode<=65535):raise ValueError('Invalid opcode')
        aliases=r.get('aliases',[])
        if not isinstance(aliases,list) or len(aliases)>128 or any(not isinstance(a,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]{0,127}',a) for a in aliases):raise ValueError('Invalid aliases')
        out.append(Function(name,field(r,'category','Other') or 'Other',field(r,'signature'),field(r,'description','') or '',field(r,'origin','Unknown') or 'Unknown',False,status,opcode,field(r,'evidence','Not supplied') or 'Not supplied',tuple(aliases),rev,sha))
    return out
