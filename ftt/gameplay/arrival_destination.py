"""Project-private arrival references: ordinary XMarkerHeading references, not map pins.
The location picker confirms a floor point before creating an undoable reference.
"""
from interiors import extent
from world_capacity import MAX_EXTERIOR_OBJECTS, MAX_INTERIOR_OBJECTS
import math
from copy import copy,deepcopy
from ftt.gameplay.script_references import bind
from ftt.travel.map_markers import heading_base
from multiworld import worlds


def location_rows(world):
    for slot,w in sorted(worlds(world).items()):
        if not w.draft_anchor:yield f'{w.name} · Outdoor area {slot+1}',(slot,-1)
        for c in w.interiors:yield f'{c["name"]} · {w.name} (Room {c["slot"]+1}, Area {slot+1})',(slot,c['slot'])


def prepare(world,master,location,pose):
    """Return the new object and its storage location, without mutating the project."""
    slot,cell=location
    x,y,z,angle=(float(pose[k]) for k in ('x','y','offset','angle'))
    if not all(math.isfinite(v) and abs(v)<1e8 for v in (x,y,z,angle)):
        raise ValueError('Choose a valid arrival position.')
    base=heading_base(master)
    o=dict(base=base,x=x,y=y,offset=z,angle=angle%360,angle_x=0.,angle_y=0.,scale=1.,arrival_marker=True)
    key=bind(o)
    if slot==-1:
        from original_locations import validate_position,persistent_sources,include
        from original_scenery import allocate,validate
        loc=validate_position(master,cell,x,y,z,angle)
        if loc[2] is not None:persistent_sources(master,cell)
        candidate=copy(world);candidate.original_areas=deepcopy(world.original_areas);include(candidate,master,cell)
        area=candidate.original_areas[str(cell)];n=allocate(candidate)
        o['disabled']=False;area.setdefault('objects',{})[n]=o;area['next_object']=int(n)+1
        validate(candidate)
        return key,candidate.original_areas,None
    w=worlds(world).get(slot)
    if w is None:raise ValueError('This location no longer exists.')
    if cell==-1:
        if w.draft_anchor:raise ValueError('Create an outdoor area first.')
        limit=w.size*4096;objects=w.objects;capacity=MAX_EXTERIOR_OBJECTS
        o['offset']-=w.height(x,y)
    else:
        room=next((c for c in w.interiors if c['slot']==cell),None)
        if room is None:raise ValueError('This interior no longer exists.')
        limit=extent(room);objects=room['objects'];capacity=MAX_INTERIOR_OBJECTS
    if not (0<=x<limit and 0<=y<(w.extent[1] if cell==-1 else limit)):raise ValueError('Keep the arrival inside the selected location.')
    used={v['slot'] for v in objects};n=next((i for i in range(capacity) if i not in used),None)
    if n is None:raise ValueError('The location is full. Remove an unused object first.')
    o['slot']=n
    return key,objects,o


def create(app,location,pose):
    app.finish_edit()
    key,storage,o=prepare(app.world,app.game_master,location,pose)
    if o is None:
        app.snapshot_fields('Create script arrival point',shared=('original_areas',))
        app.world.original_areas=storage
    else:
        app.snapshot_scene('Create script arrival point',location[0]);storage.append(o)
    app.finish_edit()
    if getattr(app,'workflows',None):app.workflows.refresh()
    app.refresh_objects();app.request_redraw()
    return key
