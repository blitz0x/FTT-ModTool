"""Project-owned copies of staged base records. No writes to source plugins.
The world writer reserves the upper half of its own 24-bit object-ID range.
Stored record bytes use a documented master context, never a live load-order index.
"""
from copy import copy, deepcopy
from hashlib import sha256
from pathlib import Path
from collections import defaultdict
from core import BASE_TYPES, COMP, Rec, Entry, fields, string, U, P, fid, record, group, walk, node_count
from dlc import SLOTS, NAMES
from ftt.records.record_dependencies import layout

CUSTOM_SOURCE='Custom project objects'
PLACEABLE=BASE_TYPES & {'STAT','MSTT','ACTI','FURN','CONT','DOOR','LIGH','TERM'}
MIN_ID=0x01800000; MAX_ID=0x01ffffff
MAX_RECORDS=512; MAX_BYTES=8*1024*1024

def is_custom(n):return type(n) is int and MIN_ID<=n<=MAX_ID

def entries_used(world):
    from world_gates import gates
    return [o['base'] for o in world.objects]+[o['base'] for c in world.interiors for o in c['objects']]+[q['door'] for _,q,_ in gates(world)]

def decode(key,item):
    from records import valid_name
    if not isinstance(key,str) or not key.isdecimal() or not is_custom(int(key)) or key!=str(int(key)):raise ValueError('Invalid custom record ID')
    if not isinstance(item,dict) or item.get('type') not in PLACEABLE:raise ValueError('Unsupported custom object type')
    if not isinstance(item.get('origin'),str) or not item['origin']:raise ValueError('Invalid custom object identity')
    ctx=item.get('masters')
    if not isinstance(ctx,list) or not ctx or ctx[0]!='falloutnv.esm' or len(set(ctx))!=len(ctx) or any(n not in SLOTS for n in ctx):raise ValueError('Invalid custom object master table')
    flags=item['flags'];ver=item['version'];raw=bytes.fromhex(item['raw'])
    if type(flags)!=int or not 0<=flags<=0xffffffff or flags&(COMP|0x20) or type(ver)!=int or not 0<=ver<=65535 or len(raw)>1024*1024:raise ValueError('Invalid custom record data')
    rec=Rec(item['type'],int(key),flags,ver,raw,());parts=list(fields(raw));d=dict(parts)
    names=[b for k,b in parts if k=='EDID']
    if len(names)!=1 or not names[0].endswith(b'\0') or b'\0' in names[0][:-1]:raise ValueError('Custom object needs a unique Editor ID')
    valid_name(string(names[0]))
    if 'project_inventory_refs' in item:
        refs=item['project_inventory_refs']
        actual=sorted({U('<I',b)[0]&0xffffff for k,b in parts if k=='CNTO' and len(b)==8 and U('<I',b)[0]>>24==len(ctx)})
        if rec.typ!='CONT' or not isinstance(refs,list) or not refs or any(type(n) is not int or not 0x800<=n<0x100000 for n in refs) or refs!=actual:raise ValueError('Invalid project inventory reference mapping')
    if 'project_reference_ids' in item:
        refs=item['project_reference_ids'];actual=project_reference_ids(rec,parts,len(ctx))
        if not isinstance(refs,list) or not refs or any(type(n) is not int or not 0x800<=n<0x100000 for n in refs) or refs!=actual:raise ValueError('Invalid project object reference mapping')
    return rec,parts,d

def project_reference_ids(rec,parts,slot):
    return sorted({U('<I',b,off)[0]&0xffffff for (tag,b),mapping in zip(parts,layout(rec,parts)) for off,_ in mapping or [] if U('<I',b,off)[0] and U('<I',b,off)[0]>>24==slot})

def validate(world):
    records=world.custom_records
    if not isinstance(records,dict) or len(records)>MAX_RECORDS:raise ValueError('Invalid custom object library (maximum 512)')
    names={world.edid.casefold(),(world.edid+'_Arrival').casefold(),(world.edid+'_ArrivalMarker').casefold()}
    names.update(c['edid'].casefold() for c in world.interiors)
    names.update((c['edid']+'_Marker').casefold() for c in world.interiors)
    names.update(f'{world.edid}_C{x:02}_{y:02}'.casefold() for x in range(world.size) for y in range(world.height_cells))
    origins=set();total=0
    for k,item in records.items():
        rec,parts,d=decode(k,item);total+=len(rec.raw);name=string(d['EDID']).casefold()
        if name in names:raise ValueError('Duplicate custom object Editor ID: '+name)
        if any(str(n) not in world.record_registry.get('types',{}) for n in item.get('project_reference_ids',[])):raise ValueError('Missing project object dependency: '+name)
        if item['origin'] in origins:raise ValueError('Duplicate custom object origin')
        names.add(name);origins.add(item['origin'])
    if total>MAX_BYTES:raise ValueError('Custom object data exceeds 8 MB')
    for n in entries_used(world):
        if is_custom(n) and str(n) not in records:raise ValueError(f'Missing custom object {n:08X}; restore its definition before exporting.')

