"""Bounded, continuous reference-space sculpt operations. Shared by preview and NIF bake."""
import math

TOOLS=('Grab','Inflate','Deflate','Smooth','Mask','Unmask')
LIMIT=256

def validate(strokes):
    if not isinstance(strokes,list) or len(strokes)>LIMIT:raise ValueError('Too many sculpt dabs (maximum 256)')
    out=[]
    for item in strokes:
        if not isinstance(item,(list,tuple)) or len(item)!=7:raise ValueError('Invalid sculpt dab')
        scope,tool,center,radius,vector,strength,mirror=item
        if scope not in ('Body','Face') or tool not in TOOLS or type(mirror) is not bool:raise ValueError('Invalid sculpt tool')
        def number(v):return type(v) in (float,int) and math.isfinite(v)
        if not all(isinstance(v,(tuple,list)) and len(v)==3 and all(number(x) and abs(x)<=1e6 for x in v) for v in (center,vector)):raise ValueError('Invalid sculpt coordinates')
        if not number(radius) or not .01<=radius<=10000 or not number(strength) or not 0<=strength<=1:raise ValueError('Invalid sculpt radius/strength')
        if tool=='Grab' and math.hypot(*vector)>radius*2+1e-6:raise ValueError('Grab displacement exceeds brush limit')
        if tool in ('Inflate','Deflate','Smooth') and abs(math.hypot(*vector)-1)>1e-3:raise ValueError('Invalid sculpt normal')
        out.append([scope,tool,list(map(float,center)),float(radius),list(map(float,vector)),float(strength),mirror])
    return out

def active(c,scope=None):
    return any(s[1] not in ('Mask','Unmask') and (scope is None or s[0]==scope) for s in getattr(c,'sculpt_strokes',[]))

class Field:
    def __init__(self,strokes,scope,cx):
        self.ops=[]
        for s,tool,center,radius,vector,strength,mirror in strokes:
            if s!=scope:continue
            variants=[(tuple(center),tuple(vector))]
            if mirror and abs(center[0]-cx)>1e-6:variants.append(((2*cx-center[0],center[1],center[2]),(-vector[0],vector[1],vector[2])))
            elif mirror:variants=[(tuple(center),(0.,vector[1],vector[2]))] if tool=='Grab' else variants
            self.ops.append((tool,variants,radius,strength))
    @staticmethod
    def weight(p,center,r):
        dx=p[0]-center[0];dy=p[1]-center[1];dz=p[2]-center[2]
        if abs(dx)>=r or abs(dy)>=r or abs(dz)>=r:return 0.
        t=(dx*dx+dy*dy+dz*dz)/(r*r)
        return (1-t)**2 if t<1 else 0.
    def mask(self,p):
        m=0.
        for tool,variants,r,s in self.ops:
            if tool not in ('Mask','Unmask'):continue
            w=max(self.weight(p,c,r) for c,v in variants)
            # Fully protect the inner half of the brush, feather edges.
            w=min(1.,w*2)*s
            m=m+(1-m)*w if tool=='Mask' else m*(1-w)
        return m
    def apply(self,p,base,edge):
        # Mask dabs affect sculpt strokes only, including earlier dabs; no topology changes.
        edge*=1-self.mask(p)
        if edge<=0:return base
        q=list(base)
        for tool,variants,r,s in self.ops:
            if tool in ('Mask','Unmask'):continue
            weights=[self.weight(p,c,r) for c,v in variants];total=sum(weights)
            if not total:continue
            # Overlapping mirrored brushes blend instead of doubling displacement.
            for (c,v),w in zip(variants,weights):
                if not w:continue
                k=w/max(1.,total)*s*edge
                if tool=='Grab':delta=v
                elif tool=='Smooth':
                    # Local tangent-plane relaxation, not global topology smoothing.
                    dist=sum((p[i]-c[i])*v[i] for i in range(3));delta=tuple(-dist*x*.5 for x in v)
                else:delta=tuple(x*r*.18*(1 if tool=='Inflate' else -1) for x in v)
                for i in range(3):q[i]+=delta[i]*k
        return tuple(q)

def hit(camera,mesh,reference,x,y,allowed=None):
    """Nearest projected triangle; map hit barycentrically to undeformed reference."""
    if not mesh or not reference or mesh.faces!=reference.faces or len(mesh.vertices)!=len(reference.vertices):return None
    projected=[camera.project(*v) for v in mesh.vertices];best=None
    for idx,(a,b,c) in enumerate(mesh.faces):
        p,q,r=projected[a],projected[b],projected[c]
        if x<min(p[0],q[0],r[0]) or x>max(p[0],q[0],r[0]) or y<min(p[1],q[1],r[1]) or y>max(p[1],q[1],r[1]):continue
        ux,uy=q[0]-p[0],q[1]-p[1];vx,vy=r[0]-p[0],r[1]-p[1];det=ux*vy-uy*vx
        if abs(det)<1e-8:continue
        u=((x-p[0])*vy-(y-p[1])*vx)/det;v=(ux*(y-p[1])-uy*(x-p[0]))/det
        if u<0 or v<0 or u+v>1:continue
        depth=p[2]*(1-u-v)+q[2]*u+r[2]*v
        if best is not None and depth>=best[0]:continue
        A,B,C=(reference.vertices[i] for i in (a,b,c));center=tuple(A[i]*(1-u-v)+B[i]*u+C[i]*v for i in range(3));U=tuple(B[i]-A[i] for i in range(3));V=tuple(C[i]-A[i] for i in range(3));normal=(U[1]*V[2]-U[2]*V[1],U[2]*V[0]-U[0]*V[2],U[0]*V[1]-U[1]*V[0]);length=math.hypot(*normal)
        if length<1e-8:continue
        ray=camera.ray(x,y)[1];sign=-1 if sum(a*b for a,b in zip(normal,ray))>0 else 1
        best=(depth,center,tuple(sign*n/length for n in normal),idx)
    return best[1:3] if best and (allowed is None or best[3] in allowed) else None

def drag_vector(camera,dx,dy,radius):
    c,s,sp,cp=camera.axes();r=dx/camera.scale;u=-dy/camera.scale
    v=(r*c-u*sp*s,r*s+u*sp*c,u*cp/camera.exaggeration);n=math.hypot(*v)
    return tuple(x*min(1.,radius*1.5/max(n,1e-9)) for x in v)
