"""Original location sources. Official destination IDs are stable; winning interior CELL records are preserved.
Opaque CELL fields remain source-local and require an unchanged master-table prefix.
"""
from dataclasses import replace
from pathlib import Path
import math, mmap
from core import U, HEADER, Rec, fields, string, fid, BASE_TYPES
from dlc import SLOTS


def identity(n, context):
    return (context[n >> 24], n & 0xffffff) if n and n >> 24 < len(context) else None


def canonical(n, context):
    key = identity(n, context)
    return (SLOTS[key[0]] << 24) | key[1] if key and key[0] in SLOTS else None


def context_for(path):
    from core import walk
    with Path(path).open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as buf:
        h = next(walk(buf))
        if h.typ != 'TES4': raise ValueError('Invalid TES4 source: '+str(path))
        ctx = tuple(string(v).lower() for k,v in fields(h.data()) if k=='MAST')+(Path(path).name.lower(),)
        if len(set(ctx)) != len(ctx): raise ValueError('Duplicate master in '+str(path))
        return ctx


def records_in_locations(path, context, target=None, wanted=None):
    """Only CELL/WRLD groups; prune unrelated CELL children on scene load."""
    with Path(path).open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as buf:
        def visit(start,end,parents,cell=None):
            i=start
            while i<end:
                if i+24>end: raise ValueError('Truncated location header')
                tag,n=U('<4sI',buf,i)
                if tag==b'GRUP':
                    if n<24 or i+n>end: raise ValueError('Invalid location group')
                    label,kind=U('<4si',buf,i+8)
                    child=identity(U('<I',label)[0],context) if kind==6 else cell
                    if (kind!=0 or label in (b'CELL',b'WRLD')) and (kind!=6 or (target is not None and (child==target or wanted))):
                        yield from visit(i+24,i+n,parents+((kind,label),),child)
                    i+=n;continue
                if i+24+n>end: raise ValueError('Invalid location record')
                if (target is None and tag in (b'CELL',b'WRLD')) or (target is not None and tag in (b'REFR',b'LAND') and (cell==target or (wanted and identity(U('<I',buf,i+12)[0],context) in wanted))):
                    _,_,flags,form,_,ver,_=HEADER.unpack_from(buf,i)
                    yield Rec(tag.decode(),form,flags,ver,bytes(buf[i+24:i+24+n]),parents)
                i+=24+n
        yield from visit(0,len(buf),())


def prepare(master, paths, report=None):
    """Install preview sources and note unsafe overridden cells. Do not mutate original data."""
    from core import Entry
    from dlc import NAMES
    seen=set();sources=[];blocked={};official_contexts={};names={};winning={};slots=dict(SLOTS);next_slot=32;scenery_cells={};scenery_deleted=set();scenery_world=None;scenery_world_deleted=False
    master.npc_override_sources={}
    exterior_by_id={r.id:r for r in master.mojave_cells.values()}
    for path in paths:
        if report:report(f'Indexing locations: {Path(path).name}')
        path=Path(path);ctx=context_for(path);name=ctx[-1]
        if name in seen or any(dep not in seen for dep in ctx[:-1]):raise ValueError('Location source has missing or misordered masters: '+path.name)
        seen.add(name);sources.append((path,ctx));names[name]=path.name
        if name not in slots:
            if next_slot>=255:raise ValueError('Too many profile location sources')
            slots[name]=next_slot;next_slot+=1
        if name!='falloutnv.esm':
            from original_npcs import overridden_ids
            master.npc_override_sources.update({i:path.name for i in overridden_ids(path,ctx)})
        for r in records_in_locations(path,ctx):
            i=canonical(r.id,ctx)
            if i is None:continue
            if r.typ=='WRLD':
                if master.mojave and i==master.mojave.id:
                    scenery_world=(r,[slots[n] for n in ctx]);scenery_world_deleted=bool(r.flags&0x20)
                if name!='falloutnv.esm' and master.mojave and master.mojave_persistent and i==master.mojave.id:
                    blocked[master.mojave_persistent.id]=path.name
                continue
            is_interior=tuple(k for k,_ in r.path)==(0,2,3)
            # Keep winning source-local CELL data separately from the older NPC/gate guard.
            if i>>24==0 and identity(r.id,ctx)[0]=='falloutnv.esm':
                original=master.interiors.get(i) or exterior_by_id.get(i) or (master.mojave_persistent if master.mojave_persistent and i==master.mojave_persistent.id else None)
                if original is not None:
                    if r.flags&0x20 or r.path!=original.path:scenery_deleted.add(i);scenery_cells.pop(i,None)
                    else:scenery_deleted.discard(i);scenery_cells[i]=(r,[slots[n] for n in ctx])
            # New official interiors get stable IDs; supported winning overrides
            # preserve their source-local payload and master context.
            if name in SLOTS and identity(r.id,ctx)[0]==name and is_interior and not r.flags&0x20:
                d=r.fields()
                if not d.get('DATA',b'\0')[0]&1:continue
                e=Entry(i,'CELL',string(d.get('EDID',b'')),string(d.get('FULL',b'')),'',path.name)
                if not e.edid and not e.name:continue
                master.interiors[i]=replace(r,id=i);master.entries[i]=e;official_contexts[i]=[SLOTS[n] for n in ctx]
            elif identity(r.id,ctx)[0]!=name:
                # Only existing interiors are supported: retain the winning raw CELL
                # and require its full source context, including the overriding plugin.
                if i in master.interiors and is_interior and not r.flags&0x20 and r.fields().get('DATA',b'\0')[:1] and r.fields().get('DATA',b'\0')[0]&1:
                    master.interiors[i]=replace(r,id=i);official_contexts[i]=[slots[n] for n in ctx]
                    winning[i]=path.name;blocked.pop(i,None)
                else:blocked[i]=path.name
    master.location_winners=winning;master.location_master_names={slots[n]:v for n,v in names.items()};master.location_dependencies={slots[ctx[-1]]:[slots[n] for n in ctx[:-1]] for _,ctx in sources};master.location_sources=sources;master.location_stamps={path:(path.stat().st_size,path.stat().st_mtime_ns) for path,_ in sources};master.location_contexts=official_contexts;master.location_blocked=blocked;master.location_profile=any(ctx[-1] not in SLOTS for _,ctx in sources)
    master.scenery_cells=scenery_cells;master.scenery_deleted=scenery_deleted;master.scenery_world_deleted=scenery_world_deleted
    if scenery_world is not None:master.scenery_world=scenery_world
    from ftt.actors.placed_population import build
    if report:report("Indexing placed NPCs and creatures.")
    master.placed_population=build(master)
    return master


