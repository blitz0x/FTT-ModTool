"""Bounded, read-only FNV finalization evidence. No native records are written.

xEdit FNV definitions and fopdoc identify NVGD header / NVMI prefix, but leave
semantics unresolved. Candidate decoders are observations, not export recipes.
"""
from collections import Counter
from pathlib import Path
import math
import mmap
import struct

MAX_SAMPLE_BYTES = 256 * 1024
MAX_SEEDS = 6
MAX_NEIGHBORS = 4


def candidate_grid(raw, triangle_count):
    """Test the count-prefixed square-grid hypothesis, without asserting it."""
    if len(raw) < 36:
        return {'decoded': False, 'reason': 'short grid header'}
    divisor, *header = struct.unpack_from('<I8f', raw)
    result = {'divisor': divisor, 'header': header, 'decoded': False}
    if not 1 <= divisor <= 128 or not all(map(math.isfinite, header)):
        return dict(result, reason='unsupported divisor or nonfinite header')
    offset = 36
    counts = []
    seen = set()
    invalid = 0
    for _ in range(divisor * divisor):
        if offset + 2 > len(raw):
            return dict(result, reason='missing candidate bucket count')
        n, = struct.unpack_from('<H', raw, offset)
        offset += 2
        if offset + n * 2 > len(raw):
            return dict(result, reason='candidate bucket exceeds payload')
        for (tri,) in struct.iter_unpack('<h', raw[offset:offset + 2*n]):
            if 0 <= tri < triangle_count:
                seen.add(tri)
            else:
                invalid += 1
        counts.append(n)
        offset += n * 2
    return dict(result, decoded=offset == len(raw) and invalid == 0,
                buckets=len(counts), bucket_counts=counts, unconsumed_bytes=len(raw)-offset,
                invalid_triangle_indices=invalid, unique_triangles=len(seen),
                triangles_not_indexed=triangle_count-len(seen))


def candidate_connections(raw):
    """Test the three uint32-counted FormID arrays suggested by xEdit."""
    if len(raw) < 4:
        return {'decoded': False, 'reason': 'short connection header'}
    offset = 4
    arrays = []
    for _ in range(3):
        if offset + 4 > len(raw):
            return {'decoded': False, 'reason': 'missing candidate array count'}
        n, = struct.unpack_from('<I', raw, offset)
        offset += 4
        if n > (len(raw)-offset)//4:
            return {'decoded': False, 'reason': 'candidate array exceeds payload'}
        arrays.append([f'{v:08X}' for (v,) in struct.iter_unpack('<I', raw[offset:offset+4*n])])
        offset += 4*n
    return {'decoded': offset == len(raw), 'unconsumed_bytes': len(raw)-offset,
            'mesh': f'{struct.unpack_from("<I", raw)[0]:08X}',
            'arrays': arrays}


def sample(r):
    f = r.fields()
    if len(f.get('DATA', b'')) != 24 or len(f.get('NVGD', b'')) < 36:
        return None
    cell, nv, nt, ne, nc, nd = struct.unpack('<6I', f['DATA'])
    # Only capture bounded records with complete geometry and modern NVEX.
    if not nv or not nt or len(f.get('NVVX', b'')) != nv*12 or len(f.get('NVTR', b'')) != nt*16 or len(f.get('NVEX', b'')) != ne*10:
        return None
    if sum(len(v) for v in f.values()) > MAX_SAMPLE_BYTES:
        return None
    owner = next((struct.unpack('<I', label)[0] for kind,label in r.path if kind == 1), None)
    kind = 'exterior' if owner is not None else 'interior'
    neighbors = sorted({target for _,target,_ in struct.iter_unpack('<IIH', f.get('NVEX', b'')) if target and target != r.id})
    vertices = list(struct.iter_unpack('<3f', f['NVVX']))
    if any(not all(map(math.isfinite, p)) for p in vertices):
        return None
    bounds = [[min(p[i] for p in vertices) for i in range(3)], [max(p[i] for p in vertices) for i in range(3)]]
    fields = {k:v.hex() for k,v in f.items() if k in {'NVER','DATA','NVVX','NVTR','NVCA','NVDP','NVGD','NVEX'}}
    return dict(form=f'{r.id:08X}', kind=kind, cell=f'{cell:08X}', world=None if owner is None else f'{owner:08X}',
                path=[[k,v.hex()] for k,v in r.path], flags=r.flags, record_version=r.version,
                counts=dict(vertices=nv,triangles=nt,external=ne,cover=nc,doors=nd), bounds=bounds,
                neighbors=[f'{i:08X}' for i in neighbors], grid_hypothesis=candidate_grid(f['NVGD'],nt), fields=fields,
                map_entries=[], connection_entries=[])


