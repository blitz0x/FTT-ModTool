"""Read-only coverage check for original-game door destinations.
Only the base master is inspected, never its winning load-order overrides.
"""
from collections import defaultdict
from pathlib import Path
import mmap, struct, math


def _target_records(buf, targets, start=0, end=None, path=()):
    """Skip unrelated top groups and CELL children without reading model data."""
    from core import U,walk
    end=len(buf) if end is None else end
    pos=start
    while pos<end:
        if end-pos<24:raise ValueError('Truncated master record')
        typ,size=U('<4sI',buf,pos)
        if typ==b'GRUP':
            label,kind=U('<4si',buf,pos+8);stop=pos+size
            if size<24 or stop>end:raise ValueError('Invalid master group')
            if not (kind==0 and label not in (b'CELL',b'WRLD') or kind==6 and U('<I',label)[0] not in targets):
                yield from _target_records(buf,targets,pos+24,stop,path+((kind,label),))
        else:
            stop=pos+24+size
            if stop>end:raise ValueError('Invalid master record')
            if typ==b'NAVM':yield from walk(buf,pos,stop,path)
        pos=stop


def inspect(world,master):
    from ftt.travel.original_home_links import links,arrivals
    from export_selection import connection_excluded
    from multiworld import worlds
    from world_gates import gates
    from ftt.travel.arrival import vanilla_landing
    from core import U
    from ftt.navigation.nav_doors import triangle_at
    targets=defaultdict(list)
    for slot,v,c,o,l in links(world):
        key=f'home:{slot}:{c["slot"]}:{o["slot"]}'
        if key in world.export_exclusions or (world.export_exclusions and connection_excluded(world,key,master)):continue
        door=world.original_areas[str(l['cell'])]['objects'][l['object']]
        outside,_=arrivals(c,o,l,door)
        targets[l['cell']].append((c['name']+' exterior arrival',outside[:3]))
    for slot,v in worlds(world).items():
        for g,q,a in gates(v):
            key=f'gate:{slot}:{g}'
            if key in world.export_exclusions or (world.export_exclusions and connection_excluded(world,key,master)):continue
            pos=vanilla_landing(q)[:3];cid=q['cell']
            if q.get('kind')=='mojave':
                # Gate REFRs belong to the persistent CELL, but NAVMs belong
                # to the physical arrival's temporary terrain cell.
                grid=tuple(math.floor(p/4096) for p in pos[:2]);cell=master.mojave_cells.get(grid)
                if cell is not None:cid=cell.id
            targets[cid].append((v.name+f' original entrance {g+1}',pos))
    from ftt.travel.map_markers import active
    for _,d in active(world):
        if d["cell"] is not None:targets[d["cell"]].append((d["name"]+" fast travel",(d["x"],d["y"],d["z"])))
    if not targets:return []
    matches=defaultdict(list);found=set();unavailable=False
    try:
        with Path(master.path).open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as buf:
            for r in _target_records(buf,targets):
                if r.typ!='NAVM' or r.flags&0x20:continue
                # Cell group is a cheap filter before decompressing navmesh data.
                cid=next((U('<I',b)[0] for k,b in reversed(r.path) if k==6),None)
                if cid not in targets:continue
                d=r.fields()
                if len(d.get('DATA',b''))!=24 or U('<I',d['DATA'])[0]!=cid:continue
                found.add(cid)
                try:
                    vs=list(struct.iter_unpack('<3f',d['NVVX']));ts=[t[:3] for t in struct.iter_unpack('<6hI',d['NVTR'])]
                    if not all(0<=i<len(vs) for t in ts for i in t):continue
                    for j,(_,pos) in enumerate(targets[cid]):
                        tri,status=triangle_at(vs,ts,pos)
                        if tri is not None:matches[cid,j].append((r.id,tri))
                except (ValueError,KeyError,IndexError,struct.error):continue
    except (OSError,ValueError,struct.error):unavailable=True
    rows=[]
    for cid,items in targets.items():
        for j,(label,pos) in enumerate(items):
            hit=matches[cid,j]
            status='Base master triangle found' if hit else 'Base master could not be inspected' if unavailable else 'No base master mesh in destination cell' if cid not in found else 'No base master triangle at arrival'
            rows.append(dict(label=label,cell=f'{cid:08X}',position=list(pos),status=status,mesh=f'{hit[0][0]:08X}' if hit else None,triangle=hit[0][1] if hit else None,scope='Base FalloutNV.esm only; installed overrides and runtime traversal unverified. No source mesh modified.'))
    return rows
