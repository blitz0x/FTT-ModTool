"""Project-owned Record Studio registry, using the existing conservative codecs.

The saved draft is authoritative. Placeable definitions are materialized into the
legacy world catalogs for compatibility; all other records compile into the
same plugin. Source digests and master contexts remain checked by Patch.build.
"""
from copy import copy, deepcopy
from pathlib import Path
from hashlib import sha256
from core import P,U,fields,walk,record,group,node_count,string
from records import Patch,Index,ORDER
from dlc import SLOTS
from world_records import PLACEABLE, MIN_ID, origin_key, entries_used

LOCAL_BASE=0x700000
LOCAL_LIMIT=0x800000


def draft(registry):
    return Patch(deepcopy(registry['patch'])) if registry else Patch()


def validate(registry):
    if registry=={}:return
    if not isinstance(registry,dict) or registry.get('version')!=1:raise ValueError('Unsupported project record registry')
    p=registry.get('patch');ctx=registry.get('context')
    if not isinstance(p,dict) or p.get('version')!=1 or not isinstance(p.get('identity'),str) or not p['identity'] or not isinstance(p.get('edits'),list) or not p['edits']:raise ValueError('Invalid project records')
    if not isinstance(ctx,list) or not ctx or ctx[0]!='falloutnv.esm' or len(set(ctx))!=len(ctx) or any(n not in SLOTS for n in ctx):raise ValueError('Invalid project record master context')
    if type(p.get('next_id')) is not int or not 0x800<=p['next_id']<=LOCAL_LIMIT-LOCAL_BASE:raise ValueError('Project record ID space exhausted')
    seen=set()
    for e in p['edits']:
        if not isinstance(e,dict) or e.get('kind') not in ('duplicate','override','global','new'):raise ValueError('Invalid project record edit')
        if e['kind']=='new':
            from ftt.records.record_defaults import parts
            parts(e.get('type'),e.get('preset_version'))
            if not isinstance(e.get('changes'),dict):raise ValueError('Invalid creation preset changes')
        key=('override',tuple(e.get('identity',()))) if e['kind']=='override' else ('local',e.get('local'))
        if key in seen or (key[0]=='local' and (type(key[1]) is not int or not 0x800<=key[1]<p['next_id'])):raise ValueError('Invalid or duplicate project record identity')
        seen.add(key)
    if 'types' in registry:
        types=registry['types'];expected={str(e['local']) for e in p['edits'] if 'local' in e}
        if not isinstance(types,dict) or set(types)!=expected or any(not isinstance(t,str) or len(t)!=4 for t in types.values()):raise ValueError('Invalid project record type index')
    if 'catalog' in registry:
        catalog=registry['catalog']
        if not isinstance(catalog,dict) or any(not isinstance(k,str) or not isinstance(v,list) or len(v)!=2 or any(not isinstance(a,str) for a in v) for k,v in catalog.items()):raise ValueError('Invalid project record catalog')


def context(registry):
    validate(registry)
    return [SLOTS[n] for n in registry['context']] if registry else [0]


def official_paths(master):
    base=getattr(master,'_project_base',master)
    return {Path(p).name.lower():Path(p).resolve() for p in getattr(base,'sources',{0:base.path}).values()}


def compile_draft(p,index,master):
    if not p.data['edits']:return [],[]
    # Internal name does not become the final project plugin name.
    p=Patch(deepcopy(p.data));p.data['name']='FTT_ProjectRecordBuild'
    while p.data['name'].lower()+'.esp' in index.sources:p.data['name']+='X'
    _,blob,ctx=p.build(index);available=official_paths(master)
    for n in ctx:
        if n not in SLOTS or n not in available or available[n]!=index.sources[n].path.resolve():
            raise ValueError('Project records currently require the same official game/DLC sources as World Builder: '+n)
    return list(walk(blob))[1:],list(ctx)


def _placed(v,n):
    return n in entries_used(v) or any(o.get('base')==n for a in v.original_areas.values() for o in a.get('objects',{}).values())


