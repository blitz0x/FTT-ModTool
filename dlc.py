"""Stable editor IDs for official DLC and local FormID translation on export."""
from pathlib import Path
import mmap

OFFICIAL=('FalloutNV.esm','DeadMoney.esm','HonestHearts.esm','OldWorldBlues.esm','LonesomeRoad.esm','GunRunnersArsenal.esm','CaravanPack.esm','ClassicPack.esm','MercenaryPack.esm','TribalPack.esm')
# 01 is reserved for the original writer's new records; 10..18 are editor-only IDs.
SLOTS={name.lower(): (0 if i==0 else 0x0f+i) for i,name in enumerate(OFFICIAL)}
NAMES={slot:name for name in OFFICIAL for slot in [SLOTS[name.lower()]]}

def find_data(path):
    p=Path(path)
    if p.is_file():
        if p.name.lower()!='falloutnv.esm':raise ValueError('Select the Data folder containing FalloutNV.esm.')
        return p.parent
    return p

def data_files(root):
    root=find_data(root)
    if not root.is_dir():raise ValueError('Data folder not found')
    return {p.name.lower():p for p in root.iterdir() if p.is_file() and p.suffix.lower()=='.esm'}

def load_data(path, profile_paths=None, report=None):
    report = report or (lambda detail: None)
    from core import Master, walk, fields, string, Entry, U, BASE_TYPES
    from ftt.actors.npc_inventory import CATEGORIES
    files=data_files(path) if profile_paths is None else {p.name.lower():p for p in profile_paths}
    if 'falloutnv.esm' not in files:raise ValueError('Data folder must contain FalloutNV.esm')
    report('Reading FalloutNV.esm base game records.')
    m=Master(files['falloutnv.esm']);m.dlc_dependencies={};m.loaded_masters=[OFFICIAL[0]];m.dlc_errors=[];m.sources={0:m.path};m.data_dir=find_data(path)
    sets=dict(m.texture_sets);links={}
    pending=[name for name in OFFICIAL[1:] if name.lower() in files]
    while pending:
        progress=False
        for name in pending[:]:
            report(f'Reading official master: {name}')
            p=files[name.lower()];slot=SLOTS[name.lower()]
            try:
                with p.open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
                    records=walk(data);head=next(records)
                    if head.typ!='TES4' or not head.flags&1:raise ValueError('Not an ESM master')
                    deps=[string(v).lower() for k,v in fields(head.data()) if k=='MAST']
                    if 'falloutnv.esm' not in deps or len(deps)!=len(set(deps)) or any(d not in SLOTS or d==name.lower() for d in deps):raise ValueError('Unsupported master dependencies')
                    dep_slots=[SLOTS[d] for d in deps]
                    if any(s not in m.sources for s in dep_slots):continue
                    table=dep_slots+[slot]
                    def canonical(n):
                        if not n:return 0
                        if n>>24>=len(table):raise ValueError(f'Invalid local FormID {n:08X}')
                        return (table[n>>24]<<24)|(n&0xffffff)
                    entries={};new_sets={};new_links={};new_lights={};new_items={};new_classes={};new_factions={};new_styles={};new_pack_names=set();new_quests={};new_reputation={}
                    for r in records:
                        if r.typ not in BASE_TYPES|{'LTEX','TXST','WATR','CLMT','LGTM','ECZN','ASPC','MUSC','CLAS','FACT','CSTY','PACK','QUST','REPU'}|set(CATEGORIES) or r.flags&0x20:continue
                        # Only new forms, not edits of other masters. Base overrides are intentionally not merged.
                        if r.id>>24!=len(deps):continue
                        i=canonical(r.id);d=r.fields()
                        if r.typ in CATEGORIES and r.path==((0,r.typ.encode()),):new_items[i]=r
                        if r.typ=='CLAS' and r.path==((0,b'CLAS'),):new_classes[i]=r
                        if r.typ=='CSTY' and r.path==((0,b'CSTY'),):new_styles[i]=r
                        if r.typ=='PACK' and r.path==((0,b'PACK'),):new_pack_names.add(string(d.get('EDID',b'')).casefold())
                        if r.typ=='QUST' and r.path==((0,b'QUST'),):new_quests[i]=r
                        if r.typ=='REPU' and r.path==((0,b'REPU'),):new_reputation[i]=r
                        if r.typ=='FACT' and r.path==((0,b'FACT'),):new_factions[i]=r
                        if r.typ not in BASE_TYPES|{'LTEX','TXST','WATR','CLMT','LGTM','ECZN','ASPC','MUSC'}:continue
                        if r.typ=='TXST':new_sets[i]=string(d.get('TX00',b''));continue
                        if r.typ=='LTEX' and len(d.get('TNAM',b''))==4:new_links[i]=canonical(U('<I',d['TNAM'])[0])
                        if r.typ=='LIGH':
                            from lighting import parse_light
                            light=parse_light(d)
                            if light:new_lights[i]=light
                        entries[i]=Entry(i,r.typ,string(d.get('EDID',b'')),string(d.get('FULL',b'')),string(d.get('MODL',b'')),name)
                    m.dialogue_quests.update(new_quests);m.dialogue_reputation.update(new_reputation);m.npc_items.update(new_items);m.npc_classes.update(new_classes);m.npc_combat_styles.update(new_styles);m.npc_factions.update(new_factions);m.narrative_edids.update(new_pack_names);m.narrative_edids.update(string(r.fields().get('EDID',b'')).casefold() for r in new_factions.values());m.entries.update(entries);m.lights.update(new_lights);sets.update(new_sets);links.update(new_links);m.dlc_dependencies[slot]=dep_slots;m.sources[slot]=p;m.loaded_masters.append(name)
            except (OSError,ValueError,StopIteration,UnicodeError, __import__('struct').error) as e:m.dlc_errors.append(f'{name}: {e}')
            pending.remove(name);progress=True
        if not progress:
            m.dlc_errors.extend(f'{n}: missing or unresolved dependencies' for n in pending);break
    for tex,link in links.items():
        path=sets.get(link,'').replace('\\','/').strip('/').lower()
        if path.endswith('.dds'):m.landscape_paths[tex]=path if path.startswith('textures/') else 'textures/'+path
    from location_sources import prepare
    paths=profile_paths if profile_paths is not None else list(m.sources.values())
    # Invalid/unsupported official sources are not used by the scene reader.
    paths=[p for p in paths if p.name.lower() not in SLOTS or SLOTS[p.name.lower()] in m.sources]
    report('Preparing location sources.')
    prepare(m,paths,report=report)
    return m

