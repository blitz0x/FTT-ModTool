"""Stable project-owned placed reference identities and native SCRO resolution.
Constructed objects, placed project actors, and persistent official game references.
"""
import re
from uuid import uuid4
from core import fid,walk,record,fields,PERSIST,z

PREFIX='FTT_Ref_'
PAT=re.compile(r'(?:FTT_Ref_[0-9a-f]{32}|FTT_Npc_[0-9a-f]{6}|FTT_Orig_[0-9a-f]{8})',re.I)
NPC_PREFIX='FTT_Npc_'
ORIG_PREFIX='FTT_Orig_'

def token(text):
    if not isinstance(text,str) or not PAT.fullmatch(text):raise ValueError('Choose an individual placed reference using Browse.')
    prefix=next(p for p in (PREFIX,NPC_PREFIX,ORIG_PREFIX) if text.lower().startswith(p.lower()))
    return prefix+text[len(prefix):].lower()

def all_objects(w):
    from multiworld import worlds
    for slot,v in sorted(worlds(w).items()):
        for cell,location,items in [(-1,v.name+' / Exterior',v.objects)]+[(c['slot'],v.name+' / '+c['name'],c['objects']) for c in v.interiors]:
            for o in items:yield slot,cell,location,o

def bind(o):
    if 'script_uid' not in o:o['script_uid']=PREFIX+uuid4().hex
    key=token(o['script_uid'])
    if not key.startswith(PREFIX):raise ValueError('Invalid project object script identity')
    return key

def index(w):
    result={}
    for slot,cell,location,o in all_objects(w):
        if 'script_uid' not in o:continue
        key=token(o['script_uid'])
        if not key.startswith(PREFIX):raise ValueError('Invalid project object script identity')
        if key in result:raise ValueError('Duplicate placed script reference identity: '+key)
        result[key]=(slot,cell,location,o)
    for cid,area in w.original_areas.items():
        for n,o in area.get('objects',{}).items():
            if not o.get('arrival_marker'):continue
            key=token(o.get('script_uid'))
            if not key.startswith(PREFIX) or key in result:raise ValueError('Invalid or duplicate arrival reference identity: '+key)
            result[key]=(-1,int(cid),area['name'],dict(o,slot=int(n)))
    return result

def used(s):
    from ftt.narrative.quest_actions import compile_topic
    streams=[(d,None,False) for q in s['quests'].values() for d in q['topics'].values()]
    streams.extend((r,None,False) for q in s['quests'].values() for r in q['stages'] if r.get('actions'))
    streams.extend((q['script'],k,False) for k,q in s['quests'].items() if 'script' in q)
    streams.extend(({'actions':rows},None,True) for d in s['npcs'].values() for rows in d.get('events',{}).values())
    streams.extend(({'actions':rows},None,True) for d in s.get('object_events',{}).values() for rows in d['events'].values())
    return {n for topic,scope,attached in streams for n in compile_topic(topic,s,scope,attached=attached)[1].refs if isinstance(n,str) and PAT.fullmatch(n)}

def validate(w,s):
    keys=used(s)
    if not keys:return
    missing={k for k in keys if not k.startswith(ORIG_PREFIX)}-index(w).keys()-npc_index(w,s).keys()
    for k in keys:
        if k.startswith(ORIG_PREFIX):
            from ftt.narrative.dialogue_conditions import official
            official(int(k[len(ORIG_PREFIX):],16))
    if missing:raise ValueError('Script target was removed or excluded. Re-select the placed reference in Gameplay Studio: '+', '.join(sorted(missing)))

def ids(entry,form,w=None):
    from ftt.travel.door_network import ref_id
    from world_allocation import local_id
    slot,cell,_,o=entry
    if slot==-1:return form(o['slot']),None
    return form(local_id(w,slot,ref_id((cell,o['slot']))&0xffffff)),form(local_id(w,slot,0x801 if cell==-1 else 0x4000+cell))

def promote(nodes,key,entry,form,w=None):
    from multiworld_export import find_group,take_record,Group
    from world_allocation import local_id
    n,cid=ids(entry,form,w);slot,cell,_,_=entry
    if slot==-1:return # Emitted by original_scenery after narrative compilation.
    raw=take_record(nodes,n)
    if raw is None:raise ValueError('Missing exported script reference: '+key)
    r=next(walk(raw))
    if r.typ!='REFR':raise ValueError('Script target is not a placed object')
    parts=[(t,b) for t,b in fields(r.data()) if t!='EDID'];parts.insert(0,('EDID',z(key)))
    g=find_group(nodes,6,cid)
    if g is None and cell==-1:
        parent=find_group(nodes,1,form(local_id(w,slot,0x800)))
        if parent is not None:g=Group(6,fid(cid));parent.children.insert(1,g)
    if g is None:raise ValueError('Missing script target cell group')
    per=next((a for a in g.children if isinstance(a,Group) and a.kind==8),None)
    if per is None:per=Group(8,fid(cid));g.children.insert(0,per)
    per.children.append(record('REFR',n,parts,r.flags|PERSIST,r.version))

