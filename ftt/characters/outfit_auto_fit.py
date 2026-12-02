"""Conservative reference-pose correction using the existing bakeable brush field.
No mutation of project/mesh data here. Only accept strictly fewer detected crossings,
no new crossing faces, bounded displacement, and preserved local edge/face quality.
"""
from dataclasses import dataclass, replace
from math import dist, hypot
from time import monotonic
from ftt.characters.outfit_inspection import inspect, snapshot, sub, dot, cross
from sculpt import Field, LIMIT

@dataclass(frozen=True)
class AutoInput:
    mesh: object
    reference: tuple
    start: int
    count: int
    height: float
    center: tuple

@dataclass(frozen=True)
class AutoResult:
    dabs: list
    before: int
    after: int
    attempts: int
    reason: str


def prepare(mesh,path):
    s=snapshot(mesh)
    ranges=[(start,count) for p,start,count in getattr(mesh,'outfit_correction_ranges',()) if p==path]
    if len(ranges)!=1:raise ValueError('Automatic correction requires one identifiable carried outfit mesh.')
    start,count=ranges[0];ref=tuple(tuple(v) for v in mesh.outfit_reference_vertices)
    if not count or len(ref)!=len(s.vertices) or start<0 or start+count>len(ref):raise ValueError('Missing outfit reference coordinates.')
    if any(not start<=i<start+count for f in s.garments for i in s.faces[f]):raise ValueError('Multiple garment components cannot be corrected together.')
    vv=ref[start:start+count];b=[(min(v[i] for v in vv),max(v[i] for v in vv)) for i in range(3)];height=b[2][1]-b[2][0]
    if height<=.1:raise ValueError('Outfit height is too small for safe automatic correction.')
    return AutoInput(s,ref,start,count,height,tuple((a+b)/2 for a,b in b))


def solve(data,remaining,cancel=None,max_attempts=24,time_budget=12.):
    def stopped():
        if cancel is not None and cancel.is_set():raise ValueError('Automatic correction canceled.')
    s=data.mesh;h=data.height;start=data.start;end=start+data.count;ref=data.reference
    deadline=monotonic()+time_budget;stopped()
    initial=inspect(s,cancel);before=initial.crossed
    if not initial.complete:return AutoResult([],before,before,0,'Scan incomplete — no changes made.')
    if not before:return AutoResult([],0,0,0,'No detected surface crossings to correct.')
    if remaining<=0:return AutoResult([],before,before,0,'Outfit correction brush limit reached.')
    if len(s.vertices)>100000:return AutoResult([],before,before,0,'Mesh too large for bounded automatic correction.')
    base=s.vertices;current=base;report=initial;dabs=[];attempts=0
    skin_indices={i for f in s.skin for i in s.faces[f] if start<=i<end}
    # Include unclassified outfit faces as well, so no adjacent seam is ignored.
    faces=[f for f in s.faces if any(start<=i<end for i in f)]
    adjacency={}
    for j,f in enumerate(faces):
        for i in f:adjacency.setdefault(i,[]).append(j)
    def safe(trial,moved):
        for i in moved:
            if dist(base[i],trial[i])>h*.04:return False
            if i in skin_indices and dist(base[i],trial[i])>h*.001:return False
        for j in {j for i in moved for j in adjacency.get(i,())}:
            f=faces[j];a,b,c=(base[i] for i in f);x,y,z=(trial[i] for i in f)
            for p,q,r,t in ((a,b,x,y),(b,c,y,z),(c,a,z,x)):
                l=dist(p,q);n=dist(r,t)
                if l>1e-5 and not .65*l<=n<=1.35*l:return False
                if l<=1e-5 and n>max(1e-5,l*1.35):return False
            n0=cross(sub(b,a),sub(c,a));n1=cross(sub(y,x),sub(z,x));m=hypot(*n0)
            if m>1e-8 and (dot(n0,n1)<=0 or hypot(*n1)<.4*m):return False
        return True
    # Each accepted stroke is identical to a manual Grab at the same reference
    # coordinates; the NIF exporter already evaluates this field in that space.
    while report.crossed and attempts<max_attempts and len(dabs)<min(remaining,12) and monotonic()<deadline:
        changed=False;old_ids={i for i,_,_ in report.hits}
        # Uniform sample of crossing faces so one dense area cannot starve others.
        hits=report.hits;stride=max(1,len(hits)//6)
        for gi,si,point in hits[::stride][:8]:
            stopped()
            g=s.faces[gi];a,b,c=(current[i] for i in s.faces[si]);normal=cross(sub(b,a),sub(c,a));length=hypot(*normal)
            radial=(point[0]-data.center[0],point[1]-data.center[1],0.)
            if length<1e-8 or hypot(*radial)<h*.005:continue
            normal=tuple(x/length for x in normal);projection=dot(normal,radial)
            # Do not guess outward on nearly perpendicular/ambiguous skin surfaces.
            if abs(projection)<hypot(*radial)*.15:continue
            if projection<0:normal=tuple(-x for x in normal)
            center=tuple(sum(ref[i][k] for i in g)/3 for k in range(3))
            reach=max(dist(ref[i],center) for i in g)
            radius=max(h*.035,reach*2.2)
            if radius>h*.12:continue # coarse triangle: unsafe broad deformation
            for amount in (h*.005,h*.012,h*.024):
                stopped()
                if attempts>=max_attempts or monotonic()>=deadline:break
                attempts+=1
                dab=['Body','Grab',list(center),radius,[x*amount for x in normal],1.,False]
                field=Field([dab],'Body',data.center[0]);trial=list(current);moved=[]
                for i in range(start,end):
                    if Field.weight(ref[i],center,radius):
                        trial[i]=field.apply(ref[i],current[i],1.);moved.append(i)
                if not moved or not safe(trial,moved):continue
                candidate=inspect(replace(s,vertices=tuple(trial)),cancel)
                if candidate.complete and candidate.crossed<report.crossed and {i for i,_,_ in candidate.hits}<=old_ids:
                    current=tuple(trial);report=candidate;dabs.append(dab);changed=True;break
            if changed or attempts>=max_attempts or monotonic()>=deadline:break
        if not changed:break
    stopped()
    return AutoResult(dabs,before,report.crossed,attempts,'Reduced detected crossings.' if dabs else 'No safe local correction found. Use manual brushes for remaining markers.')