def dependencies(world,master,*,with_prefix=False):
    from landscape import paint_ids
    ids=[int(o['base']) for o in world.objects]+list(paint_ids(world))+[world.texture or master.terrain_texture or 0]
    ids.extend(v['type'] for v in world.water.values() if v['type'])
    from interiors import base_ids
    ids.extend(base_ids(world))
    from world_gates import gates
    ids.extend(int(q['door']) for _,q,_ in gates(world))
    ids.extend(int(q['cell']) for _,q,_ in gates(world))
    ids.extend(o['base'] for a in world.original_areas.values() for o in a.get('objects',{}).values())
    from ftt.actors.npc_inventory import required_ids,catalog
    for n in required_ids(world):
        if n not in catalog(master):raise ValueError(f'Inventory item {n:08X} is missing. Load its official master or remove the item.')
        ids.append(n)
    from ftt.actors.npc_stats import required_ids as class_ids,catalog as classes
    for n in class_ids(world):
        if n not in classes(master):raise ValueError(f'NPC class {n:08X} is missing. Load its official master or choose another class.')
        ids.append(n)
    from ftt.actors.npc_behavior import required_ids as style_ids,catalog as styles
    for n in style_ids(world):
        if n not in styles(master):raise ValueError(f'Combat style {n:08X} is missing. Load its official master or choose another style.')
        ids.append(n)
    from ftt.actors.npc_factions import required_ids as faction_ids,catalog as faction_catalog
    for n in faction_ids(world):
        if n not in faction_catalog(master):raise ValueError(f'Missing faction {n:08X}. Load its official master or remove the reference.')
        ids.append(n)
    from ftt.narrative.dialogue_conditions import dependencies as condition_dependencies
    ids.extend(condition_dependencies(world,master))
    from location_environment import dependencies as environment_dependencies
    ids.extend(environment_dependencies(world,master))
    from ftt.gameplay.script_references import original_ids
    ids.extend(original_ids(world))
    needed={0}
    def add(slot):
        if slot in needed:return
        if slot not in getattr(master,'dlc_dependencies',{}):raise ValueError(f'Missing official master: {NAMES.get(slot,hex(slot))}')
        for dep in master.dlc_dependencies[slot]:add(dep)
        needed.add(slot)
    from world_records import is_custom, master_slots
    from ftt.actors.actor_placement import ids as actor_ids,is_actor_id
    actors=actor_ids(world)
    for i in ids:
        if is_actor_id(i):
            if i not in actors:raise ValueError(f'Missing project actor {i:08X}')
        elif not is_custom(i):add(i>>24)
        elif str(i) not in world.custom_records:raise ValueError(f'Missing custom object {i:08X}')
    # Topological order as actually indexed, not the user's transient load order.
    ordinary=[SLOTS[n.lower()] for n in getattr(master,'loaded_masters',[OFFICIAL[0]]) if SLOTS[n.lower()] in needed]
    order,custom_prefix=master_slots(world,master,ordinary,with_prefix=True)
    # Only source-local opaque records impose a fixed prefix. Generated references
    # are canonical and can be translated into any dependency-respecting order.
    from ftt.projects.project_records import context as record_context
    prefixes=[('opaque custom records',custom_prefix),('project records',record_context(world.record_registry))]
    from location_sources import export_guard
    for _,q,_ in gates(world):
        export_guard(master,q['cell'],q.get('cell_source'))
        ctx=getattr(master,'location_contexts',{}).get(q['cell'],[0])
        prefixes.append((f'entrance CELL {q["cell"]:08X}',ctx))
    from original_scenery import contexts
    from original_locations import npc_contexts
    from itertools import chain
    for ctx in chain(contexts(world,master),npc_contexts(world,master)):
        prefixes.append(('original location CELL/WRLD records',ctx))
    from ftt.actors.placed_population import contexts as patrol_contexts
    routes=getattr(world,'_resident_patrols',world.narrative.get('resident_patrols',{}))
    prefixes.extend(('placed actor patrol',ctx) for ctx in patrol_contexts(master,routes))
    result,pinned=combine_master_tables(master,[order],prefixes)
    return (result,pinned) if with_prefix else result


