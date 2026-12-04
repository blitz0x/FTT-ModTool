"""Experimental layered interior navigation drafts; optional export in interior_nav_export.
Sample visible floor/ramp/stair meshes, retain distinct Z surfaces and inspect
step-compatible shared edges. Not a Havok collision or engine pathfinding solver.
"""
import hashlib,json,math,re
from collections import defaultdict
from ftt.construction.interior_floor import clip_plane
from mesh_view import world_vertices

from interiors import EXTENT, MAX_EXTENT, extent as cell_extent
MAX_FACES=16384
STEPS=(32,64,128)
STEP_HEIGHT=24
HEADROOM=128
DEFAULT_CLEARANCE=8
DEFAULT_GRID=32
KIT_SUPPORT_CATEGORIES=('Rooms & building kits','Walls','Doorways & windows')
KIT_FLOOR_BAND=48
# NIF diffuse paths are hints, not collision or authoritative surface flags.
_FLOOR_MATERIAL=re.compile(r'floor|flr|carpet|flooring|pavement|walkway|catwalk',re.I)
_NON_FLOOR_MATERIAL=re.compile(r'wall|ceiling|ceil|roof|trim|baseboard',re.I)


def material_faces_matching(mesh, pattern, exclude=None):
    """Named diffuse parts are hints, not authoritative collision metadata."""
    for first,count,path in getattr(mesh,'parts',()):
        if not path:continue
        name=path.replace('\\','/').rsplit('/',1)[-1]
        if pattern.search(name) and not (exclude and exclude.search(name)):
            yield from range(max(0,first),min(len(mesh.faces),first+count))


def navigation_category(entry):
    from interior_assets import interior_category
    if entry is None:return 'Unknown'
    cat=interior_category(entry)
    # A static with an opaque EditorID can still have a named floor material.
    # Keep furniture, doors, actors, clutter, and roof-only assets excluded.
    if entry.typ in ('STAT','SCOL') and cat=='Other assets':return 'Unclassified statics'
    return cat



def signature(cell):
    rows=[(o['slot'],o['base'],o['x'],o['y'],o['offset'],o['scale'],o['angle'],o.get('angle_x',0),o.get('angle_y',0)) for o in cell['objects'] if not o.get('arrival_marker')]
    return hashlib.sha256(json.dumps(sorted(rows),separators=(',',':')).encode()).hexdigest()


def validate(data, *, extent=None):
    if not isinstance(data,dict) or data.get('step') not in STEPS or not isinstance(data.get('source'),str) or len(data['source'])!=64:raise ValueError('Invalid interior navigation draft')
    boundary=cell_extent(data) if extent is None else cell_extent({'extent':extent})
    faces=data.get('faces');missing=data.get('missing',[])
    if not isinstance(faces,list) or len(faces)>MAX_FACES or not isinstance(missing,list) or len(missing)>1024 or any(type(n)!=int or n<=0 for n in missing):raise ValueError('Invalid interior navigation count')
    seen=set()
    for f in faces:
        if not isinstance(f,list) or len(f)!=4 or type(f[3])!=int or f[3] not in (0,1,2):raise ValueError('Invalid interior navigation face')
        for p in f[:3]:
            if not isinstance(p,list) or len(p)!=3 or not all(type(v) in (int,float) and math.isfinite(v) for v in p) or not 0<=p[0]<=boundary or not 0<=p[1]<=boundary or abs(p[2])>200000:raise ValueError('Invalid interior navigation vertex')
        a,b,c=f[:3];area=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        if area<=0:raise ValueError('Invalid interior navigation winding')
        k=tuple(sorted(tuple(p) for p in f[:3]))
        if k in seen:raise ValueError('Duplicate interior navigation triangle')
        seen.add(k)


def height(tri,x,y):
    a,b,c=tri;u=(b[0]-a[0],b[1]-a[1],b[2]-a[2]);v=(c[0]-a[0],c[1]-a[1],c[2]-a[2]);d=u[0]*v[1]-u[1]*v[0]
    if abs(d)<1e-8:return None
    s=((x-a[0])*v[1]-(y-a[1])*v[0])/d;t=(u[0]*(y-a[1])-u[1]*(x-a[0]))/d
    if min(s,t,1-s-t)<-1e-7:return None
    return a[2]+s*u[2]+t*v[2]


