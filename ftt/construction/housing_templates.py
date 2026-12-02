"""Copy existing interior layouts as independent project-owned objects.
No original reference IDs, scripts on references, teleport links or quest state
are copied. Reuses installed base objects, not redistributed game files.
"""
import math,re
from dataclasses import dataclass
from dlc import NAMES,SLOTS
from copy import copy
from interiors import EXTENT,MAX_OBJECTS
from asset_browser import helper
from vanilla_interior import load_scene

TYPES={'STAT','SCOL','FURN','CONT','DOOR','LIGH'}
# Suggestions use the installed CELL catalog; never guess a FormID.
STYLES=(('Small homes & cabins',r'shack|cabin|bungalow|trailer|motel|hotelroom|hotel room|rental room'),
        ('Houses & apartments',r'house|apartment|residence|homestead|farmhouse|home|safehouse|safe house'),
        ('Suites & larger spaces',r'suite|penthouse|presidential|lodge|barracks|clubhouse'))

def catalog(master):
    rows=[]
    for cid,cell in master.interiors.items():
        e=master.entries.get(cid)
        if not e or not (e.name or e.edid):continue
        # Only official canonical cells; no unresolved mod-only identities.
        if cid>>24 not in NAMES or cid in getattr(master,'location_blocked',{}):continue
        hay=f'{e.name} {e.edid}'.casefold()
        category=next((title for title,pattern in STYLES if re.search(pattern,hay)), 'Other interiors')
        name=e.name or e.edid
        rows.append((cid,name,category,e.edid))
    return sorted(rows,key=lambda r:(r[2]=='Other interiors',next((i for i,(s,_) in enumerate(STYLES) if s==r[2]),99),r[1].casefold(),r[3].casefold(),r[0]))

@dataclass
class Layout:
    objects:list
    spawn:list
    ambient:int
    skipped:int
    span:tuple
    display_name:str="Selected layout"


def copy_layout(master,cid):
    if cid not in master.interiors or cid>>24 not in NAMES or cid in getattr(master,'location_blocked',{}):raise ValueError('This original interior is no longer available.')
    # Copy official placements, not a third-party mod's changes. The active
    # game's assets remain the authoritative model library.
    source=master
    if hasattr(master,'location_sources'):
        source=copy(master);source.location_sources=[(p,ctx) for p,ctx in master.location_sources if all(n in SLOTS for n in ctx)]
    refs,skipped=load_scene(source,cid)
    selected=[];markers=[]
    for o in refs:
        e=master.entries.get(o['base'])
        if e and e.edid.lower().startswith('cocmarker') and not o.get('disabled'):markers.append(o)
        if not e or e.typ not in TYPES or helper(e) or o.get('disabled') or not (e.model or e.typ in ('LIGH','DOOR')) or not .01<=o['scale']<=10:
            skipped+=1;continue
        selected.append(o)
    if not selected or not any(master.entries[o['base']].typ in ('STAT','SCOL') for o in selected):raise ValueError('No reusable building geometry in this interior. Choose another layout.')
    if len(selected)>MAX_OBJECTS:raise ValueError(f'This interior has {len(selected)} objects; the current limit is {MAX_OBJECTS}. Choose a smaller layout.')
    xmin,xmax=min(o['x'] for o in selected),max(o['x'] for o in selected);ymin,ymax=min(o['y'] for o in selected),max(o['y'] for o in selected)
    span=(xmax-xmin,ymax-ymin)
    if max(span)>EXTENT-256:raise ValueError('This interior is too wide for the current editable area. Choose a smaller layout.')
    dx=EXTENT/2-(xmin+xmax)/2;dy=EXTENT/2-(ymin+ymax)/2
    # Use an original arrival marker if available, otherwise an approximate
    # point just inside a door. Never silently scale or rearrange the layout.
    from ftt.travel.door_network import is_door
    doors=[o for o in selected if is_door(master,o)]
    anchor=next((o for o in markers if xmin-128<=o['x']<=xmax+128 and ymin-128<=o['y']<=ymax+128),None)
    if anchor is not None:sx,sy,sz,angle=anchor['x'],anchor['y'],anchor['offset'],anchor['angle']
    elif doors:
        o=doors[0];vx=(xmin+xmax)/2-o['x'];vy=(ymin+ymax)/2-o['y'];d=math.hypot(vx,vy) or 1
        sx,sy,sz,angle=o['x']+96*vx/d,o['y']+96*vy/d,o['offset']+8,math.degrees(math.atan2(vx,vy))%360
    else:sx,sy,sz,angle=(xmin+xmax)/2,(ymin+ymax)/2,min(o['offset'] for o in selected)+8,0.
    dz=8-sz
    objects=[dict(slot=i,base=o['base'],x=o['x']+dx,y=o['y']+dy,offset=o['offset']+dz,angle=o['angle'],angle_x=o.get('angle_x',0.),angle_y=o.get('angle_y',0.),scale=o['scale']) for i,o in enumerate(selected)]
    if any(abs(o['offset'])>100000 for o in objects):raise ValueError('This interior exceeds the supported height range.')
    data=master.interiors[cid].fields().get('XCLL',b'');ambient=round(sum(data[:3])/3) if len(data)>=3 else 96
    return Layout(objects,[sx+dx,sy+dy,8.,angle],ambient,skipped,span,master.entries[cid].name or master.entries[cid].edid)
