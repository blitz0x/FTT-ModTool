"""Draft-only player home construction in a project-owned exterior."""
from world_capacity import MAX_EXTERIOR_OBJECTS
import math,re
from copy import deepcopy
from asset_browser import helper
from core import World
from edit_history import clone_world
from multiworld import switch,worlds
from interiors import new_cell,free_slot,MAX_OBJECTS
from ftt.travel.door_network import connect,validate as validate_doors,is_door,EXTERIOR


def houses(master,all_buildings=False):
    """Conservative name-based suggestions, not a general architecture catalog.

    A mesh's parent directory often says architecture/house even for kit pieces.
    Only use record names and the model filename as positive evidence.
    """
    result=[]
    residential=r'house|shack|cabin|bungalow|trailer|homestead|residence|cottage|hut'
    commercial=r'building|bldg|warehouse|barn|bunker|garage|store|shop|church|school|saloon|hotel|motel|office|factory|station'
    parts=r'wall|floor|ceiling|roof|door|window|trim|corner|stairs?|rubble|debris|interior|introom|foundation|frame|porch|sign|lod|facade|column|pillar|balcony|railing|fence|fragment|section|segment|panel|kitpiece|modular|shellpart'
    for e in master.entries.values():
        if e.typ not in ('STAT','SCOL') or not e.model or helper(e):continue
        model=e.model.replace('\\','/');stem=model.rsplit('/',1)[-1].rsplit('.',1)[0]
        hay=' '.join((e.edid,e.name,stem)).casefold()
        # Reject coded modular middle/end/corner pieces (e.g. BLD11CorIn01).
        if re.search(parts,hay) or re.search(r'(?:bld|building)\d+(?:mid|end|cor|div|int|extwall)|(?:mid|end[lr]|cor[io]|divwall)\d',hay):continue
        if re.search(residential,hay.replace('warehouse','')) or (all_buildings and re.search(commercial,hay)):
            result.append(e)
    return sorted(result,key=lambda e:(e.name or e.edid).casefold())


def placement_scale(pose):
    scale=float(pose.get('scale',1.))
    if not math.isfinite(scale) or not .01<=scale<=10:raise ValueError('Scale must be between 0.01 and 10.')
    return scale

def transform(base,pose,world=None,*,interior_extent=8192):
    x,y,z,angle=(float(pose[k]) for k in ('x','y','offset','angle'))
    scale=placement_scale(pose)
    if not all(map(math.isfinite,(x,y,z,angle))):raise ValueError('Choose a valid position.')
    limit=world.size*4096 if world else interior_extent
    if not (0<=x<limit and 0<=y<(world.extent[1] if world else limit)):raise ValueError('Keep the object inside the selected location.')
    return dict(base=base,x=x,y=y,offset=z-(world.height(x,y) if world else 0),angle=angle%360,scale=scale,angle_x=0.,angle_y=0.)


def home_interior_objects(master,objects,entrance_slot=None,remove_extra_doors=True):
    """Filter only copied door references; leave original cells and geometry alone.

    Named bathroom/restroom doors and known local stall doors are retained.
    Unknown assets and non-door records (including door frames) are untouched.
    The chosen entrance always takes priority over cleanup.
    """
    if not remove_extra_doors:return list(objects)
    from ftt.travel.door_network import is_travel_door
    result=[]
    for o in objects:
        e=master.entries.get(o['base'])
        if o['slot']!=entrance_slot and is_travel_door(e):
            filename=(e.model or '').replace('\\','/').rsplit('/',1)[-1]
            name=re.sub(r'[^a-z0-9]','',' '.join((e.edid or '',e.name or '',filename)).casefold())
            if not any(k in name for k in ('bathroom','restroom','toilet','lavatory','washroom','shower')):continue
        result.append(o)
    return result


def build_home(source,master,slot,name,house,door,layout,inside_slot=None,inside_new=None,reverse=False,original_cell=None,*,nav_result=None,remove_extra_doors=True,fast_travel=None):
    """Return a fully validated detached project; no changes until caller commits."""
    name=name.strip()
    if not name:raise ValueError('Give your home a name.')
    if slot not in worlds(source) or (original_cell is None and worlds(source)[slot].draft_anchor):raise ValueError('Choose an outdoor area first.')
    candidate=switch(World(**clone_world(vars(source))),slot)
    for o,types in ((house,('STAT','SCOL')),(door,('DOOR',))):
        e=master.entries.get(o['base'])
        if not e or e.typ not in types or not e.model:raise ValueError('A selected model is no longer available.')
    if not is_door(master,door):raise ValueError('Choose a travel entrance, not a local interactive door.')
    if any(c['name'].casefold()==name.casefold() for w in worlds(candidate).values() for c in w.interiors):raise ValueError('An indoor area already uses that name.')
    c=new_cell(candidate,name);c.update(objects=deepcopy(layout.objects),spawn=list(layout.spawn),ambient=layout.ambient)
    from interiors import expand,required_extent
    expand(c,required_extent(c['objects'],c['spawn']))
    if original_cell is None:
        for o in (house,door):candidate.objects.append(dict(o,slot=free_slot(candidate.objects,MAX_EXTERIOR_OBJECTS)))
        exterior_door=candidate.objects[-1]
    if inside_new is not None:
        inside_slot=free_slot(c['objects'],MAX_OBJECTS);c['objects'].append(dict(inside_new,slot=inside_slot))
        expand(c,max(c.get('extent',8192),required_extent(c['objects'],c['spawn'])))
    inside=next((o for o in c['objects'] if o['slot']==inside_slot),None)
    if not is_door(master,inside):raise ValueError('Choose a door inside the home.')
    c['objects']=home_interior_objects(master,c['objects'],inside_slot,remove_extra_doors)
    # Use the copied layout's original arrival when it is near the selected door.
    # Otherwise place the landing next to the selected interior door; user can adjust in Travel.
    spawn=c['spawn'];landing=None
    if math.hypot(spawn[0]-inside['x'],spawn[1]-inside['y'])<=512:
        landing=dict(zip(('x','y','z','angle'),spawn))
    candidate.interiors.append(c)
    if original_cell is None:
        connect(candidate,master,(EXTERIOR,exterior_door['slot']),(c['slot'],inside_slot),label=name,distance=96,reverse_a=reverse,landing_b=landing)
    else:
        from original_locations import checked,include,validate_position,persistent_sources
        from original_scenery import allocate,allowed_base
        if checked(master,original_cell)[2] is None:raise ValueError('Choose an original outdoor area.')
        persistent_sources(master,original_cell)
        include(candidate,master,original_cell);area=candidate.original_areas[str(original_cell)];table=area.setdefault('objects',{})
        for item in (house,door):
            validate_position(master,original_cell,item['x'],item['y'],item['offset'],item['angle'])
            if not allowed_base(master,item['base']):raise ValueError('This model cannot be placed in the original game.')
            key=allocate(candidate);table[key]=dict(item,disabled=False);area['next_object']=int(key)+1
        inside['original_home_link']=dict(cell=original_cell,object=key,reverse=bool(reverse))
    if fast_travel is not None:
        from ftt.travel.map_markers import put,home_pose,heading_base
        heading_base(master)
        put(candidate,slot,original_cell,fast_travel.get("name") or name,home_pose(candidate,door,reverse,original_cell is not None),fast_travel.get("icon",2),fast_travel.get("flags",0))
    from ftt.navigation.auto_interior_nav import seed
    note=seed(c,master,candidate)
    if nav_result is not None:nav_result.append(note)
    validate_doors(candidate,master);candidate.validate()
    return switch(candidate,source.world_slot),c['slot']
