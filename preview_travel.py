"""Traversal of the exact project teleport poses used by export."""
import math
from dataclasses import dataclass
from ftt.travel.door_network import EXTERIOR,VANILLA,pairs,resolve,endpoint_landing,name,vanilla_name
from ftt.travel.landing_visual import transform
from world_gates import get,gates,gate_view,exterior_gate_object,linked_exterior_object
from ftt.travel.arrival import anchor,landing,vanilla_landing

@dataclass(frozen=True)
class Portal:
    slot:int
    obj:dict
    destination:int
    pose:tuple
    label:str
    generated:bool=False
    world_slot:int|None=None
    original_cell:int|None=None

    def z(self,w,location):
        return self.obj['offset']+(w.height(self.obj['x'],self.obj['y']) if location==EXTERIOR else 0)


def scene_key(q):
    if q.get('kind')=='mojave':return ('mojave',math.floor(q['x']/4096),math.floor(q['y']/4096))
    return ('interior',q['cell'])

def original_destination(w,location,master):
    """Resolve the actual loaded CELL, not a worldspace persistent CELL or gate slot."""
    from ftt.travel.original_travel import original_cell
    from location_sources import export_guard
    q,_=get(w,VANILLA-location)
    if not q or master is None:raise ValueError('Original destination unavailable; load game Data.')
    export_guard(master,q['cell'],q.get('cell_source'))
    key=scene_key(q)
    if key[0]=='mojave' and tuple(math.floor(v/4096) for v in vanilla_landing(q)[:2])!=key[1:]:
        raise ValueError('Mojave landing is outside the loaded gate cell; adjust it or test in game.')
    cid=original_cell(master,q)
    if cid is None:raise ValueError('Original destination cell is unavailable.')
    return cid


def original_scene(w,location,master):
    cid=original_destination(w,location,master)
    return original_cell_scene(w,cid,master)[:3]

def editable_cell_refs(w,cell_id,master):
    """Direct cell contents, source transforms and the same protection rules as World Builder."""
    from original_locations import catalog
    from vanilla_interior import load_scene,load_mojave_scene
    from original_scenery import movable_records,sources
    from multiworld import worlds
    entry=catalog(master).get(cell_id)
    if not entry:raise ValueError('Original location is unavailable.')
    label,kind,xy,_=entry;terrain=None;records={}
    if xy is None:refs,skipped=load_scene(master,cell_id,records=records,scenery=True)
    else:
        refs,skipped,mesh,obj=load_mojave_scene(master,xy,records=records,scenery=True,landscape=w.original_areas.get(str(cell_id),{}).get('landscape'));terrain=(mesh,obj)
    moves={k:v for world in worlds(w).values() for _,q,_ in gates(world) if scene_key(q)==(('mojave',*xy) if xy is not None else ('interior',cell_id)) for k,v in q.get('moves',{}).items()}
    try:
        sources(master,cell_id);allowed=movable_records(master,cell_id,refs,records)
    except ValueError:allowed={}
    baseline={o['ref']:dict(o) for o in refs};area=w.original_areas.get(str(cell_id),{});result=[]
    for o in refs:
        key=str(o['ref']);item=dict(o);item.update(moves.get(key,{}));item.update(area.get('overrides',{}).get(key,{}));item['movable']=o['ref'] in allowed and key not in moves
        result.append(item)
    result.extend(dict(o,ref=-int(k),movable=True) for k,o in area.get('objects',{}).items())
    return [dict(o,slot=2000000+i) for i,o in enumerate(result) if not o.get('disabled')],terrain,skipped,label,baseline


def original_cell_scene(w,cell_id,master):
    return editable_cell_refs(w,cell_id,master)[:4]

def original_cell_gate(w,cell_id,master):
    from original_locations import catalog
    entry=catalog(master).get(cell_id)
    if entry is None:return None
    xy=entry[2];key=('mojave',*xy) if xy is not None else ('interior',cell_id)
    return next((VANILLA-slot for slot,q,_ in gates(w) if scene_key(q)==key),None)