def check_sources(master):
    profile=getattr(master,'location_profile_check',None)
    if profile:
        from records import profile_paths
        root,connection,excluded,expected=profile
        actual=tuple(p.resolve() for p in profile_paths(root,connection) if p.stem.casefold()!=excluded)
        if actual!=expected:raise ValueError('MO2 plugin order or active files changed; reload the active profile before continuing.')
    for p,stamp in getattr(master,'location_stamps',{}).items():
        try:current=(p.stat().st_size,p.stat().st_mtime_ns)
        except OSError:current=None
        if current!=stamp:raise ValueError('Location source changed; reload Data or the MO2 profile: '+p.name)

def export_guard(master, cell, required=None):
    check_sources(master)
    winner=getattr(master,'location_winners',{}).get(cell)
    if required and (not winner or winner.casefold()!=required.casefold()):raise ValueError('Reload the MO2 profile containing the saved CELL override: '+required)
    reason=getattr(master,'location_blocked',{}).get(cell)
    if reason:raise ValueError(f'Location CELL is overridden by {reason}; preview only because its override cannot safely be preserved.')


def load(master, cell_id, records=None, land=None, scenery=False):
    from dlc import NAMES
    check_sources(master)
    target=(NAMES[cell_id>>24].lower(),cell_id&0xffffff)
    winners={};terrain={};skipped=0
    for path,ctx in master.location_sources:
        for r in records_in_locations(path,ctx,target,set(winners)|set(terrain)):
            key=identity(r.id,ctx)
            if not key:continue
            table=terrain if r.typ=='LAND' else winners
            parent=next((identity(U('<I',label)[0],ctx) for kind,label in r.path if kind==6),None)
            if r.flags&0x20 or parent!=target:table.pop(key,None)
            else:table[key]=(r,ctx)
    refs=[]
    for index,(key,(r,ctx)) in enumerate(winners.items()):
        d=r.fields();base=canonical(U('<I',d['NAME'])[0],ctx) if len(d.get('NAME',b''))>=4 else None;e=master.entries.get(base)
        if not e or e.typ not in BASE_TYPES or len(d.get('DATA',b''))<24:skipped+=1;continue
        x,y,z,rx,ry,rz=U('<6f',d['DATA']);scale=U('<f',d['XSCL'])[0] if len(d.get('XSCL',b''))>=4 else 1.
        if not all(map(math.isfinite,(x,y,z,rx,ry,rz,scale))) or scale<=0:skipped+=1;continue
        ref=canonical(r.id,ctx)
        # Only original base-master transforms are safe to write with current REFR writer.
        movable=bool(ctx==('falloutnv.esm',) and (scenery or not getattr(master,'location_profile',False)) and not cell_id>>24 and e.typ in {'STAT','SCOL','MSTT','FURN','CONT'} and not r.flags&0x800 and 'XTEL' not in d and 'XESP' not in d and r.path[-1][0] in (8,9))
        if records is not None and movable:records[ref]=r
        refs.append(dict(ref=ref if ref is not None else 0xfe000000+index,base=base,movable=movable,x=x,y=y,offset=z,angle_x=math.degrees(rx),angle_y=math.degrees(ry),angle=math.degrees(rz),scale=scale,disabled=bool(r.flags&0x800)))
    if land is not None:
        for r,ctx in terrain.values():r.preview_context=ctx;land.append(r)
    return refs,skipped
