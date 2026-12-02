"""Bounded, preview-only scalp fit using ray intersections with the reference head.

No NIF writes, topology changes or assumption that a hair alpha hole is clipping.
"""
import math


def dot(a,b):return sum(x*y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def smooth(t):
    t=max(0.,min(1.,t));return t*t*(3-2*t)

class ScalpSurface:
    def __init__(self,head):
        b=head.bounds;self.h=b[2][1]-b[2][0];self.w=b[0][1]-b[0][0];self.d=b[1][1]-b[1][0];self.lo=b[2][0]
        # Use the upper head, not the neck/nose extrema, to estimate the skull center.
        ring=[v for v in head.vertices if .65<=(v[2]-self.lo)/max(self.h,1e-9)<=.83]
        self.origin=(sum(b[0])/2,sum(b[1])/2,self.lo+.70*self.h)
        if ring:
            yy=[v[1] for v in ring];self.origin=(self.origin[0],(min(yy)+max(yy))/2,self.origin[2])
        base=min(self.w,self.d)
        self.limit=.34*base;self.gap=.018*base;self.inward=.14*base
        triangles=[]
        for face in head.faces:
            vs=tuple(sub(head.vertices[i],self.origin) for i in face)
            if max(v[2] for v in vs)<-.26*self.h:continue
            bounds=tuple((min(v[i] for v in vs),max(v[i] for v in vs)) for i in range(3))
            triangles.append((bounds,vs[0],sub(vs[1],vs[0]),sub(vs[2],vs[0])))
        self.tree=self.build(triangles)
    @classmethod
    def build(cls,ts):
        if not ts:return None
        b=tuple((min(t[0][i][0] for t in ts),max(t[0][i][1] for t in ts)) for i in range(3))
        if len(ts)<=8:return b,ts,None,None
        axis=max(range(3),key=lambda i:b[i][1]-b[i][0]);ts.sort(key=lambda t:sum(t[0][axis]));mid=len(ts)//2
        return b,None,cls.build(ts[:mid]),cls.build(ts[mid:])
    @staticmethod
    def intersects(b,d):
        near,far=0.,float('inf')
        for (lo,hi),u in zip(b,d):
            if abs(u)<1e-10:
                if lo>0 or hi<0:return False
            else:
                a,c=sorted((lo/u,hi/u));near=max(near,a);far=min(far,c)
                if near>far:return False
        return True
    def radius(self,d):
        far=0.;stack=[self.tree]
        while stack:
            node=stack.pop()
            if node is None or not self.intersects(node[0],d):continue
            _,ts,left,right=node
            if ts is None:stack.extend((left,right));continue
            for _,a,e1,e2 in ts:
                p=cross(d,e2);det=dot(e1,p)
                if abs(det)<1e-10:continue
                s=tuple(-x for x in a);u=dot(s,p)/det
                if not -1e-7<=u<=1.0000001:continue
                q=cross(s,e1);v=dot(d,q)/det
                if v<-1e-7 or u+v>1.0000001:continue
                t=dot(e2,q)/det
                if t>far:far=t
        return far
    def query(self,v):
        delta=sub(v,self.origin);r=math.sqrt(dot(delta,delta));t=(v[2]-self.lo)/self.h
        if r<1e-6 or t<=.49:return None
        d=tuple(x/r for x in delta)
        # Preserve lower strands and forward-facing fringe, including the forehead.
        weight=smooth((t-.49)/.075)*max(smooth((.28-d[1])/.38),smooth((t-.80)/.12)*smooth((.82-d[1])/.45))
        if weight<=1e-5:return None
        surface=self.radius(d)
        if not surface:return None
        return d,r,surface,weight


def surface_for(head):
    b=head.bounds;spans=[hi-lo for lo,hi in b]
    if min(spans)<=1e-5 or not head.faces or len(head.faces)>30000:return None
    surface=getattr(head,'_scalp_surface_v2',None)
    if surface is None:surface=head._scalp_surface_v2=ScalpSurface(head)
    return surface


def fit_hair(mesh,head):
    """Return new coordinates and fit statistics. Preserve indices/UVs exactly."""
    surface=surface_for(head)
    if surface is None or not mesh.faces or len(mesh.vertices)>50000:return mesh.vertices,0,0
    # Weld displacement decisions for UV seam duplicates, not the mesh itself.
    queries={};directions=[];amount=[];deep=0
    for v in mesh.vertices:
        if v not in queries:queries[v]=surface.query(v)
        q=queries[v];directions.append(q)
        a=0.
        if q:
            _,r,s,w=q
            clearance=r-s
            # Conform toward a small shell around the scalp: outward if clipping,
            # inward when floating noticeably above the scalp.
            delta=surface.gap-clearance
            if 0<delta<=surface.limit:a=delta*w
            elif delta>surface.limit:deep+=1
            elif delta<0 and -delta<=surface.inward:a=delta*0.58*w
        amount.append(a)
    # Hair cards can intersect between vertices even when their corners clear the
    # skull. Check face centers on eligible near-surface triangles, then lift the
    # existing corners coherently. Do not stretch cards anchored deep in the head.
    extra=[0.]*len(amount)
    for f in mesh.faces:
        qs=[directions[i] for i in f]
        if not all(q and q[3]>.35 and abs(q[2]-q[1])<=surface.limit for q in qs):continue
        center=tuple(sum(mesh.vertices[i][j]+directions[i][0][j]*amount[i] for i in f)/3 for j in range(3))
        q=surface.query(center)
        if not q:continue
        _,r,s,w=q;needed=surface.gap-(r-s)
        if 0<needed<=surface.limit:
            for i in f:extra[i]=max(extra[i],needed*w*1.12)
    # A smooth, single-ring propagation avoids a jagged transition at card edges.
    shifted=[max(-surface.inward,min(surface.limit,a+e)) for a,e in zip(amount,extra)];smooth_shift=list(shifted)
    for f in mesh.faces:
        positive=max(shifted[j] for j in f);negative=min(shifted[j] for j in f)
        for i in f:
            q=directions[i]
            if not (q and abs(q[2]-q[1])<=max(surface.limit,surface.inward)):continue
            if positive>0:smooth_shift[i]=max(smooth_shift[i],.42*positive*q[3])
            if negative<0 and shifted[i]<0:smooth_shift[i]=min(smooth_shift[i],.35*negative*q[3])
    def choose(old,new):
        return new if abs(new)>abs(old) else old
    welded={}
    for v,a in zip(mesh.vertices,smooth_shift):welded[v]=choose(welded.get(v,0.),a)
    out=[];moved=0
    for v,q in zip(mesh.vertices,directions):
        a=welded[v]
        if q and abs(a)>1e-6:
            out.append(tuple(x+u*a for x,u in zip(v,q[0])));moved+=1
        else:out.append(v)
    return out,moved,deep


def preferred_bind(mesh,head):
    """Use the bind candidate only if it is plausibly aligned and fits better.

    A candidate is not accepted just because it is closer to the head center.
    Compare sampled scalp clearance and bound displacement; avoid selecting a
    grossly offset candidate merely because it no longer intersects.
    """
    bind=mesh.bind_vertices
    if not bind or len(bind)!=len(mesh.vertices) or len(bind)<3:return False
    surface=surface_for(head)
    if surface is None:return False
    b=mesh.bounds;bb=tuple((min(v[i] for v in bind),max(v[i] for v in bind)) for i in range(3));h=surface.h
    if any(abs(sum(b[i])-sum(bb[i]))/2>.30*h for i in range(3)):return False
    if any(abs((b[i][1]-b[i][0])-(bb[i][1]-bb[i][0]))>.30*h for i in range(3)):return False
    def score(vs):
        values=[]
        for v in vs[::max(1,len(vs)//384)]:
            q=surface.query(v)
            if q:
                _,r,s,w=q
                # Penalize deep intersection and excessive floating equally.
                values.append((max(0.,s-r)*2+max(0.,r-s-.15*h))*w)
        return (sum(values)/len(values),len(values)) if values else (float('inf'),0)
    old,n=score(mesh.vertices);new,m=score(bind)
    return n>=8 and m>=.75*n and new<old*.65 and old-new>.008*h


def estimate_attachment_offset(mesh,head):
    """Estimate a rigid translation (% head height) for unresolved hair only.

    Compare the inner hair envelope with the head surface in angular sectors,
    not the outer style bounds. Long tails and outer volume are not anchors.
    Return neutral on sparse/ambiguous data. No scaling or source edits.
    """
    surface=surface_for(head)
    if surface is None or len(mesh.vertices)>50000:return (0,0,0)
    h=surface.h;origin=surface.origin;unit=min(surface.w,surface.d)
    if unit<1e-5:return (0,0,0)
    # Spatially deduplicate vertices (including UV seams) before sampling. Only
    # retain skull-height geometry; outlying tips/buns do not dominate the fit.
    step=unit/32;cells={}
    for v in mesh.vertices:
        if v[2]<surface.lo+.51*h or v[2]>surface.lo+1.22*h:continue
        p=sub(v,origin)
        if dot(p,p)>(1.4*max(surface.w,surface.d))**2:continue
        cells.setdefault(tuple(round(x/step) for x in p),p)
    points=[cells[k] for k in sorted(cells)]
    if len(points)<24:return (0,0,0)
    if len(points)>192:points=[points[i*len(points)//192] for i in range(192)]
    radii={}
    def query(p):
        r=math.sqrt(dot(p,p))
        if r<unit*.04:return None
        d=tuple(x/r for x in p)
        # Quantized ray cache for bounded work across candidate translations.
        k=tuple(round(x*20) for x in d)
        if k not in radii:
            norm=math.sqrt(dot(k,k));radii[k]=surface.radius(tuple(x/norm for x in k)) if norm else 0.
        radius=radii[k]
        return (d,r-radius) if radius else None
    sectors={}
    for p in points:
        q=query(p)
        if q is None:continue
        d,gap=q
        # Exclude face-level fringe and hair tips. Upper-front crown can anchor.
        if d[1]>.40 and d[2]<.48:continue
        if gap>unit*.60 or gap<-unit*.36:continue
        key=(int((math.atan2(d[1],d[0])+math.pi)/(math.pi/4))%8, int(d[2]>.48))
        sectors.setdefault(key,[]).append(p)
    sectors=[ps for ps in sectors.values() if len(ps)>=3]
    if len(sectors)<4 or sum(map(len,sectors))<24:return (0,0,0)
    def score(offset):
        delta=tuple(x*h/100 for x in offset);loss=0.
        for ps in sectors:
            residuals=[]
            for p in ps:
                q=query(tuple(x+y for x,y in zip(p,delta)))
                residuals.append((q[1]-surface.gap)/unit if q else -.35)
            residuals.sort()
            # Lower quartile represents the inner shell; don't try to flatten
            # intentional outer volume. Penalize penetration across the sector.
            inner=residuals[len(residuals)//4]
            loss+=min(.5,abs(inner)) + 2*sum(max(0.,-v-.015) for v in residuals)/len(residuals)
        # Prefer no motion unless the measured fit is materially better.
        return loss/len(sectors)+.12*math.sqrt(dot(delta,delta))/unit
    neutral=(0,0,0);baseline=score(neutral);best=neutral;best_score=baseline
    # Coarse-to-fine coordinate search, bounded to 18% of head height and 25%
    # of skull width/depth. The style's actual dimensions are never rescaled.
    limits=(min(12,25*surface.w/h),min(18,35*surface.d/h),min(15,35*unit/h))
    for stride in (8,4,2,1):
        for _ in range(2):
            start=best
            for axis in range(3):
                for sign in (-1,1):
                    v=list(best);v[axis]=round(max(-limits[axis],min(limits[axis],v[axis]+sign*stride)),1);v=tuple(v)
                    s=score(v)
                    if s<best_score-1e-7:best,best_score=v,s
            if best==start:break
    if baseline-best_score<max(.012,baseline*.12):return neutral
    return best