def attach(world,master):
    """Overlay the active project catalog on a read-only copy of the game catalog."""
    base=getattr(master,'_project_base',master)
    from ftt.actors.actor_placement import catalog
    actors=catalog(world.record_registry)
    if not world.custom_records and not actors:return base
    m=copy(base);m._project_base=base;m.entries=dict(base.entries);m.lights=dict(getattr(base,'lights',{}));m._original_variants=frozenset(int(k) for k,item in world.custom_records.items() if "variant_token" in item)
    existing={e.edid.casefold() for e in base.entries.values() if e.edid}
    from lighting import parse_light
    for k,item in world.custom_records.items():
        r,_,d=decode(k,item);name=string(d['EDID'])
        if r.id in m.entries or name.casefold() in existing:raise ValueError('Custom object conflicts with game data: '+name)
        m.entries[r.id]=Entry(r.id,r.typ,name,string(d.get('FULL',b'')),string(d.get('MODL',b'')),CUSTOM_SOURCE)
        if r.typ=='LIGH':
            light=parse_light(d)
            if light:m.lights[r.id]=light
    for n,e in actors.items():
        if n in m.entries or e.edid.casefold() in existing:raise ValueError("Custom actor conflicts with game data: "+e.edid)
        m.entries[n]=e
    return m

def origin_key(patch,edit):return f"{patch.data['identity']}:{edit['local']}"

def import_object(world,master,patch,index,edit):
    """Compile one staged duplicate, copy its independent record into this world.
    Reimport updates the same ID, even after renaming the object in Record Studio.
    """
    from records import Patch
    if edit.get('kind')!='duplicate':raise ValueError('Select a staged custom object (duplicate), not a modification of an existing game object.')
    row=index.by_key.get((edit['source'],edit['id']))
    if not row or row.typ not in PLACEABLE:raise ValueError('This milestone supports custom statics, movable statics, furniture, containers, doors, activators, terminals and lights.')
    data=deepcopy(patch.data);data['edits']=[deepcopy(edit)]
    # The temporary compile name is independent of the standalone patch name.
    data['name']='NVFMT_WorldTransfer';i=1
    while data['name'].lower()+'.esp' in index.sources:data['name']=f'NVFMT_WorldTransfer{i}';i+=1
    _,blob,context=Patch(data).build(index)
    base=getattr(master,'_project_base',master)
    available=getattr(base,'sources',{0:base.path})
    for n in context:
        if n not in SLOTS or SLOTS[n] not in available:raise ValueError('Custom object requires an unavailable or third-party master: '+n)
        if Path(available[SLOTS[n]]).resolve()!=index.sources[n].path.resolve():raise ValueError('Reload Game Assets using the same game Data folder: '+n)
    recs=list(walk(blob));r=recs[1]
    if len(recs)!=2 or r.typ!=row.typ or r.id>>24!=len(context):raise ValueError('Unexpected custom object compilation result')
    origin=origin_key(patch,edit)
    prior=next((int(k) for k,v in world.custom_records.items() if v['origin']==origin),None)
    # Stable across project undo/redo and repeated imports; never aliases a different object.
    baseid=prior if prior is not None else MIN_ID + (int.from_bytes(sha256(origin.encode()).digest()[:4],'little')%0x700000)
    if prior is None and str(baseid) in world.custom_records:raise ValueError('Custom object ID collision. Duplicate the template again to allocate a new identity.')
    item=dict(type=r.typ,origin=origin,masters=list(context),flags=r.flags,version=r.version,raw=r.raw.hex())
    if str(baseid) in world.narrative.get('object_events',{}):
        from object_events import eligible
        if not eligible(item):raise ValueError('Clear attached object events before importing an inherited script or changing the object type.')
    temp=copy(world);temp.custom_records={**world.custom_records,str(baseid):item};validate(temp)
    overlay=attach(temp,base)
    from dlc import dependencies
    # Validate the combined master layout before making any project changes.
    slots=dependencies(temp,overlay);build_groups(temp,slots)
    return baseid,item

