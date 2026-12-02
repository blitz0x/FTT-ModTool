"""Reference-pose outfit inspection. Read-only, no inferred hidden body surfaces.
Strict edge/triangle crossings (not coplanar contact) plus relative edge strain.
A bounded broad phase keeps pathological custom meshes from monopolizing workers.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import product
from math import floor, dist, isfinite


def skin_path(path, known=()):
    p=(path or '').replace('\\','/').lower()
    return bool(p and (p in known or (p.startswith('textures/characters/') and any(t in p.rsplit('/',1)[-1] for t in ('upperbody','lowerbody','handmale','handfemale','headhuman','headmale','headfemale','footmale','footfemale','bodymale','bodyfemale')))))


def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def edge_hit(a,b,tri):
    # Moller-Trumbore in segment coordinates; reject endpoints and edges
    # shared by authored seams. Coplanar overlap is intentionally excluded.
    d=sub(b,a);e=sub(tri[1],tri[0]);f=sub(tri[2],tri[0]);h=cross(d,f);det=dot(e,h)
    scale=(dot(d,d)*dot(e,e)*dot(f,f))**.5
    if not scale or abs(det)<1e-9*scale:return None
    s=sub(a,tri[0]);u=dot(s,h)/det;q=cross(s,e);v=dot(d,q)/det;t=dot(f,q)/det
    eps=1e-6
    if eps<u and eps<v and u+v<1-eps and eps<t<1-eps:return tuple(a[i]+t*d[i] for i in range(3))
    return None


def crossing(a,b):
    for x,y in ((a,b),(b,a)):
        for i in range(3):
            p=edge_hit(x[i],x[(i+1)%3],y)
            if p is not None:return p
    return None


def bounds(tri):return tuple((min(v[i] for v in tri),max(v[i] for v in tri)) for i in range(3))

@dataclass(frozen=True)
class Snapshot:
    vertices:tuple
    faces:tuple
    garments:tuple
    skin:tuple
    outfit:str


def snapshot(mesh):
    if mesh is None:raise ValueError('No loaded character geometry.')
    ranges=getattr(mesh,'outfit_inspection_ranges',())
    garments=tuple(i for label,kind,start,count in ranges if kind=='garment' for i in range(start,start+count))
    skin=tuple(i for label,kind,start,count in ranges if kind=='skin' for i in range(start,start+count))
    outfit=next((label for label,kind,_,_ in ranges if label.startswith('Inventory outfit:')),None)
    if not outfit or not garments:raise ValueError('Select a loaded body outfit and turn Head only off.')
    # Mesh lists are copied to immutable containers, not textures or Tk state.
    return Snapshot(tuple(mesh.vertices),tuple(mesh.faces),garments,skin,outfit)

@dataclass
class Inspection:
    garment_count:int
    skin_count:int
    crossed:int
    points:list
    complete:bool
    pairs:int
    stretched:int=0
    stretch_points:list=None
    strain_checked:bool=False
    hits:list=field(default_factory=list) # garment face, skin face, crossing point


def inspect(s,cancel=None,max_pairs=250000,max_cells=250000):
    def stopped():return cancel is not None and cancel.is_set()
    if stopped():raise ValueError('Inspection canceled.')
    if not s.skin:return Inspection(len(s.garments),0,0,[],False,0)
    if len(s.skin)+len(s.garments)>100000:raise ValueError('Inspection mesh exceeds 100,000 triangles.')
    if any(not all(isfinite(x) for x in v) for v in s.vertices):raise ValueError('Nonfinite mesh geometry.')
    def tri(i):return tuple(s.vertices[j] for j in s.faces[i])
    skin={i:tri(i) for i in s.skin};garment={i:tri(i) for i in s.garments}
    all_bounds=bounds(s.vertices);extent=max(b-a for a,b in all_bounds);cell=max(extent/35,1e-6)
    def cells(b):
        r=[range(floor(a/cell),floor(z/cell)+1) for a,z in b]
        return r,len(r[0])*len(r[1])*len(r[2])
    grid=defaultdict(list);inserted=0;skin_bounds={i:bounds(t) for i,t in skin.items()}
    for i,b in skin_bounds.items():
        if stopped():raise ValueError('Inspection canceled.')
        r,n=cells(b);inserted+=n
        if inserted>max_cells:return Inspection(len(garment),len(skin),0,[],False,0)
        for k in product(*r):grid[k].append(i)
    pts=[];hits=[];count=0;pairs=0;visited=0
    for i,a in garment.items():
        if stopped():raise ValueError('Inspection canceled.')
        b=bounds(a);r,n=cells(b);visited+=n
        if visited>max_cells:return Inspection(len(garment),len(skin),count,pts,False,pairs)
        candidates={j for k in product(*r) for j in grid.get(k,())}
        for j in sorted(candidates):
            if pairs>=max_pairs:return Inspection(len(garment),len(skin),count,pts,False,pairs)
            pairs+=1
            if any(hi<l or h<lo for (lo,hi),(l,h) in zip(b,skin_bounds[j])):continue
            p=crossing(a,skin[j])
            if p is not None:
                count+=1
                hits.append((i,j,p))
                if len(pts)<1000:pts.append(p)
                break # count garment triangles, not triangle pairs
    return Inspection(len(garment),len(skin),count,pts,True,pairs,hits=hits)


def compare(original,edited,cancel=None):
    a=inspect(original,cancel);b=inspect(edited,cancel)
    strain(original,edited,b,cancel)
    return a,b


def strain(original,edited,b,cancel=None):
    b.stretch_points=[]
    # Only compare corresponding garment faces, even if head/hair changes the
    # combined mesh indexing. Require identical local vertex-index topology.
    of=[original.faces[i] for i in original.garments];ef=[edited.faces[i] for i in edited.garments]
    if not of or len(of)!=len(ef):return
    offset=ef[0][0]-of[0][0]
    if any(tuple(j+offset for j in x)!=y for x,y in zip(of,ef)):return
    b.strain_checked=True
    for x,y in zip(of,ef):
        if cancel is not None and cancel.is_set():raise ValueError('Inspection canceled.')
        u=[original.vertices[i] for i in x];v=[edited.vertices[i] for i in y]
        ratios=[dist(v[i],v[(i+1)%3])/d for i in range(3) if (d:=dist(u[i],u[(i+1)%3]))>1e-5]
        if ratios and max(ratios)>2.0:
            b.stretched+=1
            if len(b.stretch_points)<1000:b.stretch_points.append(tuple(sum(t[i] for t in v)/3 for i in range(3)))
    return b