def collect(path, cancel=lambda:False):
    """Capture matched samples, including one linked neighbor per seed if possible.

    Only small navigation-related subrecords are included. No plugin, textures,
    full local path, project contents or game saves are copied into the report.
    """
    from core import walk, fields
    path=Path(path)
    out={'schema':1,'source':path.name,'source_size':path.stat().st_size,
         'notes':'Read-only plugin sample; grid/connection decoders are hypotheses, not runtime validation.',
         'samples':[], 'missing_neighbors':[], 'navi_versions':[], 'skipped_oversize_entries':0}
    seeds={}; categories=set(); requested=[]
    with path.open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
        head=next(walk(data))
        if head.typ!='TES4':raise ValueError('Not a supported plugin')
        out['masters']=[b.split(b'\0',1)[0].decode('cp1252',errors='replace') for k,b in fields(head.data()) if k=='MAST']
        own=len(out['masters']);out['navi_records']=[]
        for r in walk(data):
            if cancel():raise InterruptedError('Master evidence canceled')
            if r.typ!='NAVM' or r.flags&0x20:continue
            fields_=r.fields(); d=fields_.get('DATA',b'')
            if len(d)!=24 or 'NVGD' not in fields_:continue
            _,_,_,ne,_,nd=struct.unpack('<6I',d)
            kind='exterior' if any(k==1 for k,_ in r.path) else 'interior'
            category=(kind, bool(ne), bool(nd))
            if category in categories or sum(s['kind']==kind for s in seeds.values())>=3:continue
            s=sample(r)
            if s is None:continue
            categories.add(category); seeds[r.id]=s
            if len(seeds)>=MAX_SEEDS:break
        # Prefer linked exterior neighbors, then other seeds' neighbors.
        for s in sorted(seeds.values(),key=lambda s:s['kind']!='exterior'):
            if len(requested)>=MAX_NEIGHBORS:break
            for hexid in s['neighbors']:
                n=int(hexid,16)
                if n not in seeds and n not in requested:
                    requested.append(n);break
        wanted=set(seeds)|set(requested)
        matched_maps={i:[] for i in wanted}; matched_connections={i:[] for i in wanted}
        for r in walk(data):
            if cancel():raise InterruptedError('Master evidence canceled')
            if r.flags&0x20:continue
            if r.typ=='NAVM' and r.id in wanted and r.id not in seeds:
                s=sample(r)
                if s is not None:seeds[r.id]=s
            elif r.typ=='NAVI':
                counts=Counter();prefixes=Counter();map_ownership=Counter();arrays_nonempty=[0,0,0]
                for k,b in fields(r.data()):
                    counts[k]+=1
                    if k=='NVMI' and len(b)>=16:
                        flag,mesh=struct.unpack_from('<II',b);prefixes[f'{flag:08X}']+=1;map_ownership['local' if mesh>>24==own else 'master']+=1
                    if k=='NVCI' and len(b)<=MAX_SAMPLE_BYTES:
                        decoded=candidate_connections(b)
                        if decoded['decoded']:
                            for i,a in enumerate(decoded['arrays']):arrays_nonempty[i]+=bool(a)
                    if cancel():raise InterruptedError('Master evidence canceled')
                    if k=='NVER' and len(b)==4:
                        out['navi_versions'].append(struct.unpack('<I',b)[0]);continue
                    if k=='NVMI' and len(b)>=16:
                        prefix,mesh,location,y,x=struct.unpack_from('<IIIhh',b)
                        if mesh not in wanted:continue
                        bucket=matched_maps[mesh]
                        entry=dict(navi=f'{r.id:08X}',prefix=f'{prefix:08X}',location=f'{location:08X}',grid=[y,x],grid_xy=[x,y])
                    elif k=='NVCI' and len(b)>=4:
                        mesh,=struct.unpack_from('<I',b)
                        if mesh not in wanted:continue
                        bucket=matched_connections[mesh]
                        entry=dict(navi=f'{r.id:08X}',hypothesis=candidate_connections(b) if len(b)<=MAX_SAMPLE_BYTES else None)
                    else:continue
                    if len(b)>MAX_SAMPLE_BYTES or len(bucket)>=4:
                        out['skipped_oversize_entries']+=1;continue
                    bucket.append(dict(entry,raw=b.hex()))
                if len(out['navi_records'])<32:
                    out['navi_records'].append(dict(form=f'{r.id:08X}',owner='local' if r.id>>24==own else 'master override',flags=r.flags,subrecord_counts=dict(counts),map_prefixes=dict(prefixes),map_ownership=dict(map_ownership),nonempty_connection_arrays=arrays_nonempty))
        for i,s in seeds.items():
            s['ownership']='local' if i>>24==own else 'master override'
            s['map_entries']=matched_maps[i];s['connection_entries']=matched_connections[i]
            from ftt.navigation.native_nav_map import from_sample
            try:s['map_candidate']=from_sample(s)
            except (ValueError,KeyError,struct.error,OverflowError) as exc:s['map_candidate']={'error':str(exc)}
    out['samples']=list(seeds.values());out['missing_neighbors']=[f'{i:08X}' for i in requested if i not in seeds]
    out['summary']=dict(samples=len(seeds),exterior=sum(s['kind']=='exterior' for s in seeds.values()),
                        interior=sum(s['kind']=='interior' for s in seeds.values()),
                        matched_maps=sum(bool(s['map_entries']) for s in seeds.values()),
                        candidate_grids=sum(s['grid_hypothesis']['decoded'] for s in seeds.values()))
    return out
