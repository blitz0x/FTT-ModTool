"""Read-only arrival coverage against the loaded location source order.
No NAVM/NAVI records are ever modified. Coverage is not engine traversal.
"""
from collections import defaultdict
from pathlib import Path
import mmap, struct, math, zlib


def _target_records(buf, targets, context, known, start=0, end=None, path=(), cell=None):
    """Inspect NAVM headers in location groups; copy only relevant payloads.

    A later override may move or delete a known mesh outside the target CELL.
    Do not prune unrelated CELL groups until their NAVM identities are checked.
    """
    from core import U, walk
    from location_sources import identity
    end=len(buf) if end is None else end
    pos=start
    while pos<end:
        if end-pos<24:raise ValueError('Truncated navigation source record')
        typ,size=U('<4sI',buf,pos)
        if typ==b'GRUP':
            label,kind=U('<4si',buf,pos+8);stop=pos+size
            if size<24 or stop>end:raise ValueError('Invalid navigation source group')
            if kind!=0 or label in (b'CELL',b'WRLD',b'NAVM'):
                child=identity(U('<I',label)[0],context) if kind==6 else cell
                yield from _target_records(buf,targets,context,known,pos+24,stop,path+((kind,label),),child)
        else:
            stop=pos+24+size
            if stop>end:raise ValueError('Invalid navigation source record')
            if typ==b'NAVM':
                key=identity(U('<I',buf,pos+12)[0],context)
                if cell in targets or key in known:
                    if key is None:raise ValueError('Invalid NAVM identity in destination cell')
                    yield key,cell,next(walk(buf,pos,stop,path))
        pos=stop


def inspect(world,master):
    from ftt.travel.original_home_links import links,arrivals
    from export_selection import connection_excluded
    from multiworld import worlds
    from world_gates import gates
    from ftt.travel.arrival import vanilla_landing
    from core import U
    from dlc import NAMES, SLOTS
    from location_sources import identity,check_sources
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
                grid=tuple(math.floor(p/4096) for p in pos[:2]);cell=master.mojave_cells.get(grid)
                cid=cell.id if cell is not None else None
            targets[cid].append((v.name+f' original entrance {g+1}',pos))
    from ftt.travel.map_markers import active
    for _,d in active(world):
        if d['cell'] is not None:targets[d['cell']].append((d['name']+' fast travel',(d['x'],d['y'],d['z'])))
    if not targets:return []
    def target_key(cid):
        return (NAMES[cid>>24].lower(),cid&0xffffff) if cid is not None and cid>>24 in NAMES else None
    ids={target_key(cid):cid for cid in targets if target_key(cid) is not None}
    sources=getattr(master,'location_sources',None) or [(master.path,('falloutnv.esm',))]
    profile=bool(getattr(master,'location_profile_check',None) or getattr(master,'location_profile',False))
    scope=('Loaded MO2/profile source order' if profile else 'Loaded official masters' if len(sources)>1 else 'Base FalloutNV.esm only')+'; engine traversal and reciprocal original NAVM links unverified. No source mesh modified.'
    winners={}; unavailable=None
    try:
        check_sources(master)
        for path,ctx in sources:
            with Path(path).open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as buf:
                seen=set()
                for key,cell,r in _target_records(buf,ids,ctx,winners):
                    if key in seen:raise ValueError('Duplicate NAVM identity in '+Path(path).name)
                    seen.add(key)
                    # Keep tombstones so moved/deleted identities cannot fall back to older data.
                    winners[key]=(cell,r,ctx,Path(path).name)
        check_sources(master)
    except (OSError,ValueError,struct.error,zlib.error) as exc:unavailable=str(exc)
    matches=defaultdict(list);found=set();invalid=set();height_mismatch=set()
    if unavailable is None:
        for key,(cell,r,ctx,source) in winners.items():
            if cell not in ids or r.flags&0x20:continue
            cid=ids[cell];found.add(cid)
            try:
                d=r.fields();raw=d.get('DATA',b'')
                if len(raw)!=24 or identity(U('<I',raw)[0],ctx)!=cell:raise ValueError('Invalid NAVM cell')
                vs=list(struct.iter_unpack('<3f',d['NVVX']));ts=[t[:3] for t in struct.iter_unpack('<6hI',d['NVTR'])]
                if (len(vs),len(ts))!=U('<2I',raw,4) or not vs or not ts or not all(math.isfinite(v) for p in vs for v in p) or not all(0<=i<len(vs) for t in ts for i in t):raise ValueError('Invalid NAVM geometry')
                for j,(_,pos) in enumerate(targets[cid]):
                    tri,status=triangle_at(vs,ts,pos)
                    if tri is not None:matches[cid,j].append((key,tri,source))
                    elif status=='Height mismatch':height_mismatch.add((cid,j))
            except (ValueError,KeyError,IndexError,struct.error,zlib.error):invalid.add(cid)
    rows=[]
    for cid,items in targets.items():
        for j,(label,pos) in enumerate(items):
            hit=matches[cid,j]
            if unavailable:status='Loaded navigation sources could not be inspected: '+unavailable
            elif cid is None:status='No physical Mojave cell at arrival'
            elif cid in invalid:status='Destination contains unreadable winning navigation geometry'
            elif hit:status='Base master triangle found' if len(sources)==1 else 'Loaded winning triangle found'
            elif cid not in found:status='No live navigation mesh in destination cell'
            elif (cid,j) in height_mismatch:status='Height mismatch at arrival'
            else:status='No walkable triangle at arrival'
            mesh=None;tri=None;source=None
            if hit and cid not in invalid and unavailable is None:
                key,tri,source=min(hit);name,local=key
                mesh=f'{(SLOTS[name]<<24)|local:08X}' if name in SLOTS else f'{name}:{local:06X}'
            rows.append(dict(label=label,cell=f'{cid:08X}' if cid is not None else None,position=list(pos),status=status,mesh=mesh,triangle=tri,source=source,scope=scope))
    return rows
