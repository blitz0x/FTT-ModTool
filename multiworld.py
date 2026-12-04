"""Multi-world project container. The active world's existing fields stay at the root.
Inactive worlds contain only local data. Slot zero keeps legacy FormIDs.
"""
from interiors import location_extent
from world_capacity import MAX_WORLDS, WORLD_STRIDE
from world_allocation import MAX_WORLD_SLOTS, ensure
from copy import copy, deepcopy
import math

STRIDE=WORLD_STRIDE  # decimal multiple of 100 preserves interior block/subblock labels
META={'world_slot','other_worlds','cross_links','next_world_slot','project_characters','shared_bodies','narrative','original_areas','export_exclusions','runtime_results','pbr_materials','navi_export','auto_navigation','variant_assets','global_textures','texture_packs','record_registry','map_markers','world_allocations'}

def local_data(w):return {k:v for k,v in vars(w).items() if k not in META}

def project_content(data):
    """Project identity independent of which exterior is currently open.

    This is a transient comparison view, not a new on-disk format. Nested
    records are shared read-only; callers must not mutate the result.
    """
    local={k:v for k,v in data.items() if k not in META}
    by_slot={**data.get('other_worlds',{}),str(data['world_slot']):local}
    return {'locations':{k:dict(sorted(v.items())) for k,v in sorted(by_slot.items())},
            'shared':{k:data[k] for k in sorted(META-{'world_slot','other_worlds'}) if k in data}}

def worlds(w):
    from core import World
    return {w.world_slot:w,**{int(k):World(**v,world_slot=int(k),record_registry=w.record_registry) for k,v in w.other_worlds.items()}}

def root_world(w):return worlds(w)[0]
def project_edid(w):return root_world(w).edid

def switch(w,slot):
    from core import World
    if slot==w.world_slot:return w
    if str(slot) not in w.other_worlds:raise ValueError('Unknown exterior')
    others=dict(w.other_worlds);data=others.pop(str(slot));others[str(w.world_slot)]=local_data(w)
    return World(**data,world_slot=slot,other_worlds=others,cross_links=w.cross_links,next_world_slot=w.next_world_slot,project_characters=w.project_characters,shared_bodies=w.shared_bodies,narrative=w.narrative,original_areas=w.original_areas,export_exclusions=w.export_exclusions,runtime_results=w.runtime_results,pbr_materials=w.pbr_materials,navi_export=w.navi_export,auto_navigation=w.auto_navigation,variant_assets=w.variant_assets,global_textures=w.global_textures,texture_packs=w.texture_packs,record_registry=w.record_registry,map_markers=w.map_markers,world_allocations=w.world_allocations)

def add(w,name,edid,size=1,seed=42,relief=1000,texture=0,*,size_y=None):
    from core import World
    if w.next_world_slot>=MAX_WORLD_SLOTS:raise ValueError('Extended world allocation pool exhausted.')
    slot=w.next_world_slot;new=World(name,edid,size,seed,relief,texture=texture,size_y=size_y,world_slot=slot,record_registry=w.record_registry,custom_records={k:v for k,v in w.custom_records.items() if "variant_token" in v or v.get("origin", "").startswith(w.record_registry.get("patch",{}).get("identity","never-match")+":")});new.validate_local()
    candidate=copy(w);candidate.other_worlds={**w.other_worlds,str(slot):local_data(new)};candidate.next_world_slot=slot+1
    validate(candidate);ensure(candidate);return switch(candidate,slot)

def resolve(w,key):
    from ftt.travel.door_network import resolve as local
    return local(worlds(w)[key[0]],key[1:])

def cross_pose(w,key,link,side):
    from ftt.travel.door_network import link_landing
    return link_landing(worlds(w)[key[0]],key[1:],link,side)

def validate_cross(w,m=None):
    from ftt.travel.door_network import pairs,is_door,resolve as local,link_landing
    ws=worlds(w);used=set()
    if not isinstance(w.cross_links,list):raise ValueError('Invalid cross-world connections')
    for l in w.cross_links:
        if not isinstance(l,dict):raise ValueError('Invalid cross-world connection')
        keys=[]
        for side in ('a','b'):
            key=l.get(side)
            if not isinstance(key,list) or len(key)!=3 or any(type(n)!=int for n in key) or key[0] not in ws:raise ValueError('Invalid cross-world door identity')
            key=tuple(key);v=ws[key[0]];o=local(v,key[1:]);keys.append(key)
            if not o or key in used or key[1:] in pairs(v) or o.get('link') or o.get('original_home_link') or o.get('angle_x',0) or o.get('angle_y',0):raise ValueError('Cross-world door missing, tilted or already connected')
            if m and not is_door(m,o):raise ValueError('Cross-world connections require DOOR assets')
            used.add(key)
            d=l.get('distance',160)
            if type(d) not in (int,float) or not math.isfinite(d) or not 16<=d<=2048 or type(l.get('reverse_'+side,False)) is not bool or l.get('turn_'+side,0) not in (0,180):raise ValueError('Invalid cross-world arrival settings')
            p=link_landing(v,key[1:],l,side);limit=v.size*4096 if key[1]==-1 else location_extent(v,key[1])
            if not all(map(math.isfinite,p)) or not(0<=p[0]<limit and 0<=p[1]<(v.extent[1] if key[1]==-1 else location_extent(v,key[1]))):raise ValueError('Cross-world arrival outside its location')
        if keys[0][0]==keys[1][0]:raise ValueError('Choose doors in different exteriors')

