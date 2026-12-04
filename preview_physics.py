"""Editor-only walk simulation using visible triangles, never Havok collision.
All coordinates are game units. Rendering and camera visibility are irrelevant.
"""
from interiors import location_extent
import math
from dataclasses import dataclass
from collections import defaultdict
from ftt.construction.interior_floor import clip_plane
from mesh_view import world_vertices

RADIUS=22.0
HEIGHT=128.0
STEP=32.0
GRAVITY=650.0
SKIN=1.0
BUCKET=128


def segment_distance2(x,y,a,b):
    dx=b[0]-a[0];dy=b[1]-a[1];n=dx*dx+dy*dy
    t=max(0.,min(1.,((x-a[0])*dx+(y-a[1])*dy)/n)) if n else 0.
    return (x-a[0]-t*dx)**2+(y-a[1]-t*dy)**2


def plane_height(a,b,c,x,y):
    u=b[0]-a[0];v=b[1]-a[1];p=c[0]-a[0];q=c[1]-a[1];d=u*q-v*p
    if abs(d)<1e-8:return None
    i=((x-a[0])*q-(y-a[1])*p)/d;j=(u*(y-a[1])-v*(x-a[0]))/d
    if min(i,j,1-i-j)<-1e-7:return None
    return a[2]+i*(b[2]-a[2])+j*(c[2]-a[2])

@dataclass(frozen=True)
class Triangle:
    points:tuple
    bounds:tuple
    walkable:bool

    @classmethod
    def make(cls,p):
        a,b,c=p;u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
        nx=u[1]*v[2]-u[2]*v[1];ny=u[2]*v[0]-u[0]*v[2];nz=u[0]*v[1]-u[1]*v[0]
        return cls(tuple(p),tuple((min(s),max(s)) for s in zip(*p)),abs(nz)>1e-8 and nz*nz>=nx*nx+ny*ny)

class Geometry:
    def __init__(self,mesh=None,vertices=None):
        self.mesh=mesh;self.triangles=[];self.grid=defaultdict(list);self.large=[];self.bounds=None
        if mesh is None or not vertices:return
        self.bounds=tuple((min(axis),max(axis)) for axis in zip(*vertices))
        for face in mesh.faces:
            t=Triangle.make(tuple(vertices[i] for i in face));idx=len(self.triangles);self.triangles.append(t)
            (x0,x1),(y0,y1),_=t.bounds
            a,b,c,d=map(lambda v:math.floor(v/BUCKET),(x0,x1,y0,y1))
            if (b-a+1)*(d-c+1)>256:self.large.append(idx);continue
            for i in range(a,b+1):
                for j in range(c,d+1):self.grid[i,j].append(idx)
    def near(self,x,y,r=RADIUS):
        if self.bounds is None:return
        (a,b),(c,d),_=self.bounds
        if x+r<a or x-r>b or y+r<c or y-r>d:return
        ids=set(self.large)
        for i in range(math.floor((x-r)/BUCKET),math.floor((x+r)/BUCKET)+1):
            for j in range(math.floor((y-r)/BUCKET),math.floor((y+r)/BUCKET)+1):ids.update(self.grid.get((i,j),()))
        for i in ids:
            t=self.triangles[i];(a,b),(c,d),_=t.bounds
            if a<=x+r and b>=x-r and c<=y+r and d>=y-r:yield t

class Scene:
    def __init__(self,geometry=(),terrain=None,limits=None):
        self.geometry=geometry;self.terrain=terrain;self.limits=limits
    def near(self,x,y):
        for g in self.geometry:yield from g.near(x,y)
    def clamp(self,x,y):
        if self.limits:
            a,b,c,d=self.limits;x=max(a+RADIUS,min(b-RADIUS,x));y=max(c+RADIUS,min(d-RADIUS,y))
        return x,y
    def support(self,x,y,top):
        """Highest walkable surface under the footprint, never overhead floors."""
        values=[]
        # Peripheral support permits stepping onto stair treads before the center crosses.
        samples=[(x,y)]+[(x+(RADIUS+.1)*math.cos(i*math.pi/4),y+(RADIUS+.1)*math.sin(i*math.pi/4)) for i in range(8)]
        if self.terrain:
            z=self.terrain(x,y)
            if z<=top:values.append(z)
        for g in self.geometry:
            for t in g.near(x,y,RADIUS+.1):
                if not t.walkable or t.bounds[2][0]>top:continue
                for px,py in samples:
                    z=plane_height(*t.points,px,py)
                    if z is not None and z<=top:values.append(z)
        return max(values,default=None)
    def blocked(self,x,y,z):
        if self.terrain and self.terrain(x,y)>z+SKIN:return True
        lo=z+SKIN;hi=z+HEIGHT
        for t in self.near(x,y):
            if t.bounds[2][1]<=lo or t.bounds[2][0]>=hi:continue
            poly=clip_plane(t.points,2,lo,1);poly=clip_plane(poly,2,hi,-1)
            if not poly:continue
            # A vertical triangle projects to a line; the edge test also covers it.
            if any(segment_distance2(x,y,a,b)<RADIUS**2 for a,b in zip(poly,poly[1:]+poly[:1])):return True
            if any(plane_height(poly[0],poly[i],poly[i+1],x,y) is not None for i in range(1,len(poly)-1)):return True
        return False
    def clearance(self,x,y,z):
        floor=self.support(x,y,z+STEP)
        if self.blocked(x,y,z):return 'Obstructed: player body intersects geometry'
        if floor is None:return 'No loaded walkable floor below arrival'
        if floor<z-STEP:return 'Arrival above floor: player will fall'
        if floor>z+SKIN:return 'Arrival intersects or is below floor'
        return 'Clear at current position (visual geometry)'

