"""One-shot floor alignment using transformed visible NIF triangles, not Havok.
No work is done during redraw or mouse motion. Footprint is a conservative AABB.
"""
import math
from itertools import product
from mesh_view import world_vertices


def bounds(vertices):
    return tuple((min(p), max(p)) for p in zip(*vertices))


def clip_plane(poly, axis, limit, sign):
    out=[]
    if not poly:return out
    a=poly[-1]; da=sign*(a[axis]-limit)
    for b in poly:
        db=sign*(b[axis]-limit)
        if (da>=0)!=(db>=0):
            t=da/(da-db)
            out.append(tuple(x+(y-x)*t for x,y in zip(a,b)))
        if db>=0:out.append(b)
        a,da=b,db
    return out


def surface_height(mesh, vertices, footprint):
    """Highest reasonably horizontal triangle inside the XY footprint."""
    best=None
    for a,b,c in mesh.faces:
        p,q,r=vertices[a],vertices[b],vertices[c]
        if any(max(p[i],q[i],r[i])<=lo or min(p[i],q[i],r[i])>=hi for i,(lo,hi) in enumerate(footprint)):continue
        u=[q[i]-p[i] for i in range(3)];v=[r[i]-p[i] for i in range(3)]
        nx=u[1]*v[2]-u[2]*v[1];ny=u[2]*v[0]-u[0]*v[2];nz=u[0]*v[1]-u[1]*v[0]
        # Ignore vertical walls and slopes steeper than 45 degrees; winding varies.
        if abs(nz)<1e-8 or nz*nz<nx*nx+ny*ny:continue
        poly=[p,q,r]
        for i,(lo,hi) in enumerate(footprint):
            poly=clip_plane(poly,i,lo,1);poly=clip_plane(poly,i,hi,-1)
        if len(poly)<3:continue
        # Ignore mere edge contact (zero projected area).
        area=sum((a[0]-poly[0][0])*(b[1]-poly[0][1])-(a[1]-poly[0][1])*(b[0]-poly[0][0]) for a,b in zip(poly[1:],poly[2:]))
        if abs(area)<1e-6:continue
        h=max(p[2] for p in poly)
        if best is None or h>best:best=h
    return best


def floor_alignment(obj, mesh, neighbors):
    """neighbors: (object, mesh, is_floor). Return new Z, support slot, overlap slots.
    The closest eligible floor top wins; do not lift through a high overhead floor.
    """
    if not mesh or not mesh.vertices:return None
    box=bounds(world_vertices(mesh,obj,obj['offset'])); bottom,top=box[2]
    if min(hi-lo for lo,hi in box[:2])<1e-5:return None
    candidates=[];other_boxes=[]
    for other,m,is_floor in neighbors:
        if other['slot']==obj['slot'] or not m or not m.vertices:continue
        # Broad phase: transform just the 8 local box corners before expanding
        # a potentially large mesh. Skip distant assets entirely.
        from ftt.construction.construction import rotate_vertex
        k=other['scale'];angles=(other.get('angle_x',0),other.get('angle_y',0),other['angle'])
        broad=bounds([(other['x']+k*x,other['y']+k*y,other['offset']+k*z) for x,y,z in (rotate_vertex(v,*angles) for v in product(*m.bounds))])
        if any(min(a[1],b[1])-max(a[0],b[0])<=1e-5 for a,b in zip(box[:2],broad[:2])):continue
        verts=world_vertices(m,other,other['offset']);ob=bounds(verts)
        if any(min(a[1],b[1])-max(a[0],b[0])<=1e-5 for a,b in zip(box[:2],ob[:2])):continue
        other_boxes.append((other['slot'],ob))
        if not is_floor:continue
        h=surface_height(m,verts,box[:2])
        if h is not None and h<=top+32:
            candidates.append((abs(h-bottom),-h,other['slot'],h))
    if not candidates:return None
    _,_,support,h=min(candidates);delta=h-bottom;z=obj['offset']+delta
    if not math.isfinite(z) or abs(z)>100000:return None
    adjusted=box[:2]+((bottom+delta,top+delta),)
    # Bounds overlap is a warning only; touching faces are not overlaps.
    overlaps=[slot for slot,b in other_boxes if slot!=support and all(min(x[1],y[1])-max(x[0],y[0])>.05 for x,y in zip(adjusted,b))]
    return z,support,overlaps
