"""Independent companion role: actor-local Waiting slot, native teammate calls,
actor-specific dialogue and conditional PACKs. No GECK or extender dependency.
Format references: fopdoc FalloutNV PACK/CTDA, mod.gib.me/fonv/functions.html,
NVForever spec-notes/scripts.md 2.1–2.5. Adds actor-specific responses to supported original follower-wheel topics.
"""
from copy import deepcopy
from core import P,U,fid,record,z,string,fields
from records import textbytes,valid_name

DEFAULTS={
    'recruit':('Would you like to come with me?','Sure. Lead the way.'),
    'wait':('Wait here.','I will be here.'),
    'follow':('Let\'s get moving.','Right behind you.'),
    'trade':('Let me see your equipment.','Of course.'),
    'dismiss':('We should part ways.','All right. See you around.'),
}
IDS=('quest','follow_package','wait_package','home_package',*DEFAULTS)

def defaults():return {'distance':256,'lines':{k:list(v) for k,v in DEFAULTS.items()}}

def validate(d,identity=None,s=None):
    r=d.get('companion')
    if r is None:return
    if not d.get('clone') or d.get('merchant') is not None:raise ValueError('Companions must be independent project NPCs without a merchant role')
    if not isinstance(r,dict) or set(r)-{'conditions'}!={'distance','lines',*IDS}:raise ValueError('Invalid companion configuration')
    if type(r['distance']) is not int or not 64<=r['distance']<=1024:raise ValueError('Follow distance must be 64–1024 game units')
    if not isinstance(r['lines'],dict) or set(r['lines'])!=set(DEFAULTS):raise ValueError('Missing companion dialogue')
    for line in r['lines'].values():
        if not isinstance(line,list) or len(line)!=2 or any(not isinstance(x,str) or not x.strip() for x in line):raise ValueError('Enter both companion dialogue lines')
        for x in line:textbytes(x)
    for k in IDS:
        if not isinstance(r[k],str) or not r[k].isdecimal():raise ValueError('Invalid companion record identity')
        if identity:identity(r[k])
    if d.get('companion_slots') is not True or not isinstance(d.get('event_script_id'),str):raise ValueError('Missing companion actor script slot')
    if s is not None:
        from ftt.narrative.dialogue_conditions import validate as validate_conditions
        validate_conditions(r,s)
    valid_name(d['edid']+'_REF')

def configure(d,s,config):
    from narrative import allocate
    old=d.get('companion',{})
    if config is None:d.pop('companion',None);return
    r=deepcopy(config)
    for k in IDS:r[k]=old[k] if k in old else allocate(s)
    if 'event_script_id' not in d:d['event_script_id']=allocate(s)
    d['companion_slots']=True
    d['companion']=r;validate(d,s=s)

def waiting_condition(actor_ref,value,slot=1):
    # GetScriptVariable(reference, variable slot 1), run on subject.
    return P('<B3xfIIIII',0,float(value),53,actor_ref,slot,0,0)

def package_parts(r,kind,ref,long_id=None):
    from narrative import condition,empty_script
    typ=1 if kind in ('follow_package','long_package') else 12
    suffix={'follow_package':'Follow','wait_package':'Wait','home_package':'Home','long_package':'Far'}[kind]
    # Wait near the current location; home near editor placement. Keep services off.
    specific=0 if typ==1 else 3
    parts=[('EDID',z('FTT_Companion_'+str(long_id if kind=='long_package' else r[kind])+'_'+suffix)),('PKDT',P('<IBxHH2x',0,typ,0,specific))]
    if typ==12:parts.append(('PLDT',P('<IIi',2 if kind=='wait_package' else 3,0,128)))
    parts.append(('PSDT',P('<bbbbI',-1,-1,0,-1,0)))
    if typ==1:parts.append(('PTDT',P('<iiif',0,0x14,(min(2048,r['distance']*2) if kind=='long_package' else r['distance']),0.)))
    parts.append(('CTDA',condition(454,0,int(kind!='home_package'))))
    if kind!='home_package':parts.append(('CTDA',waiting_condition(ref,int(kind=='wait_package'))))
    if long_id is not None and typ==1:parts.append(('CTDA',waiting_condition(ref,int(kind=='long_package'),3)))
    parts.extend([('IDLF',b'\0'),('IDLC',bytes(4)),('IDLT',P('<f',0.))])
    for event in ('POBA','POEA','POCA'):parts.extend([(event,b''),('INAM',fid(0)),*empty_script(),('TNAM',fid(0))])
    return parts