def asset_name(w,m,slot,o):
    from multiworld import worlds
    from core import string
    if o.get('arrival_marker'):return 'Player arrival point'
    e=getattr(m,'entries',{}).get(o['base'])
    if e:return e.name or e.edid or f'{o["base"]:08X}'
    item=worlds(w)[slot].custom_records.get(str(o['base']))
    if item:
        d=dict(fields(bytes.fromhex(item['raw'])))
        return string(d.get('FULL',b'')) or string(d.get('EDID',b'')) or f'{o["base"]:08X}'
    return f'{o["base"]:08X}'

def display(w,m,key,entries=None):
    if key.startswith(NPC_PREFIX):
        d=npc_index(w).get(key);return d['name']+' — project NPC' if d else 'Missing NPC target'
    if key.startswith(ORIG_PREFIX):
        row=original_index(m).get(key);return row[0]+' — '+row[1] if row else 'Missing original target'
    entry=(index(w) if entries is None else entries).get(key)
    if entry is None:return 'Missing target'
    slot,_,location,o=entry
    if o.get('arrival_marker'):return f'Arrival · {location} ({o["x"]:.0f}, {o["y"]:.0f})'
    return asset_name(w,m,slot,o)+f' #{o["slot"]} — '+location


def require_not_targeted(w,objects):
    keys={o['script_uid'] for o in objects if 'script_uid' in o}
    if keys and keys.intersection(used(__import__('narrative').state(w))):
        raise ValueError('This selection is used by a gameplay script. Remove or change the target node before deleting it.')


def asset_type(w,m,slot,o):
    from multiworld import worlds
    item=worlds(w)[slot].custom_records.get(str(o['base'])) if slot>=0 else None
    if item:return item.get('type')
    return getattr(getattr(m,'entries',{}).get(o['base']), 'typ', None)


def validate_interactions(w,s,m):
    from reference_script import INTERACTIONS
    entries=None
    def check(key,cmd):
        if not isinstance(key,str) or not PAT.fullmatch(key):return
        if cmd not in INTERACTIONS and not key.startswith(ORIG_PREFIX):return
        nonlocal entries
        if entries is None:entries=index(w)
        if isinstance(key,str) and key.startswith(ORIG_PREFIX):
            row=original_index(m).get(key)
            if not row:raise ValueError('Original script target missing, nonpersistent or overridden: '+key)
            name,_,typ,_=row
        elif isinstance(key,str) and key.startswith(NPC_PREFIX):
            name=display(w,m,key);typ='NPC_'
        else:
            if key not in entries:raise ValueError('Missing interaction target: '+str(key))
            slot,_,_,o=entries[key];typ=asset_type(w,m,slot,o);name=asset_name(w,m,slot,o)
        if cmd in INTERACTIONS and typ not in INTERACTIONS[cmd]:raise ValueError(cmd+' cannot target '+name+' ('+str(typ)+'). Choose a compatible placed object.')
    def visit(x):
        if isinstance(x,dict):
            if x.get('kind')=='Reference action':
                if x.get('command')=='MoveTo':
                    args=x.get('args',[])
                    if args:check(token(args[0]),'MoveTo')
                else:check(x.get('subject'),x.get('command'))
            for v in x.values():visit(v)
        elif isinstance(x,list):
            if len(x)==4 and x[0]=='reference_query' and isinstance(x[2],str):check(x[1],x[2])
            for v in x:visit(v)
    visit(s)


def npc_index(w,s=None):
    from narrative import state
    if s is None:s=state(w)
    return {NPC_PREFIX+format(int(k),'06x'):d for k,d in s['npcs'].items()
            if d.get('clone') and d.get('placement') and d['placement']['world']>=0}


