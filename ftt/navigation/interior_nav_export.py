"""Opt-in writer-owned interior NAVM/NVGD. No NAVI or door finalization.
Exact float32 XYZ adjacency; never weld stacked floors or invent step links.
"""
from collections import defaultdict
import struct
from ftt.navigation.interior_navigation import unpack_draft, signature, regions
from ftt.navigation.native_nav_grid import build_grid


def nav_id(cell):
    return 0x01030100 + cell['slot']


def build(cell, version=11, cancel=lambda: False, details=None):
    from interiors import cell_id
    if not cell.get('navigation'):
        raise ValueError('Generate interior navigation first: '+cell['name'])
    draft=unpack_draft(cell['navigation'])
    if draft['source'] != signature(cell):
        raise ValueError('Interior navigation is stale; regenerate: '+cell['name'])
    if draft['missing']:
        raise ValueError('Interior navigation has missing source models: '+cell['name'])
    v=[]; ids={}; triangles=[]; flags=[]; edges=[]; edge_map=defaultdict(list); seen=set(); draft_indices=[]
    for i,face in enumerate(draft['faces']):
        if i%256==0 and cancel():raise InterruptedError('Interior navigation canceled')
        if not face[3]:continue
        t=[]
        for pos in face[:3]:
            p=struct.unpack('<3f',struct.pack('<3f',*pos))
            if p not in ids:ids[p]=len(v);v.append(p)
            t.append(ids[p])
        if len(v)>32768 or len(triangles)>=32768:raise ValueError('Interior navigation exceeds signed vertex/triangle index capacity')
        a,b,c=(v[j] for j in t)
        if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])<=0:raise ValueError('Interior triangle collapses in float32 geometry')
        key=tuple(sorted(t))
        if key in seen:raise ValueError('Duplicate interior triangle after float32 conversion')
        seen.add(key);draft_indices.append(i);ti=len(triangles);triangles.append(tuple(t));flags.append(64 if face[3]==2 else 0);edges.append([-1]*3)
        for ei in range(3):edge_map[tuple(sorted((t[ei],t[(ei+1)%3])))].append((ti,ei))
    if not triangles:raise ValueError('Interior navigation has no walkable triangles: '+cell['name']+'. Regenerate with structural kit floors or finer spacing; inspect blocked triangles.')
    for es in edge_map.values():
        if len(es)>2:raise ValueError('Non-manifold interior navigation edge')
        if len(es)==2:
            (a,e),(b,f)=es
            if triangles[a][e]!=triangles[b][(f+1)%3]:raise ValueError('Overlapping interior triangles share a same-direction edge')
            edges[a][e]=b;edges[b][f]=a
    unseen=set(range(len(triangles)));sizes=[];labels={}
    for first in range(len(triangles)):
        if first not in unseen:continue
        if cancel():raise InterruptedError('Interior navigation canceled')
        unseen.remove(first);q=[first];size=0
        while q:
            a=q.pop();size+=1;labels[draft_indices[a]]=len(sizes)
            for b in edges[a]:
                if b in unseen:unseen.remove(b);q.append(b)
        sizes.append(size)
    if details is not None:
        details.update(labels=labels,sizes=sizes,
                       boundaries=[(draft_indices[ti],tuple(v[j] for j in (triangles[ti][ei],triangles[ti][(ei+1)%3]))) for ti,adj in enumerate(edges) for ei,n in enumerate(adj) if n==-1])
    p=struct.pack
    parts=[('NVER',p('<I',version)),('DATA',p('<6I',cell_id(cell),len(v),len(triangles),0,0,0)),('NVVX',b''.join(p('<3f',*a) for a in v)),('NVTR',b''.join(p('<6hI',*a,*b,f) for a,b,f in zip(triangles,edges,flags))),('NVGD',build_grid(v,triangles,cancel=cancel))]
    # Draft inspection considers small height differences connected; native output does not.
    draft_regions=len(regions(draft)[1]);exact_regions=len(sizes)
    return parts,dict(cell=cell['name'],vertices=len(v),triangles=len(triangles),regions=exact_regions,draft_regions=draft_regions,largest_region=max(sizes),step_seam_warning=exact_regions>draft_regions)


def enabled(world):
    return [c for c in world.interiors if c.get('navigation_export',False)]