def slope_ok(t,limit):
    a,b,c=t;u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
    nx=u[1]*v[2]-u[2]*v[1];ny=u[2]*v[0]-u[0]*v[2];nz=u[0]*v[1]-u[1]*v[0]
    return abs(nz)>1e-8 and math.hypot(nx,ny)<=abs(nz)*limit+1e-8


def obstructs(tri,pts,clearance,lo,hi):
    if max(p[2] for p in tri)<=hi+STEP_HEIGHT or min(p[2] for p in tri)>=lo+HEADROOM:return False
    poly=clip_plane(tri,2,hi+STEP_HEIGHT,1)
    if not poly:return False
    poly=clip_plane(poly,2,lo+HEADROOM,-1)
    if not poly:return False
    for axis in (0,1):
        poly=clip_plane(poly,axis,min(p[axis] for p in pts)-clearance,1)
        if not poly:return False
        poly=clip_plane(poly,axis,max(p[axis] for p in pts)+clearance,-1)
        if not poly:return False
    # Clip to three offset half planes in XY. Boundary contact with a wall
    # still blocks traversal across that edge, even at zero clearance.
    for a,b in zip(pts,pts[1:]+pts[:1]):
        dx,dy=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dy)
        if not length:return False
        def side(p):return (dx*(p[1]-a[1])-dy*(p[0]-a[0]))/length+clearance
        out=[]
        for u,v in zip(poly,poly[1:]+poly[:1]):
            x,y=side(u),side(v)
            if x>=0:out.append(u)
            if (x<0)!=(y<0):
                k=x/(x-y);out.append(tuple(u[i]+k*(v[i]-u[i]) for i in range(3)))
        poly=out
        if not poly:return False
    return bool(poly)


def repair_layer_conflicts(data,cancel=lambda:False,conflicts_only=False):
    """Collapse only overlapping, nearly coincident samples of one XY face.

    True stacked floors, adjacent stairs and manually subdivided faces are
    preserved. Prefer walkable/preferred states, then exact shared-edge support.
    No new vertices or walkable areas are invented. The native writer remains
    the final authority on any remaining conflicts.
    """
    import struct
    faces=data['faces'];groups=defaultdict(list);edge_counts=defaultdict(int)
    def native(p):return struct.unpack('<3f',struct.pack('<3f',*p))
    def edges(f):
        v=[native(p) for p in f[:3]]
        return list(zip(v,v[1:]+v[:1]))
    for i,f in enumerate(faces):
        if i%256==0 and cancel():raise InterruptedError('Interior navigation canceled')
        groups[tuple(sorted(native(p)[:2] for p in f[:3]))].append(i)
        if f[3]:
            for e in edges(f):edge_counts[e]+=1
    dropped=set()
    def heights_by_xy(f):return [p[2] for p in sorted(f[:3],key=lambda p:p[:2])]
    def rank(i):
        f=faces[i];return (bool(f[3]),f[3]==2,sum(bool(edge_counts[(b,a)]) for a,b in edges(f)),sum(p[2] for p in f[:3]),-i)
    for indices in groups.values():
        if len(indices)<2:continue
        if conflicts_only:
            # Leave unrelated blocked/stacked samples alone in an older draft.
            # Two active samples with the same directed XYZ edge are invalid.
            indices=[i for i in indices if faces[i][3] and any(edge_counts[e]>1 for e in edges(faces[i]))]
        # Work highest-ranked first; do not transitively collapse distinct floors.
        keep=[]
        for i in sorted(indices,key=rank,reverse=True):
            h=heights_by_xy(faces[i])
            if any(max(abs(a-b) for a,b in zip(h,heights_by_xy(faces[j])))<=STEP_HEIGHT
                   and (not conflicts_only or bool(set(edges(faces[i])) & set(edges(faces[j])))) for j in keep):dropped.add(i)
            else:keep.append(i)
    if not dropped:return data,0
    result=dict(data,faces=[f for i,f in enumerate(faces) if i not in dropped]);validate(result)
    return result,len(dropped)


