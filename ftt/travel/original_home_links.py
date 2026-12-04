"""Direct original-world entrances for project interiors (optional per-door metadata)."""
from interiors import extent
import math
from multiworld import worlds,STRIDE
from ftt.travel.door_network import pairs
from ftt.travel.landing_visual import transform
from ftt.travel.arrival import explicit_landing


def links(w):
    for slot,v in worlds(w).items():
        for c in v.interiors:
            for o in c['objects']:
                if 'original_home_link' in o:yield slot,v,c,o,o['original_home_link']


def validate(w):
    seen=set();cross={tuple(l[s]) for l in w.cross_links for s in ('a','b')}
    for slot,v,c,o,l in links(w):
        if not isinstance(l,dict) or type(l.get('cell')) is not int or not isinstance(l.get('object'),str) or type(l.get('reverse',False)) is not bool:raise ValueError('Invalid original home entrance')
        key=(l['cell'],l['object']);a=w.original_areas.get(str(key[0]),{});door=a.get('objects',{}).get(key[1]);grid=a.get('grid')
        if key in seen or not door or not grid or door.get('disabled'):raise ValueError('Home entrance is missing or disabled. Remove its indoor door or restore the outdoor door.')
        if (c['slot'],o['slot']) in pairs(v) or (slot,c['slot'],o['slot']) in cross or o.get('link'):raise ValueError('Home entrance is already connected.')
        if any(d.get(k,0) for d in (o,door) for k in ('angle_x','angle_y')):raise ValueError('Home entrance doors must remain upright.')
        outside,inside=arrivals(c,o,l,door)
        if not all(map(math.isfinite,(*outside,*inside))) or not all(0<=n<extent(c) for n in inside[:2]):raise ValueError('Home door arrival is outside the interior.')
        if tuple(math.floor(n/4096) for n in outside[:2])!=tuple(grid):raise ValueError('Keep the front door and its exit inside the selected outdoor cell, or reverse its exit side.')
        seen.add(key)


def arrivals(c,o,l,door):
    outside=transform(door['x'],door['y'],door['offset'],door['angle'],-96 if l.get('reverse') else 96)
    sp=c['spawn'];inside=(*sp[:3],0.,0.,math.radians(sp[3])) if math.hypot(sp[0]-o['x'],sp[1]-o['y'])<=512 else transform(o['x'],o['y'],o['offset'],o['angle'],96)
    return explicit_landing({"landing":l.get("landing_outside")}) or outside,explicit_landing({"landing":l.get("landing_inside")}) or inside


def prune_missing(w):
    for _,_,_,o,l in links(w):
        if l['object'] not in w.original_areas.get(str(l['cell']),{}).get('objects',{}):o.pop('original_home_link',None)