def combine_master_tables(master,tables,prefixes=()):
    """Union canonical requirements; pin only genuinely source-local contexts.

    All generated references retain stable editor IDs until the final translation.
    Source-local payloads have not been remapped, so conflicting opaque prefixes
    must fail closed. Deterministic ordering is independent of the active world.
    """
    names=master_names(master)
    def describe(seq):return ', '.join(names.get(s,hex(s)) for s in seq)
    pinned=[0];owner='base game'
    needed={0}
    for table in tables:needed.update(table)
    for label,ctx in prefixes:
        ctx=list(ctx)
        if not ctx or ctx[0]!=0 or len(ctx)!=len(set(ctx)):
            raise ValueError('Invalid original master context: '+label)
        needed.update(ctx)
        short,long=sorted((pinned,ctx),key=len)
        if long[:len(short)]!=short:
            raise ValueError(f'Cannot safely preserve opaque records with incompatible master tables: {owner} ({describe(pinned)}) versus {label} ({describe(ctx)}).')
        if len(ctx)>len(pinned):pinned=ctx;owner=label
    graph={**getattr(master,'dlc_dependencies',{}),**getattr(master,'location_dependencies',{})}
    if len(needed)>=255:raise ValueError('Too many export masters')
    for s in needed:
        if s not in names or (s and s not in graph):raise ValueError('Missing export master: '+names.get(s,hex(s)))
        missing=set(graph.get(s,()))-needed
        if missing:raise ValueError(f'Missing dependencies for {names[s]}: {describe(sorted(missing))}')
    result=list(pinned)
    for i,s in enumerate(result):
        if any(d not in result[:i] for d in graph.get(s,())):
            raise ValueError('Incompatible opaque master order for '+names[s])
    preferred=[SLOTS[n.lower()] for n in getattr(master,'loaded_masters',[OFFICIAL[0]]) if n.lower() in SLOTS]
    preferred=list(dict.fromkeys(preferred+list(getattr(master,'location_master_names',{}))+sorted(needed)))
    while needed-set(result):
        s=next((s for s in preferred if s in needed and s not in result and all(d in result for d in graph.get(s,()))),None)
        if s is None:raise ValueError('Unresolvable export master dependency order: '+describe(sorted(needed-set(result))))
        result.append(s)
    return result,pinned