def generate(cell,load,category,step=64,clearance=DEFAULT_CLEARANCE,slope=45,cancel=lambda:False,support_slots=(),kit_floors=False,report=None,linked_slots=()):
    if step not in STEPS or not 0<=clearance<=64 or not 0<=slope<=60:raise ValueError('Invalid navigation settings')
    limit=math.tan(math.radians(slope));boundary=cell_extent(cell);n=boundary//step;support=defaultdict(list);geometry=defaultdict(list);missing=[];models={};entries=0
    def check():
        if cancel():raise InterruptedError('Interior navigation canceled')
    def tiles(t,pad=0):
        x0,x1=min(p[0] for p in t),max(p[0] for p in t);y0,y1=min(p[1] for p in t),max(p[1] for p in t)
        for i in range(max(0,math.floor((x0-pad)/step)),min(n-1,math.floor((x1+pad)/step))+1):
            for j in range(max(0,math.floor((y0-pad)/step)),min(n-1,math.floor((y1+pad)/step))+1):yield i,j
    unknown=[];support_objects=0;kit_objects=0;support_faces=0;selected_slots=set(support_slots);linked_slots=set(linked_slots)
    spawn=cell.get('spawn');floor_hint=spawn[2]-8 if spawn and len(spawn)>=3 and math.isfinite(spawn[2]) else None
    raised_faces=0;material_count=0
    for o in cell['objects']:
        check()
        if o.get('arrival_marker'):continue
        base=o['base'];cat=category(base)
        if cat in ('Lights','Actors & encounters'):continue
        # Linked doors are dynamic, not floor supports or fixed obstacles.
        # Their unavailable visual mesh must not invalidate otherwise valid floors.
        if cat=='Doors' and (o['slot'] in linked_slots or o.get('link') or o.get('original_home_link')):continue
        if base not in models:
            try:models[base]=load(base)
            except (OSError,ValueError,KeyError,EOFError):models[base]=None
        mesh=models[base]
        if mesh is None or not mesh.faces:
            missing.append(base);unknown.append(o);continue
        verts=world_vertices(mesh,o,o['offset']);walk=cat in ('Floors','Stairs & ramps') or o['slot'] in selected_slots
        # Combined architecture may extend well below the occupied floor (footings,
        # sunken bathrooms, exterior skirting). The minimum vertex alone is not
        # a floor datum. Consider structural surfaces with room-height clearance
        # below the kit's top, plus explicit arrival-height and material evidence.
        # This is still a visible-mesh heuristic, not Havok collision.
        low=min(p[2] for p in verts);high=max(p[2] for p in verts)
        structural=kit_floors and not walk and cat in KIT_SUPPORT_CATEGORIES
        kit=structural and high-low>=HEADROOM
        material=set(material_faces_matching(mesh,_FLOOR_MATERIAL,_NON_FLOOR_MATERIAL)) if kit_floors and not walk and (structural or cat=='Unclassified statics') else set()
        non_floor=set(material_faces_matching(mesh,re.compile(r'ceiling|ceil|roof',re.I))) if structural else set()
        # Index ceiling-like faces of this kit only. A higher roof in another
        # wing must not promote an exposed lower roof to an interior floor.
        overhead=defaultdict(list);candidates=[]
        supported=False
        for idx,face in enumerate(mesh.faces):
            if idx%256==0:check()
            tri=tuple(verts[k] for k in face)
            if not all(math.isfinite(v) for p in tri for v in p):raise ValueError('Nonfinite model geometry')
            # A linked teleport door is dynamic; its leaf is not permanent furniture.
            # Keep unlinked/local doors and structural frames as obstacles.
            for k in (() if cat=='Doors' and (o['slot'] in linked_slots or o.get('link') or o.get('original_home_link')) else tiles(tri,clearance)):
                geometry[k].append(tri);entries+=1
                if entries>2_000_000:raise ValueError('Interior geometry exceeds navigation budget; choose coarser resolution or simplify scene')
                if entries%4096==0:check()
            if not (walk or kit or idx in material) or not slope_ok(tri,limit):continue
            candidates.append((idx,tri))
            if kit and max(p[2] for p in tri)>=low+HEADROOM:
                for k in tiles(tri):overhead[k].append(tri)
        for idx,tri in candidates:
            check()
            bottom=min(p[2] for p in tri);top=max(p[2] for p in tri)
            low_band=kit and top<=low+KIT_FLOOR_BAND+STEP_HEIGHT and bottom<=low+KIT_FLOOR_BAND
            # The structural ceiling/roof itself is never inferred as a floor
            # solely from height. Narrow wall caps generally cannot span a grid face.
            raised=False
            if kit and not low_band and idx not in non_floor and top<=high-HEADROOM+1e-5:
                cx,cy,cz=(sum(p[i] for p in tri)/3 for i in range(3))
                raised=any((z:=height(t,cx,cy)) is not None and z>=cz+HEADROOM-1e-5
                           for t in overhead.get((math.floor(cx/step),math.floor(cy/step)),()))
            # The copied cell's spawn is normalized to eight units above its floor.
            # Do not use the hint to promote furniture or the top of a tall kit.
            at_arrival=(kit and idx not in non_floor and floor_hint is not None and bottom>=floor_hint-KIT_FLOOR_BAND
                        and top<=floor_hint+KIT_FLOOR_BAND and top<=high-STEP_HEIGHT)
            named_floor=idx in material and (not kit or top<=high-STEP_HEIGHT)
            if walk or (low_band and idx not in non_floor) or raised or at_arrival or named_floor:
                keys=list(tiles(tri,.001))
                if keys:
                    supported=True;support_faces+=1
                    raised_faces+=int(not walk and not low_band and (raised or at_arrival));material_count+=int(named_floor)
                    for k in keys:support[k].append(tri)
        if supported:
            support_objects+=1;kit_objects+=int(structural)
    def heights(tris,x,y):
        return sorted({round(z,3) for t in tris if (z:=height(t,x,y)) is not None})
    faces=[]
    for (i,j),tris in sorted(support.items()):
        check();x,y=i*step,j*step
        for coords in (((x,y),(x+step,y),(x+step,y+step)),((x,y),(x+step,y+step),(x,y+step))):
            cx=sum(p[0] for p in coords)/3;cy=sum(p[1] for p in coords)/3
            samples=[heights(tris,*p) for p in coords]
            if not all(samples):continue
            for z in heights(tris,cx,cy):
                pts=[]
                for (px,py),hs in zip(coords,samples):
                    h=min(hs,key=lambda h:abs(h-z))
                    if abs(h-z)>max(STEP_HEIGHT,math.hypot(px-cx,py-cy)*limit+1):break
                    pts.append([px,py,h])
                if len(pts)!=3 or not slope_ok(pts,limit):continue
                # Reject holes at edge midpoints; permit small stair steps only.
                if any(not any(abs(h-(a[2]+b[2])/2)<=STEP_HEIGHT for h in heights(tris,(a[0]+b[0])/2,(a[1]+b[1])/2)) for a,b in zip(pts,pts[1:]+pts[:1])):continue
                if abs(sum(p[2] for p in pts)/3-z)>STEP_HEIGHT:continue
                lo=min(p[2] for p in pts);hi=max(p[2] for p in pts)
                # Test the actual triangle, not its enclosing square. A thin
                # obstacle in the other half of a tile must not block this face.
                # Keep vertical headroom and user-selected clearance intact.
                blocked=any(obstructs(tri,pts,clearance,lo,hi) for tri in geometry[i,j])
                if not blocked:
                    blocked=any(abs(o['offset']-z)<HEADROOM and math.hypot(o['x']-cx,o['y']-cy)<128*max(1,o['scale'])+clearance for o in unknown)
                face=pts+[0 if blocked else 1]
                if not faces or face not in faces[-8:]:faces.append(face)
                if len(faces)>MAX_FACES:raise ValueError('Interior mesh exceeds triangle budget; choose coarser resolution')
    # A stair sample can resolve to the same triangle at more than one center height.
    unique={tuple(tuple(p) for p in f[:3]):f for f in faces}
    result=dict(step=step,source=signature(cell),faces=list(unique.values()),missing=sorted(set(missing)))
    if boundary!=EXTENT:result['extent']=boundary
    result,repaired=repair_layer_conflicts(result,cancel=cancel)
    validate(result)
    if report is not None:
        arrival_covered=None if floor_hint is None else any(f[3] and (z:=height(f[:3],spawn[0],spawn[1])) is not None and abs(z-floor_hint)<=STEP_HEIGHT for f in result['faces'])
        report.update(raised_faces=raised_faces,material_faces=material_count,arrival_covered=arrival_covered,support_objects=support_objects,kit_objects=kit_objects,support_faces=support_faces,support_tiles=len(support),walkable=sum(bool(f[3]) for f in result['faces']),blocked=sum(not f[3] for f in result['faces']),missing=len(result['missing']),layer_repairs=repaired)
    return result


