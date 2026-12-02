"""Planar modular snapping for upright, cardinally rotated interior models.

Mesh bounds are local-space AABBs, not collision shapes. No project mutation.
"""
import math
from ftt.construction.construction import snapped
from interiors import EXTENT

GRID_STEPS=(8,16,32,64,128,256,512)
EDGE_STEPS=(8,16,32,64,128,256)

def capture_distance(tolerance, pixels_per_unit, pixels=14):
    """Keep magnets usable when zoomed out; retain configured minimum range."""
    if not tolerance:return 0
    return max(tolerance,min(256.,pixels/max(.0001,pixels_per_unit)))


def local_box(bounds,obj):
    """Exact rotated AABB for cardinal rotations; reject tilted/diagonal pieces."""
    if bounds is None or abs(math.remainder(obj.get('angle_x',0),360))>1e-5 or abs(math.remainder(obj.get('angle_y',0),360))>1e-5:return None
    angle=obj.get('angle',0);q=round(angle/90)
    if abs(angle-q*90)>1e-5:return None
    k=obj.get('scale',1);x,y,z=[tuple(v*k for v in b) for b in bounds]
    neg=lambda b:(-b[1],-b[0])
    a,b=((x,y),(y,neg(x)),(neg(x),neg(y)),(neg(y),x))[q%4]
    if min(a[1]-a[0],b[1]-b[0])<1e-5:return None
    return a,b,z


def translated(box,xyz):
    return tuple((a+p,b+p) for (a,b),p in zip(box,xyz))


def snap_position(obj,x,y,objects,bounds_for,grid=0,tolerance=0,axis_lock=None,*,unbounded=False,extent=None):
    """Return x,y and optional target slot. Edge snapping wins over grid.

    Only snap a pair when one footprint face touches the other and their
    perpendicular intervals overlap. Align matching ends/centers if nearby.
    Z is intentionally unchanged. Bounds must be available for both pieces.
    """
    def legal(p):return all(math.isfinite(v) and (0<=v<extent if extent is not None else abs(v)<1e8 if unbounded else 0<=v<EXTENT) for v in p)
    fallback=tuple(snapped(v,grid) if axis_lock in (None,i) else v for i,v in enumerate((x,y))) if grid else (x,y)
    if not tolerance:return *fallback,None
    local=local_box(bounds_for(obj['base']),obj)
    if local is None:return *fallback,None
    z=obj['offset'];raw=(x,y);cur=translated(local,(x,y,z));best=None
    for target in objects:
        if target['slot']==obj.get('slot'):continue
        # AABB checks use cached mesh bounds; do not load meshes on pointer motion.
        other=local_box(bounds_for(target['base']),target)
        if other is None:continue
        tb=translated(other,(target['x'],target['y'],target['offset']))
        if cur[2][0]>tb[2][1]+8 or tb[2][0]>cur[2][1]+8:continue
        for axis in (0,1):
            if axis_lock is not None and axis!=axis_lock:continue
            j=1-axis;lo,hi=cur[j];a,b=tb[j]
            if hi<a-tolerance or lo>b+tolerance:continue
            for da in (tb[axis][0]-cur[axis][1],tb[axis][1]-cur[axis][0]):
                if abs(da)>tolerance:continue
                align=[a-lo,b-hi,(a+b-lo-hi)/2]
                # Prefer end/center alignment when close; otherwise slide along edge.
                near=[d for d in align if abs(d)<=tolerance]
                db=min(near,key=abs) if near else 0
                if not near and grid:
                    gd=fallback[j]-raw[j]
                    if lo+gd<b and hi+gd>a:db=gd
                if axis_lock is not None:db=0
                if min(hi+db,b)-max(lo+db,a)<=1e-5:continue
                p=list(raw);p[axis]+=da;p[j]+=db
                if not legal(p):continue
                rank=(math.hypot(da,db),abs(da),target['slot'],axis)
                if best is None or rank<best[0]:best=(rank,p,target['slot'])
    if best:return (*best[1],best[2])
    if grid and fallback!=(x,y):
        # Rounding can put a piece near a neighbor even if the raw cursor is just outside capture range.
        return snap_position(obj,*fallback,objects,bounds_for,0,tolerance,axis_lock,unbounded=unbounded,extent=extent)
    return *fallback,None


def draw_footprint(canvas,camera,obj,bounds,color,tag='snap_hint'):
    """Shared projected modular-snap target outline."""
    box=local_box(bounds,obj)
    if box:
        ((x1,x2),(y1,y2),(_,z))=translated(box,(obj['x'],obj['y'],obj['offset']))
        points=[camera.project(x,y,z)[:2] for x,y in ((x1,y1),(x2,y1),(x2,y2),(x1,y2),(x1,y1))]
        canvas.create_line(*[v for point in points for v in point],fill=color,width=2,dash=(5,3),tags=tag)
    else:
        x,y=camera.project(obj['x'],obj['y'],obj['offset'])[:2];canvas.create_oval(x-5,y-5,x+5,y+5,outline=color,width=2,tags=tag)
