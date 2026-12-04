"""Project-wide navigation rehearsal and topology diagnostics.

Only writer-owned meshes are interpreted. No source master geometry is rewritten.
A connected triangle route is not proof of runtime movement or collision clearance.
"""
from collections import defaultdict, deque
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import math
import struct


def prepare(world, include_map=False):
    """Detached candidate with all existing valid drafts enabled; never regenerate.

    Unauthored areas are reported, not silently meshed. Stale interior drafts
    and empty enabled drafts prevent application.
    """
    from multiworld import worlds
    from ftt.navigation.navigation import authored_count, provenance
    from ftt.navigation.interior_nav_export import build
    from edit_history import local
    from export_selection import excluded
    candidate=deepcopy(world); rows=[]; errors=[]; count=0
    for slot,w in sorted(worlds(candidate).items()):
        data=local(candidate,slot); n=data['navigation']; cells=n.get('cells',{})
        if not excluded(candidate,f'location:{slot}'):
            active=sum(bool(authored_count(n,*map(int,k.split(',')))) for k in cells)
            if active:
                n.update(export=True, spatial_grid=True, door_links=True); count+=active
                rows.append(f'{w.name}: {active}/{(w.size*w.height_cells)} exterior cells meshed; {(w.size*w.height_cells)-active} without walkable mesh.')
                stale,untracked=provenance(w)
                if stale:errors.append(f'{w.name}: {len(stale)} exterior drafts are stale after scene changes; regenerate or explicitly accept a reviewed draft in the exterior editor.')
                if untracked:rows.append(f'{w.name}: {len(untracked)} legacy/untracked drafts require manual clearance review.')
            else:
                rows.append(f'{w.name}: no walkable exterior draft.')
                if n.get('export'):errors.append(f'{w.name}: enabled exterior has no walkable mesh.')
        for c in data['interiors']:
            if excluded(candidate,f'location:{slot}:{c["slot"]}'):continue
            label=f'{w.name} / {c["name"]}'
            if not c.get('navigation'):
                rows.append(label+': no navigation draft.')
                if c.get('navigation_export'):errors.append(label+': enabled interior has no draft.')
                continue
            try:
                _,info=build(c,11)
            except (ValueError,KeyError,OverflowError) as exc:
                errors.append(label+': '+str(exc));continue
            c.update(navigation_export=True,navigation_door_links=True);count+=1
            rows.append(f'{label}: {info["triangles"]} triangles, {info["regions"]} exact regions.')
            if info['step_seam_warning']:rows.append(label+': draft step seams remain disconnected; stitch continuous geometry in the interior editor.')
    if not count:errors.append('No included walkable navigation drafts. Generate navigation first.')
    candidate.navi_export=bool(include_map)
    candidate.auto_navigation=False
    return candidate,rows,errors