def prepare(world,master,index,p):
    """Prepare a detached transaction; never mutate the live project on failure."""
    from multiworld import worlds,local_data
    from world_records import validate as validate_objects,attach
    from dlc import combine_master_tables
    p=Patch(deepcopy(p.data));old=world.record_registry
    if old and old['patch']['identity']!=p.data['identity']:raise ValueError('Cannot replace the active record registry with a different draft')
    records,ctx=compile_draft(p,index,master)
    registry={'version':1,'patch':p.data,'context':ctx,'types':{str(r.id&0xffffff):r.typ for r in records if r.id>>24==len(ctx)},'catalog':{f'{ctx[r.id>>24] if r.id>>24<len(ctx) else "project"}:{r.id&0xffffff}':[r.typ,string(r.fields().get('EDID',b''))] for r in records}} if records else {}
    validate(registry)
    old_identity=old.get('patch',{}).get('identity',p.data['identity'])
    prefix=old_identity+':'
    # Compile each placeable once, preserving legacy imported IDs by origin.
    known={}
    for v in worlds(world).values():
        for k,item in v.custom_records.items():
            origin=item['origin']
            if origin in known and known[origin]!=int(k):raise ValueError('Conflicting custom record identities across exteriors')
            known[origin]=int(k)
    local_edits={e['local']:e for e in p.data['edits'] if e['kind']=='duplicate'}
    materialized={}
    for r in records:
        if r.id>>24!=len(ctx) or r.typ not in PLACEABLE or (r.id&0xffffff) not in local_edits:continue
        e=local_edits[r.id&0xffffff];origin=origin_key(p,e)
        n=known.get(origin,MIN_ID+int.from_bytes(sha256(origin.encode()).digest()[:4],'little')%0x600000)
        if str(n) in materialized:raise ValueError('Project object ID collision; create a new template copy.')
        materialized[str(n)]=dict(type=r.typ,origin=origin,masters=ctx,flags=r.flags,version=r.version,raw=r.raw.hex())
        from world_records import project_reference_ids
        refs=project_reference_ids(r,list(fields(r.data())),len(ctx))
        if refs:materialized[str(n)]['project_reference_ids']=refs
        if r.typ=='CONT':
            local_refs=[U('<I',b)[0]&0xffffff for k,b in fields(r.data()) if k=='CNTO' and len(b)==8 and U('<I',b)[0]>>24==len(ctx)]
            if local_refs:materialized[str(n)]['project_inventory_refs']=sorted(set(local_refs))
    candidate=copy(world);candidate.record_registry=registry;candidate.other_worlds=dict(world.other_worlds)
    for slot,v in worlds(world).items():
        v=copy(v);v.original_areas=world.original_areas
        retained={k:item for k,item in v.custom_records.items() if not item['origin'].startswith(prefix)}
        for k,item in v.custom_records.items():
            if k not in retained and k not in materialized:
                if _placed(v,int(k)) or k in world.narrative.get('object_events',{}):raise ValueError('Record is still placed or used by gameplay: '+string(dict(fields(bytes.fromhex(item['raw'])))['EDID']))
                if 'variant_token' in item:raise ValueError('Manage this variant in Asset Studio before removing its record.')
        for k,item in materialized.items():
            if k in retained and retained[k]!=item:raise ValueError('Project object ID collision; create a new template copy.')
            if k in world.narrative.get('object_events',{}):
                from object_events import eligible
                if not eligible(item):raise ValueError('Clear attached gameplay events before changing this object.')
        v.custom_records={**retained,**materialized};v.record_registry=registry
        from ftt.actors.actor_placement import validate as validate_actors
        validate_actors(v);validate_objects(v);attach(v,master)
        if slot==world.world_slot:candidate.custom_records=v.custom_records
        else:candidate.other_worlds[str(slot)]=local_data(v)
    from location_environment import validate as validate_environment
    validate_environment(candidate,{r.id&0xffffff:r.typ for r in records if r.id>>24==len(ctx)})
    from ftt.actors.npc_inventory import validate_project as validate_inventory_links
    validate_inventory_links(candidate,{r.id&0xffffff:r.typ for r in records if r.id>>24==len(ctx)})
    from ftt.actors.npc_record_links import validate as validate_actor_links
    validate_actor_links(candidate,{r.id&0xffffff:r.typ for r in records if r.id>>24==len(ctx)})
    from ftt.gameplay.script_inventory import validate_project as validate_script_records
    validate_script_records(candidate)
    # Check all existing opaque custom-record contexts against the new registry.
    prefixes=[('project records',context(registry))]
    for v in worlds(candidate).values():
        for k,item in v.custom_records.items():
            from world_records import decode
            from ftt.records.record_dependencies import layout
            r,parts,_=decode(k,item)
            if any(x is None for x in layout(r,parts)):prefixes.append(('custom object',[SLOTS[n] for n in item['masters']]))
    combine_master_tables(master,[],prefixes)
    return candidate


