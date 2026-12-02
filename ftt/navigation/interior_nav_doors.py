"""Read-only project-wide interior door navigation diagnostics, not native export."""
from dataclasses import dataclass
from copy import deepcopy
from collections import defaultdict
from ftt.navigation.interior_navigation import height, regions, signature, unpack_draft

HEIGHT_TOLERANCE=32.0

@dataclass(frozen=True)
class Endpoint:
    key:tuple
    name:str
    position:tuple|None

@dataclass(frozen=True)
class Link:
    label:str
    a:Endpoint
    b:Endpoint
    excluded:bool=False

@dataclass(frozen=True)
class Landing:
    endpoint:Endpoint
    status:str
    triangle:int|None=None
    region:int|None=None
    surface_z:float|None=None

@dataclass(frozen=True)
class Result:
    link:Link
    a:Landing
    b:Landing
    status:str


def snapshot(world):
    """Detach only linked interior records and resolved endpoint poses, not terrain/assets."""
    from multiworld import worlds
    from ftt.travel.door_network import link_landing, endpoint_landing
    from export_selection import location_key,connection_excluded
    from ftt.travel.landing_visual import transform
    ws=worlds(world);off=set(world.export_exclusions);links=[];cells={}
    names={(s,c['slot']):c['name'] for s,w in ws.items() for c in w.interiors}
    def ep(key,pose):
        s,c,o=key;name=names.get((s,c),ws[s].name+' (exterior)')
        return Endpoint(tuple(key),f'{name} · door {o}',tuple(pose[:3]) if pose is not None else None)
    def add(a,b,label,key):
        if a.key[1]==b.key[1]==-1:return
        excluded=key in off or (connection_excluded(world,key) if key.startswith("home:") else any(location_key(*e.key[:2]) in off for e in (a,b)))
        links.append(Link(label,a,b,excluded))
    for s,w in ws.items():
        for l in w.door_links:
            a,b=l['a'],l['b']
            add(ep((s,*a),link_landing(w,a,l,'a')),ep((s,*b),link_landing(w,b,l,'b')),l.get('label') or 'Placed doors',f'pair:{s}:{a[0]}:{a[1]}')
        for c in w.interiors:
            for o in c['objects']:
                if o.get('link'):
                    k=(c['slot'],o['slot']);l=o['link'];x,y=l['x'],l['y'];pose=transform(x,y,w.height(x,y)+l['offset'],l['angle'],-l['distance'] if l.get('reverse_outside') else l['distance'],l.get('turn_outside',0))
                    outside=Endpoint((s,-1,o['slot']),f'{w.name} (generated entrance for {c["name"]} · door {o["slot"]})',pose[:3])
                    add(ep((s,*k),endpoint_landing(w,k)),outside,l.get('label') or 'Generated entrance',f'generated:{s}:{k[0]}:{k[1]}')
    # Direct player-home entrances have a project interior endpoint too.
    from ftt.travel.original_home_links import links as home_links,arrivals
    for s,w,c,o,l in home_links(world):
        door=world.original_areas.get(str(l['cell']),{}).get('objects',{}).get(l['object'])
        if door is None:continue
        outside,inside=arrivals(c,o,l,door)
        a=ep((s,c['slot'],o['slot']),inside)
        b=Endpoint((s,-1,o['slot']),f'Original exterior {l["cell"]:08X} · {c["name"]}',outside[:3])
        add(a,b,'Original-world home entrance',f'home:{s}:{c["slot"]}:{o["slot"]}')
    for l in world.cross_links:
        a,b=l['a'],l['b']
        add(ep(a,link_landing(ws[a[0]],a[1:],l,'a')),ep(b,link_landing(ws[b[0]],b[1:],l,'b')),l.get('label') or 'Cross-location doors',f'cross:{a[0]}:{a[1]}:{a[2]}')
    needed={e.key[:2] for l in links for e in (l.a,l.b) if e.key[1]!=-1}
    for s,w in ws.items():
        for c in w.interiors:
            if (s,c['slot']) in needed:cells[s,c['slot']]=deepcopy({'objects':c['objects'],'navigation':c.get('navigation')})
    return cells,tuple(sorted(links,key=lambda l:(l.a.key,l.b.key)))


def locate(endpoint,data,labels,cancel=lambda:False):
    x,y,z=endpoint.position;matches=[];xy=False
    for i,f in enumerate(data['faces']):
        if i%256==0 and cancel():raise InterruptedError('Door inspection canceled')
        h=height(f[:3],x,y)
        if h is None:continue
        xy=True;error=abs(z-h)
        if error<=HEIGHT_TOLERANCE:matches.append((error,not bool(f[3]),i,h))
    if not matches:return Landing(endpoint,'Height mismatch' if xy else 'No navigation surface')
    # Closest elevation wins, including blocked faces. Prefer walkable on a shared edge only.
    _,blocked,i,h=min(matches)
    if blocked:return Landing(endpoint,'Blocked landing',i,None,h)
    return Landing(endpoint,'Walkable landing',i,labels[i],h)


def inspect(frozen,cancel=lambda:False):
    cells,links=frozen;cache={};rows=[];adj=defaultdict(set)
    def landing(e):
        if cancel():raise InterruptedError('Door inspection canceled')
        key=e.key[:2]
        if key[1]==-1:return Landing(e,'Exterior — not assessed here')
        if key not in cache:
            c=cells.get(key);raw=c.get('navigation') if c else None
            if not raw:cache[key]=('No navigation draft',None,None)
            elif raw['source']!=signature(c):cache[key]=('Stale navigation draft',None,None)
            else:
                d=unpack_draft(raw);labels,_=regions(d,exact=True);cache[key]=('Missing source models',None,None) if d['missing'] else (None,d,labels)
        status,d,labels=cache[key]
        return Landing(e,status) if status else locate(e,d,labels,cancel)
    def node(p):return (*p.endpoint.key[:2],p.region)
    for l in links:
        a,b=landing(l.a),landing(l.b)
        if l.excluded:status='Excluded from export'
        elif a.region is not None and b.region is not None:
            status='Both interior landings walkable';adj[node(a)].add(node(b));adj[node(b)].add(node(a))
        elif any(p.region is None and p.endpoint.key[1]!=-1 for p in (a,b)):status='Interior landing needs attention'
        else:status='Exterior endpoint not assessed'
        rows.append(Result(l,a,b,status))
    # Register isolated door regions too; excluded links cannot connect them.
    for row in rows:
        if row.link.excluded:continue
        for p in (row.a,row.b):
            if p.region is not None:adj[node(p)]
    groups={};n=0
    for k in sorted(adj):
        if k in groups:continue
        n+=1;groups[k]=n;stack=[k]
        while stack:
            for v in adj[stack.pop()]:
                if v not in groups:groups[v]=n;stack.append(v)
    return tuple(rows),groups