@dataclass
class Walker:
    velocity:float=0.
    grounded:bool=False
    anchor:tuple|None=None
    note:str=''
    suspended:bool=False
    def reset(self):
        self.velocity=0.;self.grounded=False;self.anchor=None;self.note='';self.suspended=False
    def move(self,scene,pos,dx,dy,dt):
        x,y,z=pos
        if self.anchor is None:self.anchor=pos
        self.note='';self.suspended=False
        # Small horizontal and time steps prevent sprinting through thin walls.
        n=max(1,math.ceil(math.hypot(dx,dy)/8),math.ceil(dt/.025));dt/=n;dx/=n;dy/=n
        for _ in range(n):
            support=scene.support(x,y,z+STEP)
            if support is not None and z-2<=support<=z+STEP and not scene.blocked(x,y,support):
                z=support;self.velocity=0.;self.grounded=True;self.anchor=(x,y,z)
            else:self.grounded=False
            def attempt(tx,ty):
                tx,ty=scene.clamp(tx,ty)
                floor=scene.support(tx,ty,z+STEP if self.grounded else z+SKIN)
                if scene.terrain and self.grounded:
                    before=scene.terrain(x,y);after=scene.terrain(tx,ty)
                    if z<=before+2 and floor is not None and abs(floor-after)<.01 and after-before>math.hypot(tx-x,ty-y)+SKIN:return None
                nz=max(z,floor) if floor is not None and self.grounded else z
                if scene.blocked(tx,ty,nz):return None
                return tx,ty,nz
            if dx or dy:
                p=attempt(x+dx,y+dy)
                if p is None:
                    # Slide along walls, rather than stopping both axes.
                    p=attempt(x+dx,y) if dx else None
                    if p is None and dy:p=attempt(x,y+dy)
                    self.note='Movement blocked'
                if p is not None:x,y,z=p
            floor=scene.support(x,y,z+SKIN)
            if floor is not None and abs(z-floor)<=2:
                z=floor;self.velocity=0.;self.grounded=True;self.anchor=(x,y,z);continue
            self.grounded=False;self.velocity=max(-1200.,self.velocity-GRAVITY*dt);nz=z+self.velocity*dt
            if floor is not None and nz<=floor:
                if not scene.blocked(x,y,floor):z=floor;self.velocity=0.;self.grounded=True;self.anchor=(x,y,z);continue
            if scene.blocked(x,y,nz):self.velocity=0.;self.note='Vertical movement blocked';continue
            if floor is None and nz<self.anchor[2]-512:
                x,y,z=self.anchor;self.velocity=0.;self.suspended=True;self.note='No loaded floor — returned to last safe position; use Fly to inspect';break
            z=nz
        return x,y,z

class CollisionCache:
    """Cache transformed local meshes independently of camera frustum and render LOD."""
    def __init__(self):self.cache={};self.missing=0;self.epoch=None
    def clear(self):self.cache.clear();self.epoch=None
    def scene(self,preview):
        from preview_travel import portals
        from ftt.travel.door_network import EXTERIOR
        app=preview.app;cam=preview.camera;w=preview.scene_world() if hasattr(preview,'scene_world') else app.world;location=preview.location()
        epoch=(id(w),location,app.mesh_epoch)
        if epoch!=self.epoch:self.clear();self.epoch=epoch
        active={};self.missing=0;models={};terrain=None;limits=None
        if location==EXTERIOR:terrain=w.height;limits=(0,w.size*4096,0,w.height_cells*4096)
        elif preview.original_terrain:
            mesh,o=preview.original_terrain;key=('land',id(mesh));active[key]=self.cache.get(key) or Geometry(mesh,world_vertices(mesh,o,o['offset']));limits=(o['x'],o['x']+4096,o['y'],o['y']+4096)
        elif preview.original_location is None and getattr(preview,'original_cell_id',None) is None:limits=(0,location_extent(w,location),0,location_extent(w,location))
        items=preview.objects()+[p.obj for p in (preview.portal_candidates() if hasattr(preview,"portal_candidates") else portals(w,location,app.game_master)) if p.generated]
        for o in sorted(items,key=lambda o:(o['x']-cam.x)**2+(o['y']-cam.y)**2):
            # Prefer nearby missing models; loaded large meshes can extend beyond their origins.
            distance=math.hypot(o['x']-cam.x,o['y']-cam.y);base=o['base']
            if base not in models:
                cached=app.mesh_cache.get(base)
                models[base]=cached[0] if cached is not None else app.mesh_for(base) if distance<2048 else None
            mesh=models[base]
            if mesh is None or not mesh.vertices:
                if distance<768 and not (app.game_master and getattr(app.game_master.entries.get(base),'typ',None)=='LIGH'):self.missing+=1
                continue
            radius=max(abs(v) for pair in mesh.bounds for v in pair)*o['scale']*1.74
            if distance>radius+768:continue
            z=preview.z(o);key=(o['slot'],id(mesh),o['x'],o['y'],z,o['angle'],o['scale'],o.get('angle_x',0),o.get('angle_y',0))
            active[key]=self.cache.get(key) or Geometry(mesh,world_vertices(mesh,o,z))
        self.cache=active
        return Scene(tuple(active.values()),terrain,limits)
