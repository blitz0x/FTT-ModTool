"""Restricted gameplay calls for NVForever's SCTX compiler.
Registry evidence: upstream crates/fnv-game/src/functions/mod.rs (Items, Actors,
Player). No engine code is embedded and no private bytecode is emitted.
"""
import re
from native_quest_source import ID, local, is_native

KIND = 'NVForever gameplay call'
NUMERIC = ('short', 'long', 'float')
# Deliberately limited to unambiguous common actor-value names.
ACTOR_VALUES = ('Strength','Perception','Endurance','Charisma','Intelligence','Agility','Luck',
                'Health','ActionPoints','CarryWeight','Barter','EnergyWeapons','Explosives',
                'Guns','Lockpick','Medicine','MeleeWeapons','Repair','Science','Sneak','Speech','Survival','Unarmed')
# name: (argument kind, query, opcode, description, example argument)
CALLS = {
    'GetActorValue': ('av', True, 0x100E, 'Read the current player stat, including modifiers.', 'Strength'),
    'GetBaseActorValue': ('av', True, 0x1115, 'Read the underlying player stat.', 'Strength'),
    'GetPermanentActorValue': ('av', True, 0x11EF, 'Read the permanent player stat.', 'Strength'),
    'GetHealthPercentage': ('none', True, 0x11AF, 'Read the player health fraction.', ''),
    'GetLevel': ('none', True, 0x1050, 'Read the player level.', ''),
    'SetActorValue': ('avnum', False, 0x100F, 'Set the base value of a player stat. Guard repeated changes.', 'Strength 5'),
    'ModActorValue': ('avnum', False, 0x1010, 'Modify a player stat by a signed amount. Guard repeated changes.', 'CarryWeight 5'),
    'ForceActorValue': ('avnum', False, 0x110E, 'Force a player stat to a specified value.', 'Strength 5'),
    'DamageActorValue': ('avnum', False, 0x1181, 'Apply actor-value damage.', 'Health 5'),
    'RestoreActorValue': ('avnum', False, 0x1182, 'Restore actor-value damage.', 'Health 5'),
    'GetEquipped': ('item', True, 0x10B6, 'Check whether the player has a registered item equipped.', 'ItemEditorID'),
    'EquipItem': ('item', False, 0x10EE, 'Equip a registered wearable or weapon already in the inventory.', 'ItemEditorID'),
    'UnequipItem': ('item', False, 0x10EF, 'Unequip a registered item.', 'ItemEditorID'),
}
ALIASES = {'getav':'GetActorValue','getbaseav':'GetBaseActorValue','getpermanentav':'GetPermanentActorValue',
           'setav':'SetActorValue','modav':'ModActorValue','forceav':'ForceActorValue','damageav':'DamageActorValue','restoreav':'RestoreActorValue'}
LOOKUP = {**{name.casefold():name for name in CALLS}, **ALIASES}


def matches(line):
    return bool(re.match(r'(?:Let\s+'+ID+r'\s*:=\s*)?Player\.('+ '|'.join(LOOKUP)+r')\b',line,re.I))


def parse(line,s,scope):
    if scope not in s['quests'] or not is_native(s['quests'][scope]):
        raise ValueError('Player source calls require a persistent script with a string_var or array_var declaration (NVForever Auto source mode).')
    m=re.fullmatch(r'(?:Let\s+('+ID+r')\s*:=\s*)?Player\.('+ID+r')(?:\s+(.+))?',line,re.I)
    if not m or m[2].casefold() not in LOOKUP:raise ValueError('Unsupported player source call')
    name=LOOKUP[m[2].casefold()];kind,query,_,_,_=CALLS[name];tokens=(m[3] or '').split()
    if query != (m[1] is not None):raise ValueError('Use Let NumericLocal := Player.'+name if query else 'Use Player.'+name+' as a statement')
    target=local(s,scope,m[1],NUMERIC) if query else None
    if len(tokens)!={'none':0,'av':1,'avnum':2,'item':1}[kind]:raise ValueError('Incorrect argument count for '+name)
    args=[]
    if kind.startswith('av'):
        av=next((x for x in ACTOR_VALUES if x.casefold()==tokens[0].casefold()),None)
        if av is None:raise ValueError('Unsupported actor value: '+tokens[0]+'. Choose a common SPECIAL, skill, Health, ActionPoints or CarryWeight.')
        args.append(av)
        if kind=='avnum':
            if not re.fullmatch(r'-?[0-9]{1,7}',tokens[1]):raise ValueError('Use a literal signed integer amount')
            n=int(tokens[1]);
            if abs(n)>1000000 or (name!='ModActorValue' and n<0):raise ValueError('Actor value amount out of range')
            args.append(n)
    elif kind=='item':
        from ftt.gameplay.script_inventory import resolve
        args.append(resolve(s,tokens[0]))
    return dict(kind=KIND, command=name, target=target, args=args)


def source(row,s,compiler):
    from ftt.narrative.persistent_quests import variable
    from ftt.gameplay.script_inventory import label
    scope=compiler.scope
    if set(row)!={'kind','command','target','args'} or type(row['command']) is not str or row['command'] not in CALLS or type(row['args']) is not list:raise ValueError('Invalid NVForever gameplay call')
    cmd=row['command'];kind,query,*_=CALLS[cmd];args=row['args']
    if len(args)!={'none':0,'av':1,'avnum':2,'item':1}[kind]:raise ValueError('Invalid gameplay call arguments')
    if kind=='avnum' and type(args[1]) is not int:raise ValueError('Invalid actor value amount')
    if kind.startswith('av') and type(args[0]) is not str:raise ValueError('Invalid actor value')
    if kind=='item' and type(args[0]) not in (int,str):raise ValueError('Invalid item reference')
    if query:
        _,v=variable(s,scope,row['target']);prefix='Let '+v['name']+' := '
    else:prefix=''
    line=prefix+'Player.'+cmd+(' '+(' '.join(map(str,args)) if kind!='item' else label(s,args[0])) if args else '')
    if parse(line,s,scope)!=row:raise ValueError('Invalid gameplay call types')
    compiler.ref(0x14)
    if kind=='item':compiler.ref(args[0])
    return line


# Read-only, distinct reward probe; no changes to player attributes.
EXAMPLE_DECL='short Granted\nstring_var ProbeLabel\nfloat CurrentStrength\nfloat BaseStrength\nfloat PlayerLevel'
EXAMPLE_BODY=('If Granted == 0\n    Let ProbeLabel := "Player probe"\n'
              '    Let CurrentStrength := Player.GetActorValue Strength\n'
              '    Let BaseStrength := Player.GetBaseActorValue Strength\n'
              '    Let PlayerLevel := Player.GetLevel\n'
              '    If CurrentStrength > 0 && BaseStrength > 0 && PlayerLevel > 0\n'
              '        Player.AddItem Caps001 137\n        Set Granted to 1\n    EndIf\nEndIf')
