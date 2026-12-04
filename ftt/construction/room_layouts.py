"""Editable starter room shells assembled from real game static meshes.
Bounds are visual, not collision. No inferred door links or navigation.
"""
from interiors import extent
import math
import re
from itertools import product
from asset_browser import helper
from interior_assets import interior_category
from ftt.construction.construction import rotate_vertex
from interiors import EXTENT, MAX_OBJECTS

SIZES={'Compact room':384.,'Medium room':576.,'Large room':768.}
PARTS={'Floor tile':'Floors','Wall panel':'Walls','Ceiling tile':'Ceilings & roofs'}


def candidates(master,part):
    if master is None:return []
    def usable(e):
        text=(e.edid+' '+e.model).casefold()
        return e.typ=='STAT' and e.id and e.model and not helper(e) and interior_category(e)==PARTS[part] and not any(x in text for x in ('corner','broken','destroy','rubble','window','doorway','doorframe','stairs','sloped','curved','archway','bushulk','vehicle','traincar','carroof','truckroof','roofcorner','roofpeak','roofslant','rooftrim','wallfree door','walldoor','wallwin','walldock','wallgffreedoor','wallgffreewin'))
    return sorted((e for e in master.entries.values() if usable(e)),key=lambda e:(e.source.casefold()!='falloutnv.esm',(e.name or e.edid).casefold(),e.id))


def kit_key(entry):
    """Conservative kit hint from the record's piece name, not a claim of compatibility."""
    text=entry.edid.casefold()
    return re.split(r'floor|flr|wall|ceiling|ceil|roof',text,maxsplit=1)[0].strip('_- ')


def ranked_parts(master,part,related=None):
    key=kit_key(related) if related else ''
    def rank(e):
        text=(e.edid+' '+e.model).casefold()
        return (0 if key and kit_key(e)==key else 1,
                0 if any(w in text for w in ('straight','tile','intwall','intfloor','ceiling')) else 1,
                1 if any(w in text for w in ('exterior','extwall','outdoor','roof')) else 0,
                e.source.casefold()!='falloutnv.esm',e.edid.casefold(),e.id)
    return sorted(candidates(master,part),key=rank)


def check_piece(mesh,part,size):
    """Use the exact same geometry checks for suggestions and construction."""
    b=_bounds(mesh);dx,dy,dz=[hi-lo for lo,hi in b];side=SIZES[size]
    if part=='Wall panel':
        long=max(dx,dy);thick=min(dx,dy)
        if long<1 or thick>long*.45 or dz<1:raise ValueError('Choose a straight upright wall panel, not an entire room or a corner.')
        span=side/3;k=span/long;height=dz*k
        if not 120<=height<=512 or span<96:raise ValueError('The selected wall would be too short or tall for this room. Choose another wall or room size.')
    else:
        if min(dx,dy)<1 or max(dx,dy)/min(dx,dy)>1.12 or dz>min(dx,dy)*.5:raise ValueError('Choose a flat, approximately square tile for the floor or ceiling.')
        n=max(1,min(4,round(side/min(dx,dy))));k=side/n/min(dx,dy)
    if not .1<=k<=4:raise ValueError('This piece is too small or large for the selected room size. Choose another piece or room size.')
    return b


def _bounds(mesh):
    if not mesh or not mesh.vertices:raise ValueError('A selected model could not be loaded. Choose a different piece.')
    b=mesh.bounds
    if len(b)!=3 or not all(math.isfinite(v) for pair in b for v in pair) or any(hi<lo for lo,hi in b):raise ValueError('A selected model has invalid dimensions.')
    return b


def _rotated(b,angle):
    points=[rotate_vertex(p,z=angle) for p in product(*b)]
    return tuple((min(p[i] for p in points),max(p[i] for p in points)) for i in range(3))


def plan_shell(cell,master,size,parts,mesh_for):
    if cell['objects']:raise ValueError('Starter rooms require an empty interior. Nothing has been replaced.')
    if size not in SIZES or len(parts)!=3 or not all(parts[:2]):raise ValueError('Choose a room size, floor and wall panel.')
    for label,base in zip(PARTS,parts):
        if base is not None and base not in {e.id for e in candidates(master,label)}:raise ValueError(f'Choose an available {label.lower()}.')
    floor,wall,ceiling=parts;side=SIZES[size];cx,cy,z,_=cell['spawn'];surface=z-8.;span=side/3
    out=[]
    def put(base,b,x,y,h,k,angle=0,top=False):
        if not .1<=k<=4:raise ValueError('This piece is too small or large for the selected room size. Choose another piece or room size.')
        r=_rotated(b,angle);mid=[(a+c)/2 for a,c in r]
        o=dict(slot=len(out),base=base,x=x-k*mid[0],y=y-k*mid[1],offset=h-k*r[2][1 if top else 0],scale=k,angle=float(angle),angle_x=0.,angle_y=0.)
        if not (0<=o['x']<extent(cell) and 0<=o['y']<extent(cell)):raise ValueError('The room would extend outside the editable interior. Move its arrival point closer to the center.')
        if any(not 0<=o[key]+k*t<extent(cell) for key,i in (('x',0),('y',1)) for t in r[i]):raise ValueError('The room would extend outside the editable interior. Move its arrival point closer to the center.')
        out.append(o)
    def tiles(base,h,top):
        b=check_piece(mesh_for(base),'Floor tile' if top else 'Ceiling tile',size);dx,dy,dz=[hi-lo for lo,hi in b]
        n=max(1,min(4,round(side/min(dx,dy))));pitch=side/n;k=pitch/min(dx,dy)
        for i in range(n):
            for j in range(n):put(base,b,cx-side/2+(i+.5)*pitch,cy-side/2+(j+.5)*pitch,h,k,top=top)
    tiles(floor,surface,True)
    b=check_piece(mesh_for(wall),'Wall panel',size);dx,dy,dz=[hi-lo for lo,hi in b];long=max(dx,dy)
    k=span/long;height=dz*k
    # Walls follow the perimeter; leave the south center panel open for a later entrance.
    base_angle=0 if dx>=dy else 90
    for i in range(3):
        along=(i-1)*span
        put(wall,b,cx+along,cy+side/2,surface,k,base_angle)
        if i!=1:put(wall,b,cx+along,cy-side/2,surface,k,(base_angle+180)%360)
        put(wall,b,cx-side/2,cy+along,surface,k,(base_angle+90)%360)
        put(wall,b,cx+side/2,cy+along,surface,k,(base_angle+270)%360)
    if ceiling is not None:tiles(ceiling,surface+height,False)
    if len(out)>MAX_OBJECTS:raise ValueError('Room has too many objects.')
    return out