def master_names(master):
    return {**NAMES,**getattr(master,'location_master_names',{})}

def translate_plugin(blob,slots,custom_ids=(),names=None):
    """Translate only writer-owned known reference fields. Vanilla CELL override remains untouched."""
    from core import P,U,fid,record,group,fields,HEADER,z,walk,node_count
    if slots==[0]:return blob
    names=NAMES if names is None else names
    local={s:i for i,s in enumerate(slots)};local[1]=len(slots)
    def convert(n):
        if n==0:return 0
        if n>>24 not in local:raise ValueError(f'Unresolved plugin FormID {n:08X}')
        return (local[n>>24]<<24)|(n&0xffffff)
    def ref(b):return fid(convert(U('<I',b)[0]))+b[4:]
    def nodes(start,end):
        out=[];i=start
        while i<end:
            tag,n=U('<4sI',blob,i)
            if tag==b'GRUP':
                label,kind=U('<4si',blob,i+8)
                if kind in (1,6,7,8,9,10):label=ref(label)
                out.append(group(kind,label,nodes(i+24,i+n)));i+=n;continue
            t,_,flags,form,_,ver,_=HEADER.unpack_from(blob,i);raw=blob[i+24:i+24+n];typ=t.decode('ascii')
            if typ=='TES4':
                parts=[(k,v) for k,v in fields(raw) if k not in ('MAST','DATA')]
                for s in slots:parts.extend([('MAST',z(names[s])),('DATA',P('<Q',0))])
                raw=b''.join(__import__('core').sub(k,v) for k,v in parts)
            elif typ in ('REFR','ACHR','ACRE','LAND','NAVM') or (typ=='CELL' and form>>24==1):
                parts=[]
                for k,v in fields(raw):
                    if (typ in ('REFR','ACHR','ACRE') and k in ('NAME','XTEL')) or (typ=='REFR' and k=='XNDP' and form>>24==1) or (typ=='LAND' and k in ('BTXT','ATXT')) or (typ=='CELL' and k=='XCWT'):v=ref(v)
                    elif typ=='NAVM' and k=='DATA':v=ref(v)
                    elif typ=='NAVM' and k=='NVDP':v=b''.join(ref(v[j:j+8]) for j in range(0,len(v),8))
                    elif typ=='NAVM' and k=='NVEX':v=b''.join(v[j:j+4]+ref(v[j+4:j+10]) for j in range(0,len(v),10))
                    elif typ=='LAND' and k=='VTEX':v=b''.join(ref(v[j:j+4]) for j in range(0,len(v),4))
                    parts.append((k,v))
                raw=b''.join(__import__('core').sub(k,v) for k,v in parts)
            out.append(record(typ,convert(form),raw,flags,ver));i+=24+n
        return b''.join(out)
    result=nodes(0,len(blob));recs=list(walk(result));ids={r.id for r in recs if r.id}
    if len(ids)!=sum(bool(r.id) for r in recs) or U('<I',recs[0].fields()['HEDR'],4)[0]!=node_count(result)-1:raise ValueError('Remapped plugin validation failed')
    for r in recs:
        if r.typ in ('REFR','ACHR','ACRE'):
            d=r.fields();base=U('<I',d['NAME'])[0]
            if (base>>24>=len(slots) and (base>>24!=len(slots) or (0x01000000|(base&0xffffff)) not in custom_ids)) or ('XTEL' in d and U('<I',d['XTEL'])[0] not in ids):raise ValueError('Remapped reference invalid')
    return result
