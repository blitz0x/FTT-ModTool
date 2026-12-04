"""Project-local environmental assignments, resolved only after final master relocation.
FNV CELL/WRLD layouts: https://tes5edit.github.io/fopdoc/FalloutNV/Records/CELL.html
and WRLD.html. Original cells use the preserved source CELL, not a rebuilt record.
"""
from core import P,U,fields,record,walk

EXTERIOR={'climate':('Climate','CLMT','CNAM'),'water':('Default water','WATR','NAM2'),'lod_water':('Distant water','WATR','NAM3'),'encounter':('Encounter zone','ECZN','XEZN'),'music':('Music','MUSC','ZNAM')}
INTERIOR={'lighting':('Lighting template','LGTM','LTMP'),'encounter':('Encounter zone','ECZN','XEZN'),'acoustic':('Acoustic space','ASPC','XCAS'),'music':('Music','MUSC','XCMO')}
ORIGINAL_EXTERIOR={k:INTERIOR[k] for k in ('encounter','acoustic','music')}
WRLD_ORDER='EDID FULL XEZN WNAM PNAM CNAM NAM2 NAM3 NAM4 DNAM ICON MICO MNAM ONAM INAM DATA NAM0 NAM9 ZNAM NNAM XNAM IMPS IMPF OFST'.split()
CELL_ORDER='EDID FULL DATA XCLC XCLL IMPF LTMP LNAM XCLW XNAM XCLR XCIM XCET XEZN XCCM XCWT XOWN XRNK XCAS XCMT XCMO'.split()

def assignments(w):
    # Iterate saved data without constructing terrain for inactive exteriors.
    for slot,v in [(w.world_slot,vars(w)),*((int(k),v) for k,v in w.other_worlds.items())]:
        yield (slot,-1),v['name'],v.get('environment',{}),EXTERIOR
        for c in v['interiors']:yield (slot,c['slot']),c['name'],c.get('environment',{}),INTERIOR

    for key,a in w.original_areas.items():
        yield (-1,int(key)),a['name'],a.get('environment',{}),INTERIOR if a.get('grid') is None else ORIGINAL_EXTERIOR

def game_token(n):return f'game:{n:08X}'
def game_id(value):
    from dlc import NAMES
    if not isinstance(value,str) or not value.startswith('game:') or len(value)!=13:return None
    try:n=int(value[5:],16)
    except ValueError:return None
    return n if n>0 and n>>24 in NAMES and value==game_token(n) else None

def has_assignments(w):return any(settings for _,_,settings,_ in assignments(w))

def dependencies(w,m):
    for _,name,settings,schema in assignments(w):
        for k,v in settings.items():
            n=game_id(v)
            if n is None:continue
            e=m.entries.get(n)
            if not e or e.typ!=schema[k][1]:raise ValueError(f'{name}: missing or incompatible official environment record ({k}).')
            yield n

def resolve(value,typ,slot,existing,lookup,m):
    from ftt.projects.project_records import LOCAL_BASE
    n=game_id(value)
    if n is not None:
        e=m.entries.get(n) if m else None
        if not e or e.typ!=typ or n>>24 not in lookup:raise ValueError(f'Missing or incompatible official {typ} definition')
        return (lookup[n>>24]<<24)|(n&0xffffff)
    fid=(slot<<24)|(LOCAL_BASE+value)
    if fid not in existing or existing[fid].typ!=typ:raise ValueError(f'Missing or incompatible project {typ} definition')
    return fid

def validate(w,types=None):
    local={e.get('local') for e in w.record_registry.get('patch',{}).get('edits',[]) if e['kind'] in ('duplicate','new')}
    for _,name,settings,schema in assignments(w):
        if not isinstance(settings,dict):raise ValueError('Invalid environmental settings: '+name)
        for k,n in settings.items():
            if k not in schema or (game_id(n) is None and (type(n) is not int or n not in local or (types is not None and types.get(n)!=schema[k][1]))):
                raise ValueError(f'{name}: missing or incompatible assigned environment record ({k}). Clear the assignment before removing its record.')

def apply(nodes,w,slot,existing,lookup=None,m=None):
    from world_allocation import local_id
    from multiworld_export import Group
    from ftt.projects.project_records import LOCAL_BASE
    edits={}
    for (world,cell),name,settings,schema in assignments(w):
        if not settings:continue
        target=(slot<<24)|local_id(w,world,0x800 if cell==-1 else 0x4000+cell) if world!=-1 else ((lookup or {0:0})[cell>>24]<<24)|(cell&0xffffff)
        change={}
        for key,n in settings.items():
            _,typ,tag=schema[key];fid=resolve(n,typ,slot,existing,lookup or {0:0},m)
            change[tag]=P('<I',fid)
            if tag=='LTMP':change['LNAM']=P('<I',0x1ff)
        edits[target]=('WRLD' if cell==-1 else 'CELL',change)
    def visit(items):
        for i,node in enumerate(items):
            if isinstance(node,Group):visit(node.children);continue
            r=next(walk(node))
            if r.id not in edits:continue
            typ,change=edits.pop(r.id)
            if r.typ!=typ:raise ValueError('Environmental assignment target type mismatch')
            order=WRLD_ORDER if typ=='WRLD' else CELL_ORDER
            parts=list(fields(r.data()))
            if 'LNAM' in change and 'LNAM' in dict(parts):
                old=dict(parts)['LNAM']
                if len(old)!=4:raise ValueError('Unsupported lighting inheritance flags')
                change['LNAM']=P('<I',U('<I',old)[0]|0x1ff)
            for k,b in change.items():
                if any(t==k for t,_ in parts):parts=[(t,b if t==k else v) for t,v in parts]
                else:
                    pos=next((j for j,(t,_) in enumerate(parts) if t in order and order.index(t)>order.index(k)),len(parts));parts.insert(pos,(k,b))
            items[i]=record(r.typ,r.id,parts,r.flags,r.version)
    if edits:visit(nodes)
    if edits:raise ValueError('Assigned project location missing from published plugin')


def apply_only(blob,w,m):
    """Official-only assignments need no Record Studio registry."""
    from core import string,node_count
    from dlc import master_names
    from multiworld_export import parse,encode
    head=next(walk(blob));names=[string(b).lower() for k,b in fields(head.data()) if k=='MAST'];slot=len(names)
    lookup={s:names.index(n.lower()) for s,n in master_names(m).items() if n.lower() in names}
    nodes=parse(blob);apply(nodes,w,slot,{r.id:r for r in walk(blob) if r.id},lookup,m)
    body=b''.join(encode(n) for n in nodes[1:]);parts=[(k,P('<fII',U('<f',b)[0],node_count(body),U('<I',b,8)[0]) if k=='HEDR' else b) for k,b in fields(head.data())]
    return record('TES4',0,parts,head.flags,head.version)+body