def merge_into(blob,w,m):
    """Compile only records not already emitted by the world-object adapter."""
    from multiworld import worlds
    from multiworld_export import parse,merge,encode,Group
    registry=w.record_registry;validate(registry)
    if not registry:
        from location_environment import apply_only
        return apply_only(blob,w,m)
    paths=official_paths(m);ctx=registry['context']
    if any(n not in paths for n in ctx):raise ValueError('Missing official master for project records')
    # Re-index the installed official sources in game order. Patch.build checks
    # winning overrides, source digests and original master contexts.
    order=list(dict.fromkeys([n.lower() for n in getattr(m,'loaded_masters',[]) if n.lower() in paths]+list(paths)))
    index=Index([paths[n] for n in order]);p=draft(registry);recs,actual=compile_draft(p,index,m)
    if actual!=ctx:raise ValueError('Project record master context changed; reopen and save the record changes.')
    from ftt.actors.npc_inventory import validate_project as validate_inventory_links
    validate_inventory_links(w,{r.id&0xffffff:r.typ for r in recs if r.id>>24==len(ctx)})
    from ftt.actors.npc_record_links import validate as validate_actor_links
    validate_actor_links(w,{r.id&0xffffff:r.typ for r in recs if r.id>>24==len(ctx)})
    head=next(walk(blob));final_ctx=[string(b).lower() for k,b in fields(head.data()) if k=='MAST']
    if final_ctx[:len(ctx)]!=ctx:raise ValueError('Cannot safely merge project records with incompatible master indices.')
    slot=len(final_ctx);nodes=parse(blob);existing={r.id:r for r in walk(blob) if r.id};names={string(r.fields()['EDID']).casefold() for r in existing.values() if 'EDID' in r.fields()};nextid=U('<I',head.fields()['HEDR'],8)[0]
    copies={item['origin']:int(k) for v in worlds(w).values() for k,item in v.custom_records.items()}
    for r in recs:
        local=r.id>>24==len(ctx);obj=r.id&0xffffff
        if local and r.typ in PLACEABLE:
            origin=f"{p.data['identity']}:{obj}"
            if origin not in copies or ((slot<<24)|(copies[origin]&0xffffff)) not in existing:raise ValueError('Missing materialized project object; re-save its definition.')
            continue
        new=(slot<<24)|(LOCAL_BASE+obj) if local else r.id
        if new in existing:raise ValueError(f'Conflicting record edits from multiple studios: {new:08X}')
        name=string(r.fields().get('EDID',b'')).casefold()
        if local and name and name in names:raise ValueError('Duplicate project Editor ID: '+name)
        if name:names.add(name)
        if local:nextid=max(nextid,(new&0xffffff)+1)
        parts=list(fields(r.data()))
        from ftt.records.record_dependencies import layout
        mapped=[]
        for (k,b),offsets in zip(parts,layout(r,parts)):
            data=bytearray(b)
            for off,types in offsets or []:
                n=U('<I',b,off)[0]
                if n>>24==len(ctx):data[off:off+4]=P('<I',(slot<<24)|(LOCAL_BASE+(n&0xffffff)))
            mapped.append((k,bytes(data)))
        parts=mapped
        raw=record(r.typ,new,parts,r.flags,r.version)
        if r.typ=='INFO':
            if len(r.path)!=2 or r.path[0]!=(0,b'DIAL') or r.path[1][0]!=7:raise ValueError('Invalid dialogue response group.')
            merge(nodes,[Group(0,b'DIAL',[Group(7,r.path[1][1],[raw])])])
        else:merge(nodes,[Group(0,r.typ.encode(),[raw])])
        existing[new]=r
    from location_environment import apply as apply_environment
    from dlc import master_names
    lookup={s:final_ctx.index(n.lower()) for s,n in master_names(m).items() if n.lower() in final_ctx}
    apply_environment(nodes,w,slot,existing,lookup,m)
    # Validate local collection targets against the final merged plugin, including materialized containers.
    from ftt.records.record_lists import all_specs
    final_ids=set(existing)
    for r in walk(b''.join(encode(n) for n in nodes[1:])):
        from environment_schema import reference_layout as env_layout
        for k,b in fields(r.data()):
            for off,types in env_layout(r.typ,k,b) or []:
                target=U('<I',b,off)[0]
                if target and target>>24==slot and target not in final_ids:raise ValueError(f'Unresolved project environment target: {target:08X}')
        for spec in all_specs(r.typ):
            if spec.env_mode:continue
            for k,b in fields(r.data()):
                if k==spec.tag and len(b)==spec.size:
                    target=U('<I',b,spec.offset)[0]
                    if target>>24==slot and target not in final_ids:raise ValueError(f'Unresolved project collection target: {target:08X}')
    from ftt.actors.actor_placement import verify_export,apply_zones
    apply_zones(nodes,w,slot,existing,lookup,m)
    verify_export(walk(b''.join(encode(n) for n in nodes[1:])),slot,registry)
    body=b''.join(encode(n) for n in sorted(nodes[1:],key=lambda n:ORDER.index(n.label.decode()) if isinstance(n,Group) and n.kind==0 and n.label.decode() in ORDER else len(ORDER)))
    parts=[(k,P('<fII',U('<f',b)[0],node_count(body),nextid) if k=='HEDR' else b) for k,b in fields(head.data())]
    return record('TES4',0,parts,head.flags,head.version)+body
