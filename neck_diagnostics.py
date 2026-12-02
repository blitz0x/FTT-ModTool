"""Read-only, conservative neck boundary measurements in assembled NIF coordinates.
Never changes mesh geometry. Open, capped or ambiguous seams are reported as
unmeasurable rather than substituting a bounding-box distance.
"""
from collections import Counter, defaultdict
from itertools import chain
from math import dist, sqrt, isfinite

MAX_VERTICES = 100_000
MAX_FACES = 200_000
MAX_LOOP = 512


def loops(vertices, faces):
    if not vertices or len(vertices)>MAX_VERTICES or len(faces)>MAX_FACES:
        raise ValueError('Empty mesh or measurement budget exceeded')
    # Weld coincident UV splits in reference coordinates, not deformed coordinates.
    groups = {}
    ids = []
    for i,v in enumerate(vertices):
        if len(v)!=3 or not all(isfinite(x) for x in v):raise ValueError('Nonfinite vertex')
        k=tuple(round(x,4) for x in v)
        ids.append(groups.setdefault(k,i))
    edges=Counter()
    for f in faces:
        if len(f)!=3 or any(i<0 or i>=len(ids) for i in f):raise ValueError('Invalid triangle')
        a,b,c=(ids[i] for i in f)
        if len({a,b,c})!=3:continue
        edges.update(tuple(sorted(e)) for e in ((a,b),(b,c),(c,a)))
    graph=defaultdict(set)
    for (a,b),n in edges.items():
        if n==1:graph[a].add(b);graph[b].add(a)
    unseen=set(graph);result=[]
    while unseen:
        start=next(iter(unseen));stack=[start];component=set()
        while stack:
            i=stack.pop()
            if i in component:continue
            component.add(i);stack.extend(graph[i]-component)
        unseen-=component
        if not 3<=len(component)<=MAX_LOOP or any(len(graph[i])!=2 for i in component):continue
        ring=[start];prev=start;cur=min(graph[start])
        while cur!=start and len(ring)<len(component):
            ring.append(cur);nxt=next(iter(graph[cur]-{prev}));prev,cur=cur,nxt
        if cur==start and len(ring)==len(component):result.append(ring)
    return sorted(result,key=lambda r:min(r))


def center(v):return tuple(sum(p[k] for p in v)/len(v) for k in range(3))


def segment_distance(p,a,b):
    d=tuple(y-x for x,y in zip(a,b));den=sum(x*x for x in d)
    t=max(0.,min(1.,sum((x-y)*z for x,y,z in zip(p,a,d))/den)) if den else 0.
    return dist(p,tuple(x+t*y for x,y in zip(a,d)))


def distances(a,b):
    ds=[min(segment_distance(p,q,r) for q,r in zip(b,b[1:]+b[:1])) for p in a]
    return {'mean':sum(ds)/len(ds),'rms':sqrt(sum(d*d for d in ds)/len(ds)),'max':max(ds)}


def metrics(a,b):
    return {'head_to_body':distances(a,b),'body_to_head':distances(b,a),
            'center_delta_xyz':[x-y for x,y in zip(center(a),center(b))]}


def head_ring(vertices, faces):
    """Select the unique low anatomical opening, including sloping neck rims."""
    low=min(v[2] for v in vertices);height=max(v[2] for v in vertices)-low
    if height<=1e-6:raise ValueError('Invalid head extent')
    candidates=[r for r in loops(vertices,faces)
                if max(vertices[i][2] for i in r)<=low+.30*height
                and max(vertices[i][2] for i in r)-min(vertices[i][2] for i in r)<=.28*height]
    if len(candidates)!=1:raise ValueError('No unique low head boundary (closed, split or ambiguous neck)')
    return candidates[0]


