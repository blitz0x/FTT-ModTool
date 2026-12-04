"""Stable placed-door pairs, project graph, and reciprocal teleport encoding."""
from interiors import location_extent
from world_capacity import exterior_reference_id, interior_reference_id
import math
from collections import defaultdict, deque

EXTERIOR=-1
VANILLA=-3  # one existing arrival-pad route; never a placed-door identity

def resolve(w,key):
    c,s=key
    if c==EXTERIOR:return next((o for o in w.objects if o['slot']==s),None)
    cell=next((v for v in w.interiors if v['slot']==c),None)
    return next((o for o in cell['objects'] if o['slot']==s),None) if cell else None

def name(w,c):
    return ('No exterior' if w.draft_anchor else w.name+' (exterior)') if c==EXTERIOR else next((v['name'] for v in w.interiors if v['slot']==c),'Missing interior')

def door_name(m,o):
    e=m.entries.get(o['base']) if m and o else None
    return (e.name or e.edid or f'{e.id:08X}') if e else 'Missing asset'

def is_travel_door(entry):
    """A DOOR record can be local furniture, not a cell transition."""
    if not entry or entry.typ != 'DOOR':return False
    import re
    model=getattr(entry,'model','').replace('\\','/').rsplit('/',1)[-1]
    text=re.sub(r'[^a-z0-9]','',(' '.join((getattr(entry,'edid',''),getattr(entry,'name',''),model))).casefold())
    return not any(word in text for word in ('bathroomstall','toiletstall','restroomstall','showerstall','stalldoor','stallpartition'))

def is_door(m,o):
    e=m.entries.get(o['base']) if m and o else None
    return is_travel_door(e)

def rows(w,m):
    return [((c,s['slot']),s) for c,items in [(EXTERIOR,w.objects)]+[(v['slot'],v['objects']) for v in w.interiors] for s in items if is_door(m,s)]

def pairs(w):
    result={}
    for link in w.door_links:
        a,b=tuple(link['a']),tuple(link['b']);result[a]=(b,link);result[b]=(a,link)
    return result

def prune(w):
    """Called when deleting placed references; never allow a reused slot to inherit a link."""
    old=len(w.door_links)
    w.door_links[:]=[l for l in w.door_links if resolve(w,l['a']) is not None and resolve(w,l['b']) is not None]
    return old-len(w.door_links)

def arrival(w,key,d,turn=0):
    o=resolve(w,key);x,y=o['x'],o['y'];z=o.get('offset',0)+(w.height(x,y) if key[0]==EXTERIOR else 0);a=o.get('angle',0)
    from ftt.travel.landing_visual import transform
    return transform(x,y,z,a,d,turn)

def link_landing(w,key,link,side):
    from ftt.travel.arrival import explicit_landing
    manual=explicit_landing({"landing":link.get("landing_"+side)})
    if manual is not None:return manual
    d=link.get("distance",160)
    return arrival(w,key,-d if link.get("reverse_"+side) else d,link.get("turn_"+side,0))

def validate(w,m=None):
    if not isinstance(w.door_links,list):raise ValueError('Invalid door connection list')
    used=set()
    for l in w.door_links:
        if not isinstance(l,dict):raise ValueError('Invalid door connection')
        endpoints=[]
        for k in ('a','b'):
            v=l.get(k)
            if not isinstance(v,(tuple,list)) or len(v)!=2 or any(type(n)!=int for n in v):raise ValueError('Invalid door identity')
            key=tuple(v);o=resolve(w,key)
            if key in used or o is None:raise ValueError('Door connection has a missing or already linked endpoint')
            if o.get('link') or o.get('original_home_link'):raise ValueError('Door already has an entrance')
            if m and not is_door(m,o):raise ValueError('Door connection must reference actual DOOR assets')
            if o.get('angle_x',0) or o.get('angle_y',0):raise ValueError('Linked doors must remain upright')
            used.add(key);endpoints.append(key)
        if not isinstance(l.get('label',''),str) or len(l.get('label',''))>100:raise ValueError('Connection name must be at most 100 characters')
        d=l.get('distance',160)
        if type(d) not in (int,float) or not math.isfinite(d) or not 16<=d<=2048:raise ValueError('Arrival distance must be 16–2048 units; use Reverse arrival side to change direction')
        for k,key in zip(('a','b'),endpoints):
            side=l.get('reverse_'+k,False)
            if type(side)!=bool:raise ValueError('Invalid arrival side')
            turn=l.get('turn_'+k,0)
            if type(turn) not in (int,float) or turn not in (0,180):raise ValueError('Invalid landing facing')
            arr=link_landing(w,key,l,k);limit=w.size*4096 if key[0]==EXTERIOR else location_extent(w,key[0])
            if not all(map(math.isfinite,arr)) or not (0<=arr[0]<limit and 0<=arr[1]<(w.extent[1] if key[0]==EXTERIOR else limit)):raise ValueError('Arrival is outside its location; change distance or reverse that arrival side')

