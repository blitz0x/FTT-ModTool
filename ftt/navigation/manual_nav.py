"""Editable planar terrain triangulations, with an immutable cell perimeter.
All triangles (including blocked ones) tile the cell. Export filters by state.
Interior vertex moves preserve winding and full conforming topology. Splits
insert an interior vertex without changing any existing edge or neighbor cell.
"""
from collections import Counter
from copy import deepcopy

SIZE=4096
STEP=256
MAX_FACES=4096

def area(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

def boundary(p):return p[0] in (0,SIZE) or p[1] in (0,SIZE)

def perimeter():
    for x in range(0,SIZE,STEP):
        yield ((x,0),(x+STEP,0));yield ((x+STEP,SIZE),(x,SIZE))
    for y in range(0,SIZE,STEP):
        yield ((SIZE,y),(SIZE,y+STEP));yield ((0,y+STEP),(0,y))

PERIMETER=set(perimeter())

def from_tiles(tiles):
    from ftt.navigation.navigation import triangle_states,N
    vertices=[[x*STEP,y*STEP] for y in range(N+1) for x in range(N+1)]
    faces=[]
    for j in range(N):
        for i in range(N):
            a=j*(N+1)+i;b=a+1;c=b+N+1;d=c-1
            s,t=triangle_states(tiles[j*N+i]);faces.extend(([a,b,c,s],[a,c,d,t]))
    return dict(vertices=vertices,faces=faces)

def validate(mesh):
    if not isinstance(mesh,dict) or set(mesh)!={'vertices','faces'}:raise ValueError('Invalid manual navigation mesh')
    v,f=mesh['vertices'],mesh['faces']
    if not isinstance(v,list) or not isinstance(f,list) or not 3<=len(v)<=MAX_FACES or not 1<=len(f)<=MAX_FACES:raise ValueError('Manual mesh exceeds limits')
    if any(not isinstance(p,list) or len(p)!=2 or any(type(x) is not int or not 0<=x<=SIZE for x in p) for p in v):raise ValueError('Invalid manual vertex coordinates')
    points=list(map(tuple,v))
    if len(set(points))!=len(points):raise ValueError('Coincident navigation vertices')
    if {p for p in points if boundary(p)}!={p for e in PERIMETER for p in e}:raise ValueError('Cell boundary vertices must remain on the original grid')
    edges=Counter();used=set();total=0
    for face in f:
        if not isinstance(face,list) or len(face)!=4 or any(type(i) is not int for i in face) or not all(0<=i<len(v) for i in face[:3]) or face[3] not in (0,1,2):raise ValueError('Invalid manual triangle')
        a,b,c=face[:3];signed=area(v[a],v[b],v[c])
        if signed<=0:raise ValueError('Triangle would collapse or flip')
        total+=signed;used.update((a,b,c))
        edges.update(((points[a],points[b]),(points[b],points[c]),(points[c],points[a])))
    if len(used)!=len(v) or total!=2*SIZE*SIZE:raise ValueError('Mesh must cover the cell exactly')
    # Positive orientation plus cancellation of every internal oriented edge and
    # a single fixed perimeter implies winding number one throughout the cell.
    # This rejects gaps, overlapping faces, T junctions and nonmanifold edges.
    for e,n in edges.items():
        rev=e[::-1]
        if n!=1 or (edges[rev]!=0 if e in PERIMETER else edges[rev]!=1):raise ValueError('Nonconforming manual mesh edges')
    if any(edges[e]!=1 for e in PERIMETER):raise ValueError('Missing cell boundary edge')
    return mesh

def moved(mesh,index,x,y):
    if boundary(mesh['vertices'][index]):raise ValueError('Cell-border vertices are locked')
    result=deepcopy(mesh);result['vertices'][index]=[round(x),round(y)];return validate(result)

def split(mesh,index):
    if len(mesh['faces'])+2>MAX_FACES:raise ValueError('Manual triangle limit reached')
    result=deepcopy(mesh);v=result['vertices'];f=result['faces'];a,b,c,s=f[index];p=[round(sum(v[i][j] for i in (a,b,c))/3) for j in (0,1)];n=len(v);v.append(p);f[index:index+1]=[[a,b,n,s],[b,c,n,s],[c,a,n,s]];return validate(result)

def painted(mesh,index,state):
    if type(state) is not int or state not in (0,1,2):raise ValueError('Invalid walkability state')
    result=deepcopy(mesh);result['faces'][index][3]=state;return result

def hit_face(mesh,x,y):
    p=(x,y);v=mesh['vertices']
    for i,(a,b,c,s) in enumerate(mesh['faces']):
        if min(area(v[a],v[b],p),area(v[b],v[c],p),area(v[c],v[a],p))>=0:return i
    return None

def active_boundary(mesh):
    v=mesh['vertices'];result=set()
    for a,b,c,s in mesh['faces']:
        if not s:continue
        for i,j in ((a,b),(b,c),(c,a)):
            e=(tuple(v[i]),tuple(v[j]))
            if e in PERIMETER:result.add(e)
    return result

def flip_edge(mesh,a,b):
    """Replace a shared diagonal in a convex quad; do not move a state boundary."""
    f=mesh['faces'];v=mesh['vertices'];matches=[i for i,t in enumerate(f) if a in t[:3] and b in t[:3]]
    if len(matches)!=2:raise ValueError('Only shared interior edges can be flipped')
    i,j=matches;t,u=f[i],f[j]
    if t[3]!=u[3]:raise ValueError('Cannot flip an edge between different walkability states')
    c=next(k for k in t[:3] if k not in (a,b));d=next(k for k in u[:3] if k not in (a,b))
    if area(v[c],v[d],v[a])*area(v[c],v[d],v[b])>=0:raise ValueError('New diagonal would leave the quadrilateral')
    def face(x,y,z):return [x,y,z,t[3]] if area(v[x],v[y],v[z])>0 else [x,z,y,t[3]]
    result=deepcopy(mesh);result['faces'][i]=face(c,d,a);result['faces'][j]=face(c,d,b);return validate(result)

def nearest_edge(mesh,x,y):
    """Return nearest edge indices and distance in terrain units."""
    edges={tuple(sorted((a,b))) for i,j,k,_ in mesh['faces'] for a,b in ((i,j),(j,k),(k,i))};v=mesh['vertices']
    def distance(e):
        a,b=(v[i] for i in e);dx=b[0]-a[0];dy=b[1]-a[1];t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)));return ((x-a[0]-dx*t)**2+(y-a[1]-dy*t)**2)**.5
    edge=min(edges,key=lambda e:(distance(e),e));return edge,distance(edge)