def generation_message(report):
    if not report['support_faces']:
        reason='No usable floor surfaces detected. Enable structural kit floors or select the floor/room pieces in World Builder and use selected objects as floors.'
    elif not report['walkable'] and not report['blocked']:
        reason='Floor surfaces detected but no complete grid triangles. Try 32-unit spacing; inspect gaps between floor pieces.'
    elif not report['walkable']:
        reason='All sampled triangles are blocked. Inspect walls/obstacles and try finer spacing or lower clearance; do not paint through actual obstacles.'
    else:
        reason='Draft generated. Review floor overlay and door landings.'
    return (f"{reason} {report['support_objects']} support objects ({report['kit_objects']} structural kits), "
            f"{report['walkable']} walkable, {report['blocked']} blocked, {report['missing']} missing models." + (f" Resolved {report['layer_repairs']} overlapping floor samples." if report.get('layer_repairs') else '')
            + (f" Recovered {report.get('raised_faces',0)} raised structural / {report.get('material_faces',0)} floor-material source faces." if report.get('raised_faces') or report.get('material_faces') else '')
            + (' Arrival marker is not on a walkable triangle; inspect the floor and door landings.' if report.get('arrival_covered') is False else ''))


def regions(data, *, exact=False):
    """Shared edges; exact mode uses native float32 XYZ instead of step tolerance."""
    import struct
    edge_map=defaultdict(list);links=defaultdict(set)
    for i,f in enumerate(data['faces']):
        if not f[3]:continue
        links[i]
        pts=[struct.unpack("<3f",struct.pack("<3f",*p)) for p in f[:3]] if exact else f[:3]
        for a,b in zip(pts,pts[1:]+pts[:1]):
            a,b=sorted((a,b));edge_map[(tuple(a[:2]),tuple(b[:2]))].append((i,a[2],b[2]))
    for edge in edge_map.values():
        for k,(i,a,b) in enumerate(edge):
            for j,c,d in edge[k+1:]:
                if i!=j and max(abs(a-c),abs(b-d))<=(0 if exact else STEP_HEIGHT):
                    links[i].add(j);links[j].add(i)
    labels={};sizes=[]
    for i in links:
        if i in labels:continue
        index=len(sizes);q=[i];labels[i]=index;count=0
        while q:
            count+=1
            for j in links[q.pop()]:
                if j not in labels:labels[j]=index;q.append(j)
        sizes.append(count)
    return labels,sizes

