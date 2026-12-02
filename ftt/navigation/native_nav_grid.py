"""Experimental NVGD spatial index for writer-owned exterior and interior meshes.

Eight matched FalloutNV.esm samples confirmed the header and row-major bucket
encoding. All observed memberships are contained in conservative XY triangle
bounding boxes; the exact native pruning and divisor selection remain unknown.
No NAVI record is emitted and no master bytes are copied into plugins.
"""
import math
import struct


def _geometry(vertices, triangles):
    # Work with exactly the float32 coordinates stored in NVVX.
    vertices = [struct.unpack('<3f', struct.pack('<3f', *v)) for v in vertices]
    triangles = [tuple(t) for t in triangles]
    if not vertices or not triangles or len(triangles) > 32768:
        raise ValueError('NVGD requires 1–32768 triangles and nonempty vertices')
    if any(not all(map(math.isfinite, v)) for v in vertices):
        raise ValueError('NVGD nonfinite vertex')
    if any(len(t)!=3 or len(set(t))!=3 or any(not 0<=i<len(vertices) for i in t) for t in triangles):
        raise ValueError('NVGD invalid triangle vertex')
    lo = tuple(min(v[i] for v in vertices) for i in range(3))
    hi = tuple(max(v[i] for v in vertices) for i in range(3))
    if hi[0]<=lo[0] or hi[1]<=lo[1]:
        raise ValueError('NVGD degenerate XY bounds')
    return vertices, triangles, lo, hi


def build_grid(vertices, triangles, divisor=None, cancel=lambda:False):
    vertices, triangles, lo, hi = _geometry(vertices, triangles)
    # Deliberate authoring heuristic: approximately 16 triangles per bucket
    # before overlap. Not a claim about the GECK's divisor selection.
    n = min(32, max(1, math.ceil(math.sqrt(len(triangles)/16)))) if divisor is None else divisor
    if type(n) is not int or not 1<=n<=128:
        raise ValueError('NVGD invalid divisor')
    # The observed native header uses float32 reciprocal multiplication.
    f32 = lambda v: struct.unpack('<f',struct.pack('<f',v))[0]
    reciprocal = f32(1/n)
    header = struct.pack('<I8f', n, f32(hi[0]-lo[0])*reciprocal, f32(hi[1]-lo[1])*reciprocal, *lo, *hi)
    _, dx, dy, *_ = struct.unpack('<I8f', header)
    if dx<=0 or dy<=0 or not math.isfinite(dx) or not math.isfinite(dy):
        raise ValueError('NVGD invalid grid dimensions')
    buckets = [[] for _ in range(n*n)]
    # Include touching boundaries on both sides; clamp outside coordinates
    # caused by rounded float32 widths. AABB is a conservative superset.
    def span(a,b,origin,step):
        low = max(0, min(n-1, math.ceil((a-origin)/step-1e-6)-1))
        high = max(0, min(n-1, math.floor((b-origin)/step+1e-6)))
        return range(low,high+1)
    for ti,t in enumerate(triangles):
        if ti%256==0 and cancel(): raise InterruptedError('NVGD generation canceled')
        p=[vertices[i] for i in t]
        xs=span(min(v[0] for v in p),max(v[0] for v in p),lo[0],dx)
        ys=span(min(v[1] for v in p),max(v[1] for v in p),lo[1],dy)
        for y in ys:
            for x in xs:buckets[y*n+x].append(ti)
    return header+b''.join(struct.pack('<H',len(b))+struct.pack('<'+'H'*len(b),*b) for b in buckets)


def decode_grid(raw, triangle_count):
    if len(raw)<36:raise ValueError('NVGD truncated header')
    n, *h=struct.unpack_from('<I8f',raw)
    if not 1<=n<=128 or not all(map(math.isfinite,h)) or min(h[:2])<=0:raise ValueError('NVGD invalid header')
    offset=36; buckets=[]; seen=set()
    for _ in range(n*n):
        if offset+2>len(raw):raise ValueError('NVGD missing bucket count')
        count,=struct.unpack_from('<H',raw,offset);offset+=2
        if offset+2*count>len(raw):raise ValueError('NVGD truncated bucket')
        b=struct.unpack_from('<'+'H'*count,raw,offset);offset+=2*count
        if any(i>=triangle_count for i in b) or tuple(sorted(set(b)))!=b:raise ValueError('NVGD invalid or duplicate triangle indices')
        buckets.append(b);seen.update(b)
    if offset!=len(raw) or len(seen)!=triangle_count:raise ValueError('NVGD trailing bytes or unindexed triangles')
    return n,h,buckets


def audit_grid(raw, vertices, triangles, cancel=lambda:False):
    """Only for our generated grids: check header and deterministic membership."""
    n, _, _ = decode_grid(raw,len(triangles))
    if raw!=build_grid(vertices,triangles,n,cancel):raise ValueError('NVGD grid does not match exported geometry')


def compare_evidence(report):
    """Compare native grid coverage and matched NAVI fields; read only."""
    result=[]
    for s in report['samples']:
        f={k:bytes.fromhex(v) for k,v in s['fields'].items()}
        vertices=list(struct.iter_unpack('<3f',f['NVVX']))
        triangles=[t[:3] for t in struct.iter_unpack('<6hI',f['NVTR'])]
        n,h,actual=decode_grid(f['NVGD'],len(triangles))
        generated=build_grid(vertices,triangles,n)
        _,_,ours=decode_grid(generated,len(triangles))
        expected_neighbors=sorted({m for _,m,_ in struct.iter_unpack('<IIH',f.get('NVEX',b''))})
        expected_doors=[m for m,_,_ in struct.iter_unpack('<IHH',f.get('NVDP',b''))]
        row=dict(form=s['form'],kind=s['kind'],triangles=len(triangles),divisor=n,
                 header_matches=generated[:36]==f['NVGD'][:36],
                 missing=sum(len(set(a)-set(b)) for a,b in zip(actual,ours)),
                 extra=sum(len(set(b)-set(a)) for a,b in zip(actual,ours)))
        for e in s['connection_entries']:
            arrays=e['hypothesis']['arrays']
            row['connection_arrays_match']=list(map(lambda v: int(v,16),arrays[0]))==expected_neighbors and not arrays[1] and list(map(lambda v: int(v,16),arrays[2]))==expected_doors
        for e in s['map_entries']:
            raw=bytes.fromhex(e['raw']);prefix,mesh,location,y,x=struct.unpack_from('<IIIhh',raw)
            center=struct.unpack_from('<3f',raw,16)
            avg=[sum(v[i] for v in vertices)/len(vertices) for i in range(3)]
            row.update(nvmi_bytes=len(raw),center_error=max(abs(a-b) for a,b in zip(center,avg)),
                       location_matches=location==int(s['world'] or s['cell'],16),
                       exterior_grid_yx_matches=(y,x)==(math.floor(min(v[1] for v in vertices)/4096),math.floor(min(v[0] for v in vertices)/4096)) if s['kind']=='exterior' else None)
        result.append(row)
    return result


if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser(description='Read-only native evidence comparison')
    p.add_argument('report');args=p.parse_args()
    with open(args.report,encoding='utf-8') as f: print(json.dumps(compare_evidence(json.load(f)),indent=2))