def portals(w,location,master=None,project=None):
    if location is None:return
    if location<=VANILLA:
        active,_=get(w,VANILLA-location)
        if not active:return
        for slot,q,arr in gates(w):
            if scene_key(q)!=scene_key(active):continue
            gw=gate_view(w,q,arr);x,y,z,a=landing(gw)
            o=dict(slot=1000000+slot,base=q['door'],x=q['x'],y=q['y'],offset=q['z'],angle=q['angle'],scale=1.)
            yield Portal(o['slot'],o,EXTERIOR,(x,y,z,0.,0.,math.radians(a)),name(w,EXTERIOR),True)
        return
    if project is not None or getattr(w,'cross_links',[]):
        from multiworld import worlds,cross_pose
        project=project if project is not None else w
        ws=worlds(project)
        for link in project.cross_links:
            for side,other in (('a','b'),('b','a')):
                src,dst=link[side],link[other]
                if src[:2]!=[w.world_slot,location]:continue
                o=resolve(w,src[1:]);dest=ws.get(dst[0]);pose=cross_pose(project,dst,link,other)
                if o and dest:yield Portal(o['slot'],o,dst[1],pose,name(dest,dst[1]),False,dst[0])
    for key,(other,link) in pairs(w).items():
        if key[0]!=location:continue
        o=resolve(w,key);pose=endpoint_landing(w,other)
        if o and pose:yield Portal(o['slot'],o,other[0],pose,name(w,other[0]))
    from ftt.travel.original_home_links import links as home_links,arrivals
    project=project if project is not None else w
    for ws,_,c,o,l in home_links(project):
        if ws!=w.world_slot or location!=c['slot']:continue
        door=project.original_areas.get(str(l['cell']),{}).get('objects',{}).get(l['object'])
        if door:
            outside,_=arrivals(c,o,l,door)
            from original_locations import title
            yield Portal(o['slot'],o,VANILLA,outside,title(master,l['cell']),original_cell=l['cell'])
    for c in w.interiors:
        for o in c['objects']:
            l=o.get('link')
            if not l:continue
            g=linked_exterior_object(c,o)
            if location==EXTERIOR:
                yield Portal(g['slot'],g,c['slot'],endpoint_landing(w,(c['slot'],o['slot'])),c['name'],True)
            elif location==c['slot']:
                pose=transform(g['x'],g['y'],w.height(g['x'],g['y'])+g['offset'],g['angle'],-l['distance'] if l.get('reverse_outside') else l['distance'],l.get('turn_outside',0))
                yield Portal(o['slot'],o,EXTERIOR,pose,name(w,EXTERIOR))
    if location==EXTERIOR:
        for slot,q,arr in gates(w):
            gw=gate_view(w,q,arr);g=exterior_gate_object(w,slot,q,arr)
            yield Portal(g['slot'],g,VANILLA-slot,vanilla_landing(q),vanilla_name(gw,master),True)


def cell_portals(project,cell_id,master):
    """Every project entrance in the actual cell, with world-qualified pick IDs."""
    from ftt.travel.original_travel import local_gates
    from multiworld import worlds
    ws=worlds(project)
    from ftt.travel.original_home_links import links as home_links,arrivals
    for slot,_,c,o,l in home_links(project):
        if l['cell']!=cell_id:continue
        door=project.original_areas.get(str(cell_id),{}).get('objects',{}).get(l['object'])
        if door:
            _,inside=arrivals(c,o,l,door);n=int(l['object']);g=dict(door,slot=n)
            yield Portal(n,g,c['slot'],inside,c['name'],False,slot)
    for world_slot,slot,_,q,arr in local_gates(project,master,cell_id):
        w=ws[world_slot];gw=gate_view(w,q,arr);x,y,z,a=landing(gw)
        o=dict(slot=1000000+world_slot*10000+slot,base=q['door'],x=q['x'],y=q['y'],offset=q['z'],angle=q['angle'],scale=1.)
        yield Portal(o['slot'],o,EXTERIOR,(x,y,z,0.,0.,math.radians(a)),name(w,EXTERIOR),True,world_slot)


def nearby(w,location,camera,eye_height,master=None,project=None,cell_id=None):
    """Require proximity and facing the door; no automatic proximity teleports."""
    choices=[];a=math.radians(camera.yaw);fx,fy=-math.sin(a),math.cos(a)
    for p in (cell_portals(project if project is not None else w,cell_id,master) if cell_id is not None else portals(w,location,master,project)):
        dx=p.obj['x']-camera.x;dy=p.obj['y']-camera.y;d=math.hypot(dx,dy)
        if d>320 or abs(camera.z-eye_height-p.z(w,location))>180:continue
        if d>32 and (dx*fx+dy*fy)/d<.45:continue
        choices.append((d,p.slot,p))
    return min(choices,key=lambda x:x[:2])[2] if choices else None