def master_slots(world,master,ordinary,*,with_prefix=False):
    if not world.custom_records:return (ordinary,[0]) if with_prefix else ordinary
    required=set(ordinary);pinned=[0]
    available=getattr(master,'sources',{0:master.path})
    for key,item in world.custom_records.items():
        rec,parts,_=decode(key,item);ctx=[SLOTS[n] for n in item['masters']]
        if any(s not in available for s in ctx):raise ValueError('Missing required game file for '+string(rec.fields()['EDID']))
        required.update(ctx)
        if any(m is None for m in layout(rec,parts)):
            short,long=sorted((pinned,ctx),key=len)
            if long[:len(short)]!=short:raise ValueError('Custom objects have incompatible master tables with opaque fields; use compatible templates or separate world projects.')
            pinned=long
    order=pinned+list(dict.fromkeys(s for n in getattr(master,'loaded_masters',['FalloutNV.esm']) for s in [SLOTS[n.lower()]] if s in required and s not in pinned))
    if set(order)!=required:raise ValueError('Unresolved custom master dependency')
    for i,s in enumerate(order):
        if any(dep not in order[:i] for dep in getattr(master,'dlc_dependencies',{}).get(s,[])):raise ValueError('Inconsistent custom master dependency order')
    return (order,pinned) if with_prefix else order

def build_groups(world,slots):
    """Compile snapshots for the final master table; opaque bytes are never guessed."""
    from records import ORDER
    bytype=defaultdict(list);lookup={s:i for i,s in enumerate(slots)}
    for k,item in sorted(world.custom_records.items(),key=lambda kv:int(kv[0])):
        r,parts,_=decode(k,item);old=[SLOTS[n] for n in item['masters']];new=[]
        for (tag,b),mapping in zip(parts,layout(r,parts)):
            if mapping is None:
                if slots[:len(old)]!=old:raise ValueError('Cannot safely remap opaque custom object field: '+tag)
            else:
                data=bytearray(b)
                for offset,_ in mapping:
                    n=U('<I',b,offset)[0]
                    if not n:continue
                    if n>>24==len(old) and ((n&0xffffff) in item.get('project_reference_ids',[]) or (r.typ=='CONT' and tag=='CNTO' and offset==0 and (n&0xffffff) in item.get('project_inventory_refs',[]))):
                        from ftt.projects.project_records import LOCAL_BASE
                        data[offset:offset+4]=fid((len(slots)<<24)|(LOCAL_BASE+(n&0xffffff)))
                        continue
                    if n>>24>=len(old) or old[n>>24] not in lookup:raise ValueError('Unresolved custom object reference: '+tag)
                    data[offset:offset+4]=fid((lookup[old[n>>24]]<<24)|(n&0xffffff))
                b=bytes(data)
            new.append((tag,b))
        bytype[r.typ].append(record(r.typ,(len(slots)<<24)|(r.id&0xffffff),new,r.flags,r.version))
    if set(bytype)-set(ORDER):raise ValueError('Unknown custom record group')
    return b''.join(group(0,t,*bytype[t]) for t in ORDER if t in bytype)

def merge(blob,world,slots):
    if not world.custom_records:return blob
    head=next(walk(blob));body=build_groups(world,slots)+blob[24+len(head.raw):];out=[]
    for k,b in fields(head.data()):
        if k=='HEDR':b=P('<fII',U('<f',b)[0],node_count(body),max(U('<I',b,8)[0],max(int(n)&0xffffff for n in world.custom_records)+1))
        out.append((k,b))
    result=record('TES4',0,out,head.flags,head.version)+body
    records=list(walk(result));ids={r.id for r in records if r.id}
    if len(ids)!=sum(bool(r.id) for r in records) or U('<I',records[0].fields()['HEDR'],4)[0]!=node_count(result)-1:raise ValueError('Custom object plugin validation failed')
    expected={(len(slots)<<24)|(int(n)&0xffffff) for n in world.custom_records}
    if not expected<=ids:raise ValueError('Missing exported custom object definition')
    from ftt.actors.actor_placement import ids
    expected.update((len(slots)<<24)|(n&0xffffff) for n in ids(world))
    for r in records:
        if r.typ in ('REFR','ACHR','ACRE'):
            n=U('<I',r.fields()['NAME'])[0]
            if n>>24==len(slots) and n not in expected:raise ValueError('Unresolved custom object placement')
    return result