def result_parts(kind,ref,edid):
    from ftt.gameplay.native_script import CompiledResult
    # Explicit placed actor reference, not the NPC base. Remote integer slot 1.
    prefix=P('<HH',0x1c,1);code=b'';src=[]
    def call(op,command,value=None):
        nonlocal code
        body=b'' if value is None else P('<Hci',1,b'n',value)
        code+=prefix+P('<HH',op,len(body))+body
        src.append(edid+'.'+command+('' if value is None else ' '+str(value)))
    if kind=='trade':call(4552,'OpenTeammateContainer',1)
    else:
        waiting=int(kind=='wait');expr=b' '+str(waiting).encode('ascii');body=P('<cHcHH',b'r',1,b's',1,len(expr))+expr
        code+=P('<HH',0x15,len(body))+body;src.append(f'Set {edid}.Waiting to {waiting}')
        if kind in ('recruit','dismiss'):call(4549,'SetPlayerTeammate',int(kind=='recruit'))
        call(4190,'EvaluatePackage')
    result=CompiledResult(code,(ref,))
    return [('SCHR',result.header),('SCDA',code),('SCTX','\r\n'.join(src).encode('ascii')),('SCRO',fid(ref))]

WHEEL_TOPICS={'wait':'followerswait','follow':'followersletsgo','trade':'followerstrade'}
EXTRA_WHEEL={
    'aggressive':('FollowersTacticsCombatAggressive','I will take the initiative.'),
    'passive':('FollowersTacticsCombatPassive','I will follow your lead.'),
    'far':('FollowersTacticsDistanceLong','I will give you some room.'),
    'near':('FollowersTacticsDistanceDefault','I will stay close.'),
    'ranged':('FollowersTacticsCombatRanged','I will use ranged weapons.'),
    'melee':('FollowersTacticsCombatMelee','I will fight up close.'),
}
WHEEL_VARIABLES=('Waiting','FollowerSwitchAggressive','IsFollowingLong','CombatStyleRanged')
# Dedicated export-only range 0x800000–0xbfffff. Eight records per stable NPC
# narrative key (0xe00000–0xefffff, even), distinct from project records,
# world allocations, narrative and character variants. No project mutation.
def wheel_id(key,index):
    from narrative import START,LIMIT
    key=int(key)
    if not START<=key<LIMIT or (key-START)%2 or not 0<=index<8:raise ValueError('Invalid wheel record identity')
    return 0x800000+8*((key-START)//2)+index

def tactics_result(kind,ref,edid):
    from ftt.gameplay.native_script import CompiledResult
    slot,val={'aggressive':(2,1),'passive':(2,0),'far':(3,1),'near':(3,0),'ranged':(4,1),'melee':(4,0)}[kind]
    expr=b' '+str(val).encode('ascii');body=P('<cHcHH',b'r',1,b's',slot,len(expr))+expr
    code=P('<HH',0x15,len(body))+body;src=f'Set {edid}.{WHEEL_VARIABLES[slot-1]} to {val}';refs=[ref]
    prefix=P('<HH',0x1c,1)
    if kind in ('far','near'):
        code+=prefix+P('<HH',4190,0);src+='\r\n'+edid+'.EvaluatePackage'
    if kind in ('ranged','melee'):
        style=0xC80B6 if kind=='ranged' else 0x33DE3
        refs.append(style);args=P('<HcH',1,b'r',2);code+=prefix+P('<HH',4273,len(args))+args
        src+='\r\n'+edid+'.SetCombatStyle '+('FollowersCombatStyleRanged' if kind=='ranged' else 'FollowersCombatStyleMelee')
    result=CompiledResult(code,tuple(refs))
    return [('SCHR',result.header),('SCDA',code),('SCTX',src.encode('ascii')),*[('SCRO',fid(r)) for r in refs]]


def wheel_topic(m,kind):
    wanted=WHEEL_TOPICS.get(kind) or EXTRA_WHEEL.get(kind,(None,))[0]
    if wanted:wanted=wanted.casefold()
    if not wanted:return None
    quests=getattr(m,'dialogue_quests',{})
    for r in getattr(m,'dialogue_topics',{}).values():
        if r.id>>24 or string(r.fields().get('EDID',b'')).casefold()!=wanted:continue
        for tag,q in fields(r.data()):
            if tag!='QSTI' or len(q)!=4:continue
            quest=quests.get(U('<I',q)[0])
            if quest and string(quest.fields().get('EDID',b'')).casefold()=='vnpcfollowers':return r,quest.id
        # Some masters associate a topic only through its INFO records. Exact
        # base-master EDID is sufficient: the wheel resolves this same EDID.
        return r,None
    return None

def emit(d,key,form,m,add,add_name,s,lookup):
    from multiworld_export import Group
    from narrative import condition,empty_script
    r=d['companion'];ver=getattr(m,'version',15);actor=form(key);ref=form(int(key)+1);qid=form(r['quest']);pre='FTT_Companion_'+format(int(key),'06X')
    if not d.get('placement'):raise ValueError('Place companion '+d['name']+' before publishing.')
    add_name({'edid':pre+'_Quest'});add('QUST',[record('QUST',qid,[('EDID',z(pre+'_Quest')),('DATA',P('<BB2xf',1,50,0.))],0,ver)])
    for kind in DEFAULTS:
        tid=form(r[kind]);iid=form(int(r[kind])+1);prompt,response=r['lines'][kind];ed=pre+'_'+kind
        wheel=wheel_topic(m,kind);line_qid=qid
        if wheel:
            original,_vanilla_quest=wheel;tid=original.id;line_qid=qid
            # Copy topic metadata; the final narrative pass adds private quest links.
            # New INFOs use the custom NPC quest, never vanilla quest conditions.
            # Identical topic overrides merge across multiple companions.
            dial=record('DIAL',tid,list(fields(original.data())),original.flags & ~0x40000,original.version)
        else:
            add_name({'edid':ed});dial=record('DIAL',tid,[('EDID',z(ed)),('QSTI',fid(qid)),('FULL',textbytes(prompt)),('PNAM',P('<f',50.)),('DATA',bytes((0,2)))],0,ver)
        info=[('DATA',P('<BBH',0,0,int(kind in ('recruit','dismiss','wait','follow')))),('QSTI',fid(line_qid)),('TPIC',fid(tid)),('PNAM',fid(0)),('TRDT',P('<Ii4xB3xIB3x',0,0,1,0,0)),('NAM1',textbytes(response)),('NAM2',b'\0'),('CTDA',condition(72,actor,1)),('CTDA',condition(454,0,int(kind!='recruit')))]
        if kind=='recruit':
            from ftt.narrative.dialogue_conditions import parts as condition_parts
            info.extend(condition_parts(r,s,m,lookup,form))
        if kind in ('wait','follow'):info.append(('CTDA',waiting_condition(ref,int(kind=='follow'))))
        info.extend([*empty_script(),('NEXT',b''),*result_parts(kind,ref,d['edid']+'_REF'),('ANAM',fid(actor))]);add('DIAL',[dial,Group(7,fid(tid),[record('INFO',iid,info,0,ver)])])
    # The engine selects these original topics from the wheel, independent of
    # the private conversation. Existing authored lines and recordings retain IDs.
    long_id=wheel_id(key,6) if wheel_topic(m,'far') and wheel_topic(m,'near') else None
    for i,(kind,(_,response)) in enumerate(EXTRA_WHEEL.items()):
        wheel=wheel_topic(m,kind)
        if not wheel:continue
        if kind in ('ranged','melee') and (0xC80B6 if kind=='ranged' else 0x33DE3) not in getattr(m,'npc_combat_styles',{}):continue
        if kind in ('far','near') and long_id is None:continue
        original,_vanilla_quest=wheel;tid=original.id;line_qid=qid;iid=form(wheel_id(key,i))
        dial=record('DIAL',tid,list(fields(original.data())),original.flags & ~0x40000,original.version)
        info=[('DATA',P('<BBH',0,0,0)),('QSTI',fid(line_qid)),('TPIC',fid(tid)),('PNAM',fid(0)),('TRDT',P('<Ii4xB3xIB3x',0,0,1,0,0)),('NAM1',textbytes(response)),('NAM2',b'\0'),('CTDA',condition(72,actor,1)),('CTDA',condition(454,0,1)),*empty_script(),('NEXT',b''),*tactics_result(kind,ref,d['edid']+'_REF'),('ANAM',fid(actor))]
        add('DIAL',[dial,Group(7,fid(tid),[record('INFO',iid,info,0,ver)])])
    packages=[]
    for kind in ('follow_package','wait_package','home_package',*(['long_package'] if long_id is not None else [])):

        if kind=='home_package' and d.get('schedule'):continue
        parts=package_parts(r,kind,ref,long_id);pid=form(long_id if kind=='long_package' else r[kind]);add_name({'edid':parts[0][1][:-1].decode('ascii')});add('PACK',[record('PACK',pid,parts,0,ver)]);packages.append(('PKID',fid(pid)))
    return packages


def link_wheel_quests(nodes):
    from multiworld_export import Group
    names=set(WHEEL_TOPICS.values()) | {v[0].casefold() for v in EXTRA_WHEEL.values()}
    top=next((n for n in nodes if isinstance(n,Group) and n.kind==0 and n.label==b'DIAL'),None)
    if top is None:return
    groups={g.label:g for g in top.children if isinstance(g,Group) and g.kind==7}
    from core import walk
    for i,raw in enumerate(top.children):
        if isinstance(raw,Group):continue
        r=next(walk(raw))
        if r.typ!='DIAL' or r.id>>24 or string(r.fields().get('EDID',b'')).casefold() not in names:continue
        g=groups.get(fid(r.id))
        if g is None:continue
        parts=list(fields(r.data()));known={v for k,v in parts if k=='QSTI'};new=[]
        for child in g.children:
            if isinstance(child,Group):continue
            info=next(walk(child));q=info.fields().get('QSTI')
            if info.typ=='INFO' and q and q not in known:known.add(q);new.append(('QSTI',q))
        if new:
            # The quest collection precedes QSTR / FULL and may contain INFC/INFX.
            end=next((j for j,(k,v) in enumerate(parts) if k in ('QSTR','FULL','PNAM','TDUM','DATA')),len(parts))
            parts[end:end]=new
            top.children[i]=record('DIAL',r.id,parts,r.flags & ~0x40000,r.version)
