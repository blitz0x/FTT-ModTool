"""Native reference functions with explicit subject/context validation.
Engine registry: fnv-game/src/functions/{mod,refs,objects}.rs; encoding: spec-notes/scripts.md §2.4.
No arbitrary reference IDs, no implicit subject outside attached events.
"""
import re,struct,math
ACTIONS={'Enable':(0x1021,'optional'),'Disable':(0x1022,'optional'),'SetScale':(0x113c,'scale'),'SetPos':(0x1007,'position'),'SetAngle':(0x1009,'angle')}
QUERIES={'GetDisabled':(0x1023,False),'GetScale':(0x1018,False),'GetPos':(0x1006,True),'GetAngle':(0x1008,True),'HasLoaded3D':(0x122e,False)}
# Explicit placed targets only: avoid implicit actor/quest subjects.
INTERACTIONS={'Lock':frozenset(('DOOR','CONT','TERM')), 'Unlock':frozenset(('DOOR','CONT','TERM')), 'GetLocked':frozenset(('DOOR','CONT','TERM')), 'GetLockLevel':frozenset(('DOOR','CONT','TERM')), 'SetOpenState':frozenset(('DOOR','ACTI')), 'GetOpenState':frozenset(('DOOR','ACTI')), 'Activate':frozenset(('DOOR','CONT','TERM','ACTI'))}
ACTIONS.update({'Lock':(0x1072,'lock'),'Unlock':(0x1073,'optional'),'SetOpenState':(0x10dd,'open'),'Activate':(0x100d,'activate')})
QUERIES.update({'GetLocked':(0x1005,False),'GetLockLevel':(0x1041,False),'GetOpenState':(0x109d,False)})
ACTOR_INVENTORY={'AddItem':0x1002,'RemoveItem':0x1052}
ACTIONS.update({k:(v,'item') for k,v in ACTOR_INVENTORY.items()})
INTERACTIONS.update({k:frozenset(('NPC_','CREA')) for k in (*ACTOR_INVENTORY,'GetItemCount')})
QUERIES['GetItemCount']=(0x102f,True)
# Actor values use an untagged u16 enum, not a numeric value token.
# Codes are the observed names in NVForever fnv-script/data/encodings.json.
ACTOR_CODES=dict(zip(('Strength','Perception','Endurance','Charisma','Intelligence','Agility','Luck'),range(5,12)))
ACTOR_CODES.update({'Aggression':0,'Confidence':1,'ActionPoints':12,'Health':16,'Fatigue':22,'Barter':32,'EnergyWeapons':34,'Explosives':35,'Lockpick':36,'Medicine':37,'MeleeWeapons':38,'Repair':39,'Science':40,'Guns':41,'Sneak':42,'Speech':43,'Survival':44,'Unarmed':45})
ACTOR_ACTIONS={'SetActorValue':(0x100f,'actor_value'),'ModActorValue':(0x1010,'actor_value'),'ForceActorValue':(0x110e,'actor_value'),'DamageActorValue':(0x1181,'actor_value'),'RestoreActorValue':(0x1182,'actor_value'),'SetRestrained':(0x10f3,'flag')}
ACTOR_QUERIES={'GetActorValue':(0x100e,True),'GetBaseActorValue':(0x1115,True),'GetPermanentActorValue':(0x11ef,True),'GetDead':(0x102e,False),'GetRestrained':(0x10f4,False)}
ACTOR_ENUM_QUERIES=frozenset(k for k,v in ACTOR_QUERIES.items() if v[1])
ACTIONS.update(ACTOR_ACTIONS);QUERIES.update(ACTOR_QUERIES)
INTERACTIONS.update({k:frozenset(('NPC_','CREA')) for k in (*ACTOR_ACTIONS,*ACTOR_QUERIES)})
ACTIONS['MoveTo']=(0x109e,'destination')
# Stationary placed references; no actors or inventory objects as landing points.
INTERACTIONS['MoveTo']=frozenset(('STAT','SCOL','MSTT','FURN','DOOR','ACTI','LIGH'))
KIND='Reference action'  

def match(name,table):
    return next((k for k in table if k.casefold()==name.casefold()),None)

def number(text,lo,hi):
    if not isinstance(text,str) or not re.fullmatch(r'-?(?:\d{1,10}(?:\.\d{1,10})?|\.\d{1,10})',text):raise ValueError('Use a finite decimal number.')
    v=float(text)
    if not math.isfinite(v) or not lo<=v<=hi:raise ValueError(f'Value must be between {lo} and {hi}.')
    return v

def axis(text):
    if not isinstance(text,str) or text.upper() not in ('X','Y','Z'):raise ValueError('Choose axis X, Y or Z.')
    return text.upper()

def actor_value(text):
    name=match(text,ACTOR_CODES) if isinstance(text,str) else None
    if name is None:raise ValueError('Choose a supported target actor attribute.')
    return name


def query_arg(command,text):
    if command=='GetItemCount':return text
    if command in ACTOR_ENUM_QUERIES:return actor_value(text)
    return axis(text)