def measure(head,body):
    """Rows contain source and deformed coordinates with unchanged topology."""
    try:
        hv,bv=head['vertices'],body['vertices']
        hd,bd=head.get('deformed_vertices',hv),body.get('deformed_vertices',bv)
        if len(hd)!=len(hv) or len(bd)!=len(bv):raise ValueError('Topology changed')
        if not all(isfinite(x) for v in chain(hd,bd) for x in v):raise ValueError('Nonfinite deformed coordinates')
        bl=loops(bv,body['faces'])
        height=max(v[2] for v in hv)-min(v[2] for v in hv)
        hr=head_ring(hv,head['faces']);a=[hv[i] for i in hr];ac=center(a)
        # Score both directions against the actual sloping rim, not its centroid.
        choices=[]
        for r in bl:
            v=[bv[i] for i in r];bc=center(v)
            if dist(ac,bc)<=height*.35 and max(p[2] for p in v)-min(p[2] for p in v)<=height*.35:
                score=(distances(a,v)['mean']+distances(v,a)['mean'])/2
                if score<=height*.20:choices.append((score,r,v))
        choices.sort(key=lambda q:q[0])
        if not choices:raise ValueError('No nearby closed body/outfit opening')
        if len(choices)>1 and choices[1][0]-choices[0][0]<height*.05:raise ValueError('Multiple plausible body/outfit openings')
        _,br,b=choices[0];aa=[hd[i] for i in hr];bb=[bd[i] for i in br]
        return {'status':'measured_candidate','head_vertices':len(hr),'body_vertices':len(br),
                'reference':metrics(a,b),'deformed':metrics(aa,bb),
                'head_max_motion':max(dist(x,y) for x,y in zip(a,aa)),
                'body_max_motion':max(dist(x,y) for x,y in zip(b,bb)),
                'head_path':head.get('path'),'body_path':body.get('path')}
    except (ValueError,KeyError,TypeError,IndexError) as exc:
        return {'status':'unmeasurable','reason':str(exc),'head_path':head.get('path'),'body_path':body.get('path')}


def case(rows):
    heads=[p for p in rows if p.get('label')=='Head']
    bodies=[p for p in rows if p.get('label')=='Upper body' or p.get('label','').startswith('Inventory outfit:')]
    if len(heads)!=1 or len(bodies)!=1:return {'status':'unmeasurable','reason':'Need one visible head and one body/outfit mesh'}
    return measure(heads[0],bodies[0])


def report(geometry):
    return {'schema':1,'units':'NIF model units','scope':'Unposed candidate boundary geometry; not a skinning, texture, or runtime test.',
            'workshop':{k:geometry['workshop'].get(k) for k in ('key','name','outfit','outfit_path','facegen_preview','facegen_basis_preview','model_loading','animation')},
            'cases':{name:{**case(data['pieces']), 'facegen_notes':[n for n in data.get('notes',[]) if n.startswith('Head:') or n.startswith('FaceGen:')][:12], 'frames':data.get('frames',{})} for name,data in geometry['reference_cases'].items()},
            'saved_cases':geometry.get('saved_neck_cases',{}),
            'errors':geometry['errors'], 'limitations':['Closed/capped meshes or ambiguous boundaries cannot be measured.','Candidate clothing openings need visual confirmation; distances do not establish an acceptable tolerance.','Saved cases compare committed asset candidates, not effective published/VFS winners. Unsaved draft and committed state may differ.','Reference/deformed pairs retain the same boundary vertex indices; FaceGen cases may select different candidates.']}


def saved_cases(geometry):
    """Measure explicit saved mesh candidates against source or saved head.
    Do not infer active armor, VFS priority or an effective runtime override.
    """
    results={}
    assets={(r['scope'],r['path']):r.get('geometry') for r in geometry.get('saved_meshes',[])}
    paths=geometry.get('private_paths',{})
    for name,source_case in [('bare','bare_original'),('outfit','outfit_original')]:
        rows=geometry.get('reference_cases',{}).get(source_case,{}).get('pieces',[])
        heads=[r for r in rows if r['label']=='Head']
        bodies=[r for r in rows if r['label']=='Upper body' or r['label'].startswith('Inventory outfit:')]
        if len(heads)!=1 or len(bodies)!=1:
            results[name]={'status':'unmeasurable','reason':'Source head/body not unique'};continue
        head,body=heads[0],bodies[0]
        variants=[]
        for label,scope,path in [('private_head','individual',paths.get('Head')),('shared_head','individual',head.get('path'))]:
            g=assets.get((scope,path))
            if g:variants.append((label,{**g,'path':path}))
        variants.append(('source_head',head))
        options=[]
        for label,scope,path in [('private_body','individual',paths.get('Upper body' if name=='bare' else 'outfit')),('shared_override','individual',body.get('path')),('global_body' if name=='bare' else 'global_outfit','global_body' if name=='bare' else 'global_outfit',body.get('path'))]:
            g=assets.get((scope,path))
            if g:options.append((label,{**g,'path':path}))
        options.append(('source_body',body))
        for hlabel,h in variants:
            for blabel,b in options:
                if hlabel=='source_head' and blabel=='source_body':continue
                results[name+'/'+hlabel+'/'+blabel]=measure(h,b)
    return results