# Keep heavy geometry immutable in project history. An ordinary object drag can
# snapshot an interior without recursively copying thousands of nav vertices.
from functools import lru_cache

@lru_cache(maxsize=8)
def _geometry(encoded):
    try:rows=json.loads(encoded)
    except (ValueError,TypeError,RecursionError) as e:raise ValueError('Invalid saved interior navigation geometry') from e
    if not isinstance(rows,list) or len(rows)>MAX_FACES:raise ValueError('Invalid saved interior navigation geometry')
    validate(dict(step=64,source='0'*64,faces=[p+[1] if isinstance(p,list) else p for p in rows],missing=[]),extent=MAX_EXTENT)
    return tuple(tuple(tuple(p) for p in f) for f in rows)


@lru_cache(maxsize=8)
def _geometry_extent(encoded):
    return max((max(p[:2]) for f in _geometry(encoded) for p in f),default=0)


def pack_draft(data):
    validate(data)
    return dict(**({'extent':data['extent']} if 'extent' in data else {}),step=data['step'],source=data['source'],missing=list(data['missing']),geometry=json.dumps([f[:3] for f in data['faces']],separators=(',',':')),states=''.join(str(f[3]) for f in data['faces']))


def validate_saved(data, *, extent=None):
    if not isinstance(data,dict) or data.get('step') not in STEPS or not isinstance(data.get('source'),str) or len(data['source'])!=64:raise ValueError('Invalid saved interior navigation draft')
    geometry=data.get('geometry');states=data.get('states');missing=data.get('missing',[])
    if not isinstance(geometry,str) or len(geometry)>4_000_000 or not isinstance(states,str) or len(states)>MAX_FACES or any(ch not in '012' for ch in states):raise ValueError('Invalid saved interior navigation geometry')
    if not isinstance(missing,list) or len(missing)>1024 or any(type(n)!=int or n<=0 for n in missing):raise ValueError('Invalid missing-model list')
    rows=_geometry(geometry)
    if len(rows)!=len(states):raise ValueError('Interior navigation face-state count mismatch')
    boundary=cell_extent(data)
    if extent is not None and boundary>extent:raise ValueError('Navigation draft exceeds interior construction area')
    if _geometry_extent(geometry)>boundary:raise ValueError('Navigation vertices exceed saved construction area')