def connect(w,m,a,b,label='',distance=160,reverse_a=False,reverse_b=False,replace=False,turn_a=0,turn_b=0,landing_a=None,landing_b=None):
    a,b=tuple(a),tuple(b);before=list(w.door_links);old=[]
    cross={tuple(l[k][1:]) for l in getattr(w,'cross_links',[]) for k in ('a','b') if l[k][0]==getattr(w,'world_slot',0)}
    if a in cross or b in cross:raise ValueError('Door is connected to another exterior. Disconnect it in World Builder → Travel first.')
    for key in (a,b):
        o=resolve(w,key)
        if not is_door(m,o):raise ValueError('Select two placed door assets')
        old.append((o,o.get('link')))
    existing=pairs(w)
    if not replace and any(k in existing or o.get('link') for k,(o,_) in zip((a,b),old)):raise ValueError('A selected door is already connected. Disconnect it or confirm replacement.')
    try:
        w.door_links[:]=[l for l in w.door_links if a not in (tuple(l['a']),tuple(l['b'])) and b not in (tuple(l['a']),tuple(l['b']))]
        for o,_ in old:o.pop('link',None)
        item=dict(a=list(a),b=list(b),label=str(label).strip(),distance=float(distance),reverse_a=bool(reverse_a),reverse_b=bool(reverse_b));
        if turn_a:item["turn_a"]=turn_a
        if turn_b:item["turn_b"]=turn_b
        if landing_a is not None:item["landing_a"]=dict(landing_a)
        if landing_b is not None:item["landing_b"]=dict(landing_b)
        w.door_links.append(item);validate(w,m)
    except Exception:
        w.door_links[:]=before
        for o,l in old:
            if l is not None:o['link']=l
        raise
    return item

def disconnect(w,key):
    key=tuple(key);o=resolve(w,key);old=len(w.door_links)
    w.door_links[:]=[l for l in w.door_links if key not in (tuple(l['a']),tuple(l['b']))]
    if o and o.get('link'):o.pop('link');return True
    return old!=len(w.door_links)

def ref_id(key):
    c,s=key
    return exterior_reference_id(s) if c==EXTERIOR else interior_reference_id(c,s)

def teleport_fields(w,m):
    from core import P
    validate(w,m);result={}
    for l in w.door_links:
        a,b=tuple(l['a']),tuple(l['b']);d=l['distance'];result[a]=P('<I6fI',ref_id(b),*link_landing(w,b,l,'b'),0);result[b]=P('<I6fI',ref_id(a),*link_landing(w,a,l,'a'),0)
    return result

def verify(w,m,recs):
    from core import PERSIST,fid
    expected=teleport_fields(w,m);by_id={r.id:r for r in recs}
    for key,xtel in expected.items():
        r=by_id[ref_id(key)];cell=0x01000801 if key[0]==EXTERIOR else 0x01004000+key[0]
        if r.typ!='REFR' or not r.flags&PERSIST or r.fields().get('XTEL')!=xtel or r.path[-2:]!=((6,fid(cell)),(8,fid(cell))):raise ValueError('Placed door connection validation failed')

def vanilla_name(w,m=None):
    q=w.route or {}
    if q.get('kind')=='mojave':return 'Mojave exterior (vanilla)'
    e=m.entries.get(q.get("cell")) if m else None
    return ((e.name or e.edid) if e else f"CELL {q.get('cell',0):08X}")+" (vanilla)"

def graph(w,m=None):
    """Location graph; parallel doors are retained as edge labels/counts."""
    nodes={EXTERIOR:name(w,EXTERIOR),**{c['slot']:c['name'] for c in w.interiors}};edges=defaultdict(list)
    for l in w.door_links:
        a,b=sorted((l['a'][0],l['b'][0]));edges[a,b].append(l.get('label') or 'Placed doors')
    for c in w.interiors:
        for o in c['objects']:
            if o.get('link'):edges[EXTERIOR,c['slot']].append(o['link'].get('label') or 'Generated entrance')
    from world_gates import gates,gate_view
    for slot,q,a in gates(w):
        key=VANILLA-slot;nodes[key]=vanilla_name(gate_view(w,q,a),m);edges[key,EXTERIOR].append("World entrance")
    adj=defaultdict(set)
    for a,b in edges:adj[a].add(b);adj[b].add(a)
    dist={EXTERIOR:0};q=deque([EXTERIOR])
    while q:
        a=q.popleft()
        for b in sorted(adj[a]):
            if b not in dist:dist[b]=dist[a]+1;q.append(b)
    return nodes,dict(edges),dist


def endpoint_landing(w,key):
    """Incoming landing at this placed door, matching the exported XTEL."""
    p=pairs(w).get(key);o=resolve(w,key)
    if p:
        _,l=p;side='a' if tuple(l['a'])==key else 'b'
        return link_landing(w,key,l,side)
    if o and o.get('original_home_link'):
        from ftt.travel.original_home_links import arrivals
        l=o['original_home_link'];d=w.original_areas.get(str(l['cell']),{}).get('objects',{}).get(l['object'])
        c=next((c for c in w.interiors if c['slot']==key[0]),None)
        if c and d:return arrivals(c,o,l,d)[1]
    if o and o.get('link'):
        l=o['link'];return arrival(w,key,-l['distance'] if l.get('reverse_inside') else l['distance'],l.get('turn_inside',0))
    return None
