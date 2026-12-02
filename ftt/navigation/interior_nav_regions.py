"""Inspect the exact exported topology, without guessing routes across gaps."""
import math
from collections import defaultdict
from ftt.navigation.interior_nav_export import build
from ftt.navigation.interior_navigation import unpack_draft, STEP_HEIGHT


def inspect(cell,cancel=lambda:False):
    detail={};_,summary=build(cell,cancel=cancel,details=detail)
    faces=unpack_draft(cell['navigation'])['faces'];labels=detail['labels'];sizes=detail['sizes']
    groups=[dict(count=n,bounds=[[math.inf]*3,[-math.inf]*3],first=None) for n in sizes]
    for i,r in labels.items():
        g=groups[r];g['first']=i if g['first'] is None else min(i,g['first'])
        for p in faces[i][:3]:
            for k,x in enumerate(p):
                g['bounds'][0][k]=min(g['bounds'][0][k],x);g['bounds'][1][k]=max(g['bounds'][1][k],x)
    # Match only complete oppositely oriented XY edges; never connect point contacts or overlapping floors.
    xy=defaultdict(list)
    for i,(a,b) in detail['boundaries']:
        xy[tuple(sorted((a[:2],b[:2])))].append((i,a,b))
    seams=[]
    for entries in xy.values():
        if cancel():raise InterruptedError('Region inspection canceled')
        if len(entries)!=2:continue
        (i,a,b),(j,c,d)=entries
        if labels[i]==labels[j] or a[:2]!=d[:2] or b[:2]!=c[:2]:continue
        gap=max(abs(a[2]-d[2]),abs(b[2]-c[2]))
        if 0<gap<=STEP_HEIGHT:
            seams.append(dict(regions=(labels[i],labels[j]),faces=(i,j),edge=(a,b),other=(d,c),gap=gap))
    # Report nearby boundary vertex pairs per region pair, bounded by one grid spacing.
    # These are hints, NOT traversable links; blocked obstacles may lie between them.
    step=cell['navigation']['step'];bins=defaultdict(set);closest={}
    for i,(a,b) in detail['boundaries']:
        r=labels[i]
        for p in (a,b):bins[(math.floor(p[0]/step),math.floor(p[1]/step),math.floor(p[2]/step))].add((r,p))
    for (x,y,z),points in bins.items():
        if cancel():raise InterruptedError('Region inspection canceled')
        for r,p in points:
            for dx in (-1,0,1):
                for dy in (-1,0,1):
                    for dz in (-1,0,1):
                        for s,q in bins.get((x+dx,y+dy,z+dz),()):
                            if r>=s or abs(p[2]-q[2])>STEP_HEIGHT:continue
                            dist=math.dist(p,q)
                            if dist>step:continue
                            key=(r,s);candidate=(dist,p,q)
                            if key not in closest or candidate<closest[key]:closest[key]=candidate
    gaps=[dict(regions=k,distance=v[0],points=v[1:]) for k,v in sorted(closest.items())]
    return dict(summary=summary,labels=labels,groups=groups,seams=seams,gaps=gaps)


def stitch(cell,seam,cancel=lambda:False):
    """Explicitly selected matching XY edge only. Preserve blocked faces and reject
    ambiguous vertices, excess slope, intersection, and non-manifold output.
    A successful geometry edit still requires visual clearance review.
    """
    from ftt.navigation.interior_navigation import move_vertex,pack_draft,slope_ok
    import struct
    before=inspect(cell,cancel)
    if seam not in before['seams']:raise ValueError('Seam is no longer an unambiguous matching edge; inspect again')
    data=unpack_draft(cell['navigation']);old=data['faces'];current=data
    def f32(p):return struct.unpack('<3f',struct.pack('<3f',*p))
    for a,b in zip(seam['edge'],seam['other']):
        if a==b:continue
        if cancel():raise InterruptedError('Seam repair canceled')
        # Resolve float32 boundary points to exactly one editable original vertex.
        pairs=[]
        for point in (a,b):
            candidates={tuple(p) for f in current['faces'] for p in f[:3] if f32(p)==point}
            if len(candidates)!=1:raise ValueError('Ambiguous source vertex; edit manually')
            v=candidates.pop()
            if any(not f[3] and v in map(tuple,f[:3]) for f in current['faces']):raise ValueError('Seam touches a blocked triangle; edit manually')
            pairs.append(v)
        new=(pairs[0][0],pairs[0][1],(pairs[0][2]+pairs[1][2])/2)
        for v in pairs:current=move_vertex(current,v,new)
    for a,b in zip(old,current['faces']):
        if a!=b and (not b[3] or not slope_ok(b[:3],1.0)):raise ValueError('Repair would alter a blocked triangle or exceed 45° slope')
    raw=pack_draft(current);after=inspect(dict(cell,navigation=raw),cancel)
    i,j=seam['faces']
    if after['labels'][i]!=after['labels'][j] or after['summary']['regions']>=before['summary']['regions']:
        raise ValueError('Repair did not connect the selected regions')
    return raw,after
