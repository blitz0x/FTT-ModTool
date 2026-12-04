"""Native FNV CTDA checks. AND between groups, OR within a group.
https://tes5edit.github.io/fopdoc/FalloutNV/Records/Subrecords/CTDA.html
Actor value IDs: GECK Actor Value Codes (decimal).
"""
from core import P
from ftt.actors.npc_stats import SPECIAL,SKILLS,SKILL_INDEX
from ftt.actors.npc_inventory import catalog as items,item_label
from ftt.actors.npc_factions import choices as factions,valid_ref
from dlc import NAMES

AV={**dict(zip(SPECIAL,range(5,12))),**dict(zip(SKILLS,(32+i for i in SKILL_INDEX)))}
OPS={'=':0,'!=':0x20,'>':0x40,'>=':0x60,'<':0x80,'<=':0xA0}
INVERT={'=':'!=','!=':'=','>':'<=','>=':'<','<':'>=','<=':'>'}
KINDS=('Skill / SPECIAL','Inventory item','Faction membership','Quest stage','Fame','Infamy','Player level')
ITEM_TYPES={'ARMO','BOOK','MISC','WEAP','AMMO','KEYM','ALCH','NOTE','CHIP','CMNY','IMOD','FLST'}

def catalog(kind,m):
    if kind=='Visit cell':return getattr(m,'interiors',{})
    if kind=='Inventory item':return {k:r for k,r in items(m).items() if r.typ in ITEM_TYPES}
    if kind=='Faction membership':return getattr(m,'npc_factions',{})
    if kind=='Quest stage':return getattr(m,'dialogue_quests',{})
    if kind in ('Fame','Infamy'):return getattr(m,'dialogue_reputation',{})
    return {}

def choices(kind,s,m):
    if kind=='Skill / SPECIAL':return {k:k for k in AV}
    if kind=='Player level':return {'Player level':None}
    if kind=='Faction membership':return factions(s,m)
    out={f"{v['name']} | {v['edid']} · Project":k for k,v in s['quests'].items()} if kind=='Quest stage' else {}
    if kind=='Inventory item':out.update({f'{v["name"]} | {v["edid"]} · Project':k for k,v in s.get('quest_items',{}).items()})
    out.update(sorted(((item_label(n,r),n) for n,r in catalog(kind,m).items()),key=lambda x:x[0].casefold()))
    return out

def official(ref):
    if type(ref)!=int or not 0<ref<=0xffffffff or not ref&0xffffff or ref>>24 not in NAMES:raise ValueError('Invalid official condition record')

def validate_row(r,s):
    if not isinstance(r,dict) or set(r)!={'kind','ref','op','value'}:raise ValueError('Invalid dialogue condition')
    kind,ref,op,v=(r[k] for k in ('kind','ref','op','value'))
    if type(kind)!=str or kind not in KINDS or type(op)!=str or op not in OPS or type(v)!=int:raise ValueError('Invalid dialogue condition type, operator or value')
    limit=16777216
    if kind=='Skill / SPECIAL':
        if type(ref)!=str or ref not in AV:raise ValueError('Unknown actor value')
        limit=10 if ref in SPECIAL else 100
    elif kind=='Player level':
        if ref is not None:raise ValueError('Invalid player level parameter')
    elif kind=='Faction membership':
        valid_ref(ref,s);limit=1
        if op not in ('=','!='):raise ValueError('Faction membership supports = or != with 0 or 1')
    elif kind=='Quest stage':
        limit=32767
        if isinstance(ref,str):
            if ref not in s['quests']:raise ValueError('Missing project quest condition')
            if op in ('=','!=') and v not in {0,*[x['index'] for x in s['quests'][ref]['stages']]}:raise ValueError('Condition refers to an undefined project quest stage')
        else:official(ref)
    elif kind=='Inventory item' and isinstance(ref,str):
        if ref not in s.get('quest_items',{}):raise ValueError('Missing custom quest item')
    else:official(ref)
    if not 0<=v<=limit:raise ValueError(f'Condition value must be 0–{limit}')