def original_index(m,refresh=False):
    """Only existing persistent REFR/ACHR records, owned by official masters.
    Later overrides are conservatively excluded. No new original overrides are emitted.
    Cache the lightweight results on the base catalog, not project copies.
    """
    if not m:return {}
    from pathlib import Path
    import mmap
    from core import U,string,BASE_TYPES
    from dlc import SLOTS,NAMES
    from location_sources import context_for,canonical,check_sources
    base=getattr(m,'_project_base',m)
    check_sources(base)
    sources=getattr(base,'location_sources',None) or [(p,context_for(p)) for _,p in sorted(getattr(base,'sources',{0:base.path}).items())]
    stamp=tuple((str(p),Path(p).stat().st_size,Path(p).stat().st_mtime_ns) for p,_ in sources)
    cached=getattr(base,'_script_original_index',None)
    if not refresh and cached and cached[0]==stamp:return cached[1]
    result={};cell_names={};actor_names={}
    # NPC base display names are collected from each source; no mutation of the catalog.
    for p,ctx in sources:
        with Path(p).open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as buf:
            for r in _original_records(buf):
                n=canonical(r.id,ctx)
                if n is None:continue
                if r.typ in ('NPC_','CELL','WRLD','TERM'):
                    if r.flags&0x20:continue
                    d=r.fields();name=string(d.get('FULL',b'')) or string(d.get('EDID',b''))
                    if r.typ in ('NPC_','TERM'):actor_names[n]=(name,r.typ)
                    else:cell_names[n]=name
                    continue
                key=ORIG_PREFIX+format(n,'08x')
                if r.id>>24!=len(ctx)-1:
                    result.pop(key,None);continue
                if n==0x14 or r.flags&0x20 or not r.flags&PERSIST or not r.path or r.path[-1][0]!=8:continue
                d=r.fields()
                if len(d.get('NAME',b''))!=4 or len(d.get('DATA',b''))<24 or 'XMRK' in d:continue
                asset=canonical(U('<I',d['NAME'])[0],ctx)
                if asset is None:continue
                cell=next((canonical(U('<I',b)[0],ctx) for k,b in reversed(r.path) if k==6),None)
                x,y=U('<2f',d['DATA']);ed=string(d.get('EDID',b''))
                result[key]=(ed,cell,asset,r.typ,(x,y))
    out={}
    for key,(ed,cell,asset,rt,pos) in result.items():
        e=base.entries.get(asset);name,typ=(e.name or e.edid,e.typ) if e else actor_names.get(asset,('',None))
        if rt=='ACHR':typ='NPC_'
        if typ not in BASE_TYPES|{'NPC_','TERM'}:continue
        label=name or ed or key
        if ed and ed!=label:label+=' / '+ed
        loc=cell_names.get(cell) or (f'CELL {cell:08X}' if cell else 'Original game')
        out[key]=(label,loc+' · '+NAMES[int(key[len(ORIG_PREFIX):],16)>>24],typ,pos)
    base._script_original_index=(stamp,out)
    return out


def original_ids(w):
    if hasattr(w,'_export_script_original_ids'):return w._export_script_original_ids
    from narrative import state
    return {int(k[len(ORIG_PREFIX):],16) for k in used(state(w)) if k.startswith(ORIG_PREFIX)}


def validate_original(w,m):
    keys={k for k in used(__import__('narrative').state(w)) if k.startswith(ORIG_PREFIX)}
    if keys:
        missing=keys-original_index(m).keys()
        if missing:raise ValueError('Original script target missing, nonpersistent or overridden: '+', '.join(sorted(missing)))


def promote_npc(nodes,key,d,form,w=None):
    from multiworld_export import find_group,take_record,Group
    from world_allocation import local_id
    p=d['placement'];slot=p['world'];cell=p['cell'];n=form(int(key[len(NPC_PREFIX):],16)+1)
    raw=take_record(nodes,n)
    if raw is None:raise ValueError('Missing exported NPC script target: '+key)
    r=next(walk(raw))
    if r.typ!='ACHR':raise ValueError('NPC target is not a placed actor')
    cid=form(local_id(w,slot,0x801 if cell==-1 else 0x4000+cell))
    g=find_group(nodes,6,cid)
    if g is None and cell==-1:
        parent=find_group(nodes,1,form(local_id(w,slot,0x800)))
        if parent is not None:g=Group(6,fid(cid));parent.children.insert(1,g)
    if g is None:raise ValueError('Missing NPC persistent cell group')
    per=next((a for a in g.children if isinstance(a,Group) and a.kind==8),None)
    if per is None:per=Group(8,fid(cid));g.children.insert(0,per)
    # Keep the actor's existing editor ID (quest and schedule tooling may use it).
    per.children.append(record('ACHR',n,list(fields(r.data())),r.flags|PERSIST,r.version))


def _original_records(buf):
    """Scan only relevant record groups; temporary references need just headers."""
    from core import U,HEADER,Rec
    def visit(start,end,parents=()):
        i=start
        while i<end:
            if i+24>end:raise ValueError('Truncated original reference source')
            tag,n=U('<4sI',buf,i)
            if tag==b'GRUP':
                if n<24 or i+n>end:raise ValueError('Invalid original reference group')
                label,kind=U('<4si',buf,i+8)
                if kind!=0 or label in (b'CELL',b'WRLD',b'NPC_',b'TERM'):
                    yield from visit(i+24,i+n,parents+((kind,label),))
                i+=n;continue
            if i+24+n>end:raise ValueError('Invalid original reference record')
            if tag in (b'REFR',b'ACHR',b'NPC_',b'CELL',b'WRLD',b'TERM'):
                _,_,flags,form,_,ver,_=HEADER.unpack_from(buf,i)
                payload=tag not in (b'REFR',b'ACHR') or bool(flags&PERSIST and not flags&0x20)
                yield Rec(tag.decode(),form,flags,ver,bytes(buf[i+24:i+24+n]) if payload else b'',parents)
            i+=24+n
    yield from visit(0,len(buf))