def action(command,args,attached,compiler=None,subject=None):
    if not attached:raise ValueError(command+' requires a script attached to an NPC or object.')
    if command not in ACTIONS or not isinstance(args,list) or any(not isinstance(a,str) for a in args):raise ValueError('Invalid reference action.')
    if command=='MoveTo':
        if subject!='player':raise ValueError('Use Player.MoveTo with a placed destination.')
        if len(args) not in (1,4):raise ValueError('MoveTo requires a placed destination and optionally X Y Z offsets.')
        from ftt.gameplay.script_references import token
        dest=token(args[0]);offsets=[number(a,-100000,100000) for a in args[1:]]
        body=struct.pack('<H',len(args))+compiler.ref(dest)+b''.join(struct.pack('<cd',b'z',v) for v in offsets)
        return ACTIONS[command][0],body,'MoveTo '+ ' '.join([dest,*args[1:]])
    if command in INTERACTIONS and subject is None:raise ValueError('Choose an explicit placed target for '+command+'.')
    op,kind=ACTIONS[command]
    if kind=='actor_value':
        if len(args)!=2:raise ValueError(command+' requires an actor attribute and a numeric amount.')
        name=actor_value(args[0]);v=number(args[1],-1000000 if command=='ModActorValue' else 0,1000000)
        # Whole numbers are emitted as the integer value token; fractional values use f64.
        value=struct.pack('<ci',b'n',int(v)) if v.is_integer() else struct.pack('<cd',b'z',v)
        return op,struct.pack('<HH',2,ACTOR_CODES[name])+value,f'{command} {name} {args[1]}'
    if kind=='flag':
        if len(args)!=1 or args[0] not in ('0','1'):raise ValueError(command+' requires 0 or 1.')
        return op,struct.pack('<Hci',1,b'n',int(args[0])),command+' '+args[0]
    if kind=='item':
        from ftt.gameplay.script_inventory import resolve,label
        if len(args)!=2 or not re.fullmatch(r'[0-9]{1,10}',args[1]) or not 1<=int(args[1])<=2147483647:raise ValueError('Choose a registered item and positive quantity.')
        item=resolve(compiler.s,args[0]);count=int(args[1])
        return op,compiler.quest_args(item,[count]),f'{command} {label(compiler.s,item)} {count}'
    if kind in ('lock','open'):
        choices=('0','25','50','75','100','255') if kind=='lock' else ('0','1')
        if len(args)!=1 or args[0] not in choices:raise ValueError(command+' requires one of: '+', '.join(choices))
        return op,struct.pack('<Hci',1,b'n',int(args[0])),command+' '+args[0]
    if kind=='activate':
        if len(args)!=2 or args[0].casefold()!='player' or args[1]!='0':raise ValueError('Use Activate Player 0 (normal activation; bypass attached event).')
        return op,struct.pack('<H',2)+compiler.ref(0x14)+struct.pack('<ci',b'n',0),'Activate Player 0' 
    if kind=='optional':
        if args:raise ValueError(command+' takes no arguments in this editor.')
        return op,struct.pack('<H',0),command
    if kind=='scale':
        if len(args)!=1:raise ValueError('SetScale requires one scale.')
        v=number(args[0],0.1,10);return op,struct.pack('<Hcd',1,b'z',v),f'SetScale {args[0]}'
    if len(args)!=2:raise ValueError(command+' requires an axis and value.')
    a=axis(args[0]);v=number(args[1],-360,360) if kind=='angle' else number(args[1],-10000000,10000000)
    return op,struct.pack('<Hccd',2,a.encode(),b'z',v),f'{command} {a} {args[1]}'

def query(node,compiler):
    if not isinstance(node,list) or len(node)!=4:raise ValueError('Invalid reference query.')
    _,subject,command,args=node
    if (subject not in ('self','player') and not __import__('ftt.gameplay.script_references', fromlist=["*"]).PAT.fullmatch(str(subject))) or command not in QUERIES or not isinstance(args,list) or any(not isinstance(a,str) for a in args):raise ValueError('Invalid reference query.')
    if subject=='self' and not compiler.attached:raise ValueError(command+' requires an attached script; use Player.'+command+' for the player.')
    if command in INTERACTIONS and subject in ('self','player'):raise ValueError('Choose an explicit placed target for '+command+'.')
    op,has_axis=QUERIES[command]
    if len(args)!=int(has_axis):raise ValueError('Invalid query argument count.')
    if command=='GetItemCount':
        from ftt.gameplay.script_inventory import resolve
        body=struct.pack('<H',1)+compiler.ref(resolve(compiler.s,args[0]))
    elif command in ACTOR_ENUM_QUERIES:body=struct.pack('<HH',1,ACTOR_CODES[actor_value(args[0])])
    else:body=struct.pack('<Hc',1,axis(args[0]).encode()) if has_axis else b''
    return b' '+(compiler.ref(0x14 if subject=='player' else __import__('ftt.gameplay.script_references', fromlist=["*"]).token(subject)) if subject!='self' else b'')+b'X'+struct.pack('<HH',op,len(body))+body

def query_source(node,s=None):
    if len(node)!=4 or (node[1] not in ('self','player') and not __import__('ftt.gameplay.script_references', fromlist=["*"]).PAT.fullmatch(str(node[1]))) or node[2] not in QUERIES or not isinstance(node[3],list) or any(not isinstance(a,str) for a in node[3]) or len(node[3])!=int(QUERIES[node[2]][1]):raise ValueError('Invalid reference query.')
    if node[2]=='GetItemCount':
        from ftt.gameplay.script_inventory import resolve,label
        arg=label(s,resolve(s,node[3][0]))
    else:arg=query_arg(node[2],node[3][0]) if node[3] else ''
    return ('Player.' if node[1]=='player' else '' if node[1]=='self' else __import__('ftt.gameplay.script_references', fromlist=["*"]).token(node[1])+'.')+node[2]+(' '+arg if node[3] else '')