def validate(topic,s):
    groups=topic.get('conditions',[])
    if not isinstance(groups,list) or len(groups)>64:raise ValueError('Invalid dialogue condition groups')
    for g in groups:
        if not isinstance(g,list) or not 1<=len(g)<=64:raise ValueError('Each condition group must contain 1–64 checks')
        for r in g:validate_row(r,s)

def rows(w):
    for q in (w.narrative or {}).get('quests',{}).values():
        for d in q['topics'].values():
            for g in d.get('conditions',[]):yield from g

    for d in (w.narrative or {}).get('npcs',{}).values():
        for g in d.get('companion',{}).get('conditions',[]):yield from g

def dependencies(w,m):
    if hasattr(w,'_export_dialogue_dependencies'):
        refs=w._export_dialogue_dependencies
    else:refs=required_refs(w)
    for kind,n in refs:
        if n not in catalog(kind,m):raise ValueError(f'Missing {kind} condition record {n:08X}. Load its official master or change the condition.')
    return {n for _,n in refs}

def required_refs(w):
    if hasattr(w,'_export_dialogue_dependencies'):return w._export_dialogue_dependencies
    from ftt.gameplay.script_inventory import used
    from narrative import state
    from ftt.narrative.quest_targets import used_cells
    s=state(w)
    from ftt.gameplay.alternate_start import OPENING_QUESTS
    return {(r['kind'],r['ref']) for r in rows(w) if type(r['ref'])==int} | {('Quest stage' if n in OPENING_QUESTS.values() else 'Inventory item',n) for n in used(state(w))} | {('Visit cell',d['target'][1]) for k,d in s.get('visit_cells',{}).items() if k in used_cells(s) and d['target'][0]=='original'}

def parts(topic,s,m,lookup,form):
    validate(topic,s);out=[]
    for group in topic.get('conditions',[]):
        for i,r in enumerate(group):
            kind,ref,op,v=(r[k] for k in ('kind','ref','op','value'));p2=0;run=0;target=0
            if kind=='Skill / SPECIAL':fn,p=14,AV[ref];run,target=2,0x14
            elif kind=='Player level':fn,p=80,0;run,target=2,0x14
            else:
                if isinstance(ref,str):p=form(ref)
                else:
                    if ref not in catalog(kind,m) or ref>>24 not in lookup:raise ValueError(f'Missing {kind} condition record {ref:08X}')
                    p=(lookup[ref>>24]<<24)|(ref&0xffffff)
                if kind=='Inventory item':fn=47;run,target=2,0x14
                elif kind=='Faction membership':fn=71;run,target=2,0x14
                elif kind=='Quest stage':fn=58
                else:fn=573;p2=int(kind=='Fame')
            out.append(('CTDA',P('<B3xfIIIII',OPS[op]|int(i<len(group)-1),float(v),fn,p,p2,run,target)))
    return out

def describe(r,s,m):
    ref=r['ref'];kind=r['kind']
    if kind=='Skill / SPECIAL':label=ref
    elif kind=='Player level':label='Player level'
    elif isinstance(ref,str):label=(s.get('factions',{}) if kind=='Faction membership' else s.get('quest_items',{}) if kind=='Inventory item' else s['quests']).get(ref,{}).get('name','Missing project record')
    else:label=item_label(ref,catalog(kind,m).get(ref)).split(' | ')[0]
    return f'{kind}: {label} {r["op"]} {r["value"]}'


def warnings(topic,s,m):
    out=[]
    try:validate(topic,s)
    except ValueError as exc:return [str(exc)]
    for g in topic.get('conditions',[]):
        for r in g:
            if type(r['ref'])==int and r['ref'] not in catalog(r['kind'],m):out.append(f"Missing {r['kind']} record {r['ref']:08X} in {topic['name']}")
    return out