def unpack_draft(data):
    validate_saved(data)
    return dict(**({'extent':data['extent']} if 'extent' in data else {}),step=data['step'],source=data['source'],missing=list(data['missing']),faces=[[list(p) for p in f]+[int(s)] for f,s in zip(_geometry(data['geometry']),data['states'])])


def _area(poly):
    return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(poly,poly[1:]+poly[:1]))/2


def _overlap(a,b):
    """Positive-area XY intersection of two CCW triangles."""
    poly=[tuple(p[:2]) for p in a]
    for u,v in zip(b,b[1:]+b[:1]):
        def side(p):return (v[0]-u[0])*(p[1]-u[1])-(v[1]-u[1])*(p[0]-u[0])
        out=[]
        for p,q in zip(poly,poly[1:]+poly[:1]):
            s,t=side(p),side(q)
            if s>=0:out.append(p)
            if (s<0)!=(t<0):
                k=s/(s-t);out.append((p[0]+k*(q[0]-p[0]),p[1]+k*(q[1]-p[1])))
        poly=out
        if len(poly)<3:return []
    return poly if _area(poly)>1e-6 else []


def _intersect(a,b):
    if any(max(p[k] for p in a)<min(p[k] for p in b) or max(p[k] for p in b)<min(p[k] for p in a) for k in range(3)):return False
    poly=_overlap(a,b)
    if not poly:return False
    dz=[za-zb for p in poly if (za:=height(a,*p)) is not None and (zb:=height(b,*p)) is not None]
    if not dz:return False
    # Boundary-only contact between distinct sloping surfaces is allowed.
    return all(abs(v)<1e-5 for v in dz) or min(dz)<-1e-5 and max(dz)>1e-5


def move_vertex(data,old,new):
    """Move every exactly shared XYZ vertex, never other stacked floors.

    XY edits on step-linked seams are rejected rather than silently severing
    the connection. Explicit Z edits may change connectivity; inspect afterward.
    """
    old=tuple(old);new=tuple(new)
    if len(new)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in new):raise ValueError('Enter finite X, Y and Z coordinates')
    if not 0<=new[0]<=cell_extent(data) or not 0<=new[1]<=cell_extent(data) or abs(new[2])>200000:raise ValueError('Vertex outside interior navigation bounds')
    faces=data['faces'];incident=[i for i,f in enumerate(faces) if old in map(tuple,f[:3])]
    if not incident:raise ValueError('Selected vertex is no longer present')
    if old==new:return data
    if len(incident)>128:raise ValueError('Vertex has too many incident triangles for interactive editing; simplify the mesh')
    if new[:2]!=old[:2]:
        edges={tuple(p[:2]):p[2] for i in incident for p in faces[i][:3] if tuple(p)!=old}
        for f in faces:
            for p in f[:3]:
                if tuple(p[:2])==old[:2] and tuple(p)!=old and abs(p[2]-old[2])<=STEP_HEIGHT:
                    if any(tuple(q[:2]) in edges and abs(q[2]-edges[tuple(q[:2])])<=STEP_HEIGHT for q in f[:3] if q is not p):raise ValueError('XY movement would break a step-connected seam; edit Z or regenerate instead')
    changed=set(incident);out=list(faces)
    for i in incident:out[i]=[list(new) if tuple(p)==old else list(p) for p in faces[i][:3]]+[faces[i][3]]
    result=dict(data,faces=out);validate(result)
    bounds=[tuple((min(p[k] for p in f[:3]),max(p[k] for p in f[:3])) for k in range(3)) for f in out]
    for i in incident:
        box=bounds[i]
        for j,f in enumerate(out):
            if i==j or (j in changed and j<i):continue
            if any(a[1]<b[0] or b[1]<a[0] for a,b in zip(box,bounds[j])):continue
            if _intersect(out[i][:3],f[:3]) and not _intersect(faces[i][:3],faces[j][:3]):raise ValueError('Move would introduce overlapping or intersecting navigation surfaces')
    return result


def split_triangle(data,index):
    faces=data['faces']
    if not 0<=index<len(faces):raise ValueError('Select a triangle first')
    if len(faces)+2>MAX_FACES:raise ValueError('Interior triangle budget reached')
    a,b,c,state=faces[index];center=[sum(p[k] for p in (a,b,c))/3 for k in range(3)]
    result=dict(data,faces=faces[:index]+[[list(a),list(b),center[:],state],[list(b),list(c),center[:],state],[list(c),list(a),center[:],state]]+faces[index+1:]);validate(result);return result