def validate(w):
    from core import World
    if type(w.world_slot)!=int or not 0<=w.world_slot<MAX_WORLD_SLOTS or type(w.next_world_slot)!=int or not w.world_slot<w.next_world_slot<=MAX_WORLD_SLOTS:raise ValueError('Invalid exterior slot')
    if not isinstance(w.other_worlds,dict) or any(not isinstance(k,str) or not k.isdecimal() or str(int(k))!=k or not 0<=int(k)<w.next_world_slot or int(k)==w.world_slot or not isinstance(v,dict) or META.intersection(v) for k,v in w.other_worlds.items()):raise ValueError('Invalid exterior collection')
    ws=worlds(w)
    if 0 not in ws:raise ValueError('Primary exterior is missing')
    names=set();custom={};gate_positions=[];moves={}
    from world_gates import gates
    for v in ws.values():
        v.validate_local()
        for _,q,_ in gates(v):
            pos=(float(q['x']),float(q['y']),float(q['z']))
            if any(cid==q['cell'] and math.dist(pos,p)<16 for cid,p in gate_positions):raise ValueError('Original-game entrances in different exteriors overlap')
            gate_positions.append((q['cell'],pos))
            for k,move in q.get('moves',{}).items():
                if k in moves and moves[k]!=move:raise ValueError('Conflicting original object moves between exteriors')
                moves[k]=move
        ids=[v.edid,v.edid+'_Arrival',v.edid+'_ArrivalMarker']+[f'{v.edid}_C{x:02}_{y:02}' for x in range(v.size) for y in range(v.height_cells)]+[c['edid'] for c in v.interiors]+[c['edid']+'_Marker' for c in v.interiors]
        for n in ids:
            if n.casefold() in names:raise ValueError('Duplicate project Editor ID: '+n)
            names.add(n.casefold())
        for k,item in v.custom_records.items():
            if k in custom and custom[k]!=item:raise ValueError('Conflicting custom object definitions between exteriors')
            custom[k]=item
    validate_cross(w)

def project_has_gates(w):
    from world_gates import has_gates
    return any(has_gates(v) for v in worlds(w).values())

def prune(w):
    from ftt.travel.door_network import resolve as local
    ws=worlds(w);w.cross_links[:]=[l for l in w.cross_links if all(k[0] in ws and local(ws[k[0]],k[1:]) is not None for k in (l['a'],l['b']))]

def connect(w,m,a,b,reverse_a=False,reverse_b=False,distance=160):
    l=dict(a=list(a),b=list(b),distance=float(distance),reverse_a=bool(reverse_a),reverse_b=bool(reverse_b));w.cross_links.append(l)
    try:validate_cross(w,m)
    except Exception:w.cross_links.pop();raise
    return l

def endpoint(w,key):
    """Cross-world destination name and incoming pose for editor overlays."""
    from ftt.travel.door_network import name
    src=(w.world_slot,*key)
    for l in w.cross_links:
        for side,other in (('a','b'),('b','a')):
            if tuple(l[side])==src:
                dst=l[other];v=worlds(w)[dst[0]]
                return (v.name if dst[1]==-1 else name(v,dst[1]),cross_pose(w,src,l,side))
    return None

def remove(w,slot):
    """Never reuse an exterior's reserved ID range after explicit deletion."""
    if slot==0:raise ValueError('The primary exterior identifies the project and cannot be removed.')
    if slot not in worlds(w):raise ValueError('Unknown exterior')
    if worlds(w)[slot].interiors:raise ValueError('Exterior shares reserved IDs with interiors; exclude the exterior instead to retain them.')
    from narrative import require_empty_location
    require_empty_location(w,slot)
    v=switch(w,0) if w.world_slot==slot else copy(w)
    v.other_worlds={k:data for k,data in v.other_worlds.items() if int(k)!=slot}
    v.cross_links=[l for l in v.cross_links if slot not in (l['a'][0],l['b'][0])]
    v.map_markers={**v.map_markers,"items":{k:d for k,d in v.map_markers.get("items",{}).items() if d["world"]!=slot}}
    v.validate();return v

def combined_graph(w,m=None):
    from collections import defaultdict,deque
    from ftt.travel.door_network import graph
    ws=worlds(w);nodes={};edges=defaultdict(list);keys={}
    def ident(slot,c):return c if slot==w.world_slot else 1000*(slot+1)+500+c
    for slot,v in sorted(ws.items()):
        ns,es,_=graph(v,m)
        for c,n in ns.items():
            k=ident(slot,c);keys[k]=(slot,c);nodes[k]=n
        for (a,b),labels in es.items():edges[tuple(sorted((ident(slot,a),ident(slot,b))))].extend(labels)
    for l in w.cross_links:edges[tuple(sorted((ident(*l['a'][:2]),ident(*l['b'][:2]))))].append('Cross-world doors')
    from ftt.travel.original_home_links import links
    from ftt.travel.travel_endpoints import home_name
    original_roots=set()
    for slot,_,c,o,l in links(w):
        k=-10000000000-l['cell'];nodes[k]=home_name(w,m,l);keys[k]=(-1,l['cell']);original_roots.add(k)
        edges[tuple(sorted((ident(slot,c['slot']),k)))].append('Home door')
    adj=defaultdict(set)
    for a,b in edges:adj[a].add(b);adj[b].add(a)
    roots={-1,*original_roots};dist={k:0 for k in roots};q=deque(sorted(roots))
    while q:
        a=q.popleft()
        for b in sorted(adj[a]):
            if b not in dist:dist[b]=dist[a]+1;q.append(b)
    return nodes,dict(edges),dist,keys