def inspect(blob):
    """Inspect final plugin topology, endpoints, and paired door transitions."""
    from core import walk, fields, U, string
    from ftt.navigation.nav_finalize import audit_plugin
    from ftt.navigation.nav_doors import verify, triangle_at, MAX_HEIGHT_ERROR
    from ftt.navigation.interior_nav_doors import HEIGHT_TOLERANCE
    summary=audit_plugin(blob);verify(blob)
    records=list(walk(blob)); own=sum(k=='MAST' for k,_ in fields(records[0].data()))
    by={r.id:r for r in records if not r.flags&0x20};mesh={};lookup=defaultdict(list);graph={};labels={};components=[]
    def owner(r):return next((U('<I',b)[0] for k,b in r.path if k==1),None)
    def cell(r):return next((U('<I',b)[0] for k,b in reversed(r.path) if k==6),None)
    def name(r):
        if not r:return 'External reference'
        f=r.fields();return string(f.get('FULL') or f.get('EDID') or b'') or f'{r.id:08X}'
    for r in records:
        if r.typ!='NAVM' or r.id>>24!=own or r.flags&0x20:continue
        f=r.fields();cid=U('<I',f['DATA'])[0];wid=owner(r)
        v=list(struct.iter_unpack('<3f',f['NVVX']));ts=list(struct.iter_unpack('<6hI',f['NVTR']));ex=list(struct.iter_unpack('<IIH',f.get('NVEX',b'')))
        mesh[r.id]=(v,ts,wid,cid)
        if wid is None:key=('interior',cid)
        else:key=('world',wid,*U('<ii',by[cid].fields()['XCLC']))
        lookup[key].append(r.id)
        for i,t in enumerate(ts):
            graph[r.id,i]=[(ex[e][1],ex[e][2]) if t[6]&(1<<j) else (r.id,e) for j,e in enumerate(t[3:6]) if e>=0]
    # Compress the triangle graph to its exact connected components. Portal
    # edges are added separately so missing door links remain visible.
    for seed in graph:
        if seed in labels:continue
        index=len(components);labels[seed]=index;q=[seed];size=0
        while q:
            n=q.pop();size+=1
            for other in graph[n]:
                if other not in labels:labels[other]=index;q.append(other)
        components.append(size)
    portals=defaultdict(list); endpoints={}; transitions=[]; warnings=[]; door_seen=set()
    def endpoint(r,kind,node,status):
        f=r.fields();base=by.get(U('<I',f['NAME'])[0]) if len(f.get('NAME',b''))==4 else None
        wid=owner(r);cid=cell(r);label=name(r)
        if not (f.get('EDID') or f.get('FULL')) and base:label=name(base)
        key=f'{r.id:08X}'; endpoints[key]=dict(label=label,kind=kind,location=name(by.get(wid if wid is not None else cid)),region=labels.get(node),status=status)
        return key
    for r in records:
        if r.typ!='REFR' or r.id>>24!=own or r.flags&0x20:continue
        f=r.fields()
        if len(f.get('XTEL',b''))<28:continue
        target=by.get(U('<I',f['XTEL'])[0]);back=target.fields().get('XTEL',b'') if target and target.typ=='REFR' else b''
        if len(back)<28 or U('<I',back)[0]!=r.id:
            endpoint(r,'Door',None,'Reciprocal destination not available in emitted plugin')
            warnings.append(f'Door {r.id:08X}: reciprocal destination not available in emitted plugin; external navigation not analyzed.');continue
        def node_for(ref):
            raw=ref.fields().get('XNDP',b'')
            if len(raw)!=8:return None
            nav,tri,_=U('<IhH',raw);return (nav,tri) if (nav,tri) in labels else None
        a=node_for(r);b=node_for(target)
        ka=endpoint(r,'Door',a,'Linked' if a is not None else 'No generated door triangle')
        kb=endpoint(target,'Door',b,'Linked' if b is not None else 'No generated door triangle')
        pair=tuple(sorted((ka,kb)))
        if pair in door_seen:continue
        door_seen.add(pair)
        if a is not None and b is not None:
            ra,rb=labels[a],labels[b];portals[ra].append((rb,ka,kb));portals[rb].append((ra,kb,ka));status='Both linked'
        elif a is None and b is None:status='Neither endpoint linked'
        else:status='One endpoint linked'
        transitions.append(dict(a=ka,b=kb,status=status))
        if status!='Both linked':warnings.append(f'Door {ka} ↔ {kb}: {status}; external/master navigation is not analyzed.')
    for r in records:
        if r.id>>24!=own or r.flags&0x20 or r.typ not in ('ACHR','ACRE','REFR'):continue
        f=r.fields();base=by.get(U('<I',f['NAME'])[0]) if len(f.get('NAME',b''))==4 else None
        if r.typ=='REFR' and (not base or base.typ not in ('LVLN','LVLC')):continue
        if len(f.get('DATA',b''))<12:continue
        pos=U('<3f',f['DATA']);wid=owner(r);cid=cell(r)
        if not all(map(math.isfinite,pos)):continue
        k=('interior',cid) if wid is None else ('world',wid,*(math.floor(x/4096) for x in pos[:2]))
        matches=[];status='No mesh at actor position'
        for nav in lookup[k]:
            v,ts,_,_=mesh[nav];tri,status=triangle_at(v,[t[:3] for t in ts],pos,HEIGHT_TOLERANCE if wid is None else MAX_HEIGHT_ERROR)
            if tri is not None:matches.append((nav,tri))
        node=min(matches) if matches else None
        rid=endpoint(r,'Actor / spawn',node,'On mesh' if node else status)
        if node is None:warnings.append(f'Actor / spawn {rid}: {status}.')
    return dict(summary=summary,regions=components,endpoints=endpoints,transitions=transitions,portals=dict(portals),warnings=warnings)


def route(report, start, end):
    """Return a region/portal route; no claim about engine pathfinding."""
    a=report['endpoints'][start]['region'];b=report['endpoints'][end]['region']
    if a is None or b is None:return None
    q=deque([a]);prev={a:None}
    while q:
        cur=q.popleft()
        if cur==b:break
        for dest,x,y in report['portals'].get(cur,[]):
            if dest not in prev:prev[dest]=(cur,x,y);q.append(dest)
    if b not in prev:return None
    steps=[];cur=b
    while prev[cur] is not None:
        p,x,y=prev[cur];steps.append((x,y));cur=p
    return list(reversed(steps))


def rehearse(world,master,include_map=False):
    candidate,rows,errors=prepare(world,include_map)
    if errors:return candidate,rows,errors,None
    from core import build_mod_files
    with TemporaryDirectory(prefix='ftt-nav-rehearsal-') as tmp:
        p=Path(tmp)/'Navigation.esp'
        result,_=build_mod_files(candidate,master,p)
        report=inspect(p.read_bytes())
    rows.extend(result.get('navigation_door_warnings',[]))
    return candidate,rows,errors,report


def apply_settings(world,candidate):
    """Copy only navigation export choices from a rehearsed snapshot."""
    from multiworld import worlds
    from edit_history import local
    for slot,v in worlds(candidate).items():
        data=local(world,slot)
        for key in ('export','spatial_grid','door_links'):
            if key in v.navigation:data['navigation'][key]=v.navigation[key]
        original={c['slot']:c for c in data['interiors']}
        for c in v.interiors:
            for key in ('navigation_export','navigation_door_links'):
                if key in c:original[c['slot']][key]=c[key]
    world.navi_export=candidate.navi_export
