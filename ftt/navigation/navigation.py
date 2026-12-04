"""Project navigation tiles and experimental FNV NAVM records.
Generated meshes use a conservative grid; manual planar refinements retain the
cell perimeter. No NAVI finalization or verified runtime pathfinding.
"""
from world_capacity import terrain_cell_id, terrain_nav_id
import math, struct
from collections import defaultdict
STEP=256; N=16; MAX_SLOPE=75

# Legacy tile values 0, 1 and 2 retain their original meaning. The remaining
# six values encode mixed states for the fixed SW-NE diagonal.
TILE_STATES=((0,0),(1,1),(2,2),(1,0),(0,1),(2,0),(0,2),(1,2),(2,1))
TILE_CODES={pair:i for i,pair in enumerate(TILE_STATES)}

def triangle_states(tile):return TILE_STATES[tile]
def edit_triangle(tile,half,state):
    pair=list(triangle_states(tile));pair[half]=state;return TILE_CODES[tuple(pair)]
def triangle_count(tiles):return sum(bool(a)+bool(b) for a,b in map(triangle_states,tiles))

def key(x,y):return f'{x},{y}'
nav_id=terrain_nav_id
cell_id=terrain_cell_id
def validate(world):
    n=world.navigation
    if not isinstance(n,dict) or set(n)-{'cells','export','manual','door_links','spatial_grid','sources'}:raise ValueError('Invalid navigation settings')
    if type(n.get('spatial_grid',False)) is not bool:raise ValueError('Invalid navigation spatial grid option')
    if type(n.get('door_links',False)) is not bool:raise ValueError('Invalid navigation door export option')
    if type(n.get('export',False)) is not bool:raise ValueError('Invalid navigation export option')
    cells=n.get('cells',{})
    if not isinstance(cells,dict) or len(cells)>(world.size*world.height_cells):raise ValueError('Invalid navigation cells')
    for k,v in cells.items():
        try:x,y=map(int,k.split(','))
        except (ValueError,AttributeError):raise ValueError('Invalid navigation cell key')
        if k!=key(x,y) or not(0<=x<world.size and 0<=y<world.height_cells) or not isinstance(v,list) or len(v)!=N*N or any(type(i) is not int or not 0<=i<len(TILE_STATES) for i in v):raise ValueError('Invalid navigation tile data')
    sources=n.get('sources',{})
    if not isinstance(sources,dict) or not set(sources)<=set(cells) or any(not isinstance(v,str) or len(v)!=64 or any(c not in '0123456789abcdef' for c in v) for v in sources.values()):raise ValueError('Invalid navigation generation provenance')
    manual=n.get('manual',{})
    if not isinstance(manual,dict) or not set(manual)<=set(cells):raise ValueError('Manual navigation must refer to a generated cell')
    from ftt.navigation.manual_nav import validate as validate_manual
    for mesh in manual.values():validate_manual(mesh)


def scene_signature(world):
    """Conservative world-wide provenance for newly generated exterior drafts.

    Geometry can extend across a cell boundary, so scene changes invalidate all
    tracked cells rather than incorrectly assuming an object's origin is local.
    This does not fingerprint external mesh file contents.
    """
    import hashlib,json
    data={k:getattr(world,k) for k in ('size','heights','objects','water','route','extra_gates','arrival','interiors','door_links')}
    if world.size_y is not None and world.size_y!=world.size:data['size_y']=world.size_y
    data['objects']=[o for o in data['objects'] if not o.get('arrival_marker')]
    # Interior navigation or unrelated appearance changes are not exterior geometry.
    data['interiors']=[{'slot':c['slot'],'links':[(o['slot'],o.get('link')) for o in c['objects'] if o.get('link')]} for c in world.interiors]
    digest=hashlib.sha256()
    for chunk in json.JSONEncoder(sort_keys=True,separators=(',',':'),ensure_ascii=True).iterencode(data):digest.update(chunk.encode('ascii'))
    return digest.hexdigest()


def provenance(world):
    """Report tracked stale cells and legacy/untracked drafts separately."""
    cells=world.navigation.get('cells',{});sources=world.navigation.get('sources',{});current=scene_signature(world) if sources else None
    return sorted(k for k in cells if k in sources and sources[k]!=current),sorted(k for k in cells if k not in sources)


def authored_cell(n,cx,cy):
    from ftt.navigation.manual_nav import from_tiles
    k=key(cx,cy)
    if k in n.get('manual',{}):return n['manual'][k]
    tiles=n.get('cells',{}).get(k)
    return from_tiles(tiles) if tiles is not None else None


def authored_count(n,cx,cy):
    k=key(cx,cy)
    if k in n.get('manual',{}):return sum(bool(f[3]) for f in n['manual'][k]['faces'])
    return triangle_count(n.get('cells',{}).get(k,()))

def generate_cell(world,cx,cy,slope=35,clearance=128,avoid_water=True):
    if not (0<=cx<world.size and 0<=cy<world.height_cells):raise ValueError('Navigation cell outside worldspace')
    if not 0<=slope<=MAX_SLOPE or not 0<=clearance<=2048:raise ValueError('Invalid slope or clearance')
    limit=math.tan(math.radians(slope))*128
    wet=world.water.get(key(cx,cy)) if avoid_water else None
    obstacles=[(o['x'],o['y'],clearance*max(1.,o.get('scale',1.))) for o in world.objects if not o.get('arrival_marker') and cx*4096-clearance*10<=o['x']<=(cx+1)*4096+clearance*10 and cy*4096-clearance*10<=o['y']<=(cy+1)*4096+clearance*10] if clearance else []
    result=[]
    for j in range(N):
        for i in range(N):
            x=cx*4096+i*STEP;y=cy*4096+j*STEP
            h=[[world.height(x+a*128,y+b*128) for a in range(3)] for b in range(3)]
            steep=any(math.hypot(h[b][a+1]-h[b][a],h[b+1][a]-h[b][a])>limit or math.hypot(h[b+1][a+1]-h[b+1][a],h[b+1][a+1]-h[b][a+1])>limit for b in range(2) for a in range(2))
            blocked=any(math.hypot(max(x-ox,0,ox-x-STEP),max(y-oy,0,oy-y-STEP))<r for ox,oy,r in obstacles)
            result.append(int(not(steep or blocked or (wet and min(map(min,h))<wet['height']))))
    return result

def build_meshes(world, cancel=lambda:False):
    """Stable mesh IDs, shared exact border coordinates, reciprocal triangle adjacency."""
    validate(world); meshes={}; edge_map=defaultdict(list)
    for k,tiles in sorted(world.navigation.get('cells',{}).items()):
        if cancel():raise InterruptedError("Connectivity check canceled")
        cx,cy=map(int,k.split(',')); vertices=[]; index={}; triangles=[]; flags=[]; sources=[]
        def vertex(i,j):
            xy=(cx*4096+i*STEP,cy*4096+j*STEP)
            if xy not in index:index[xy]=len(vertices);vertices.append((*xy,world.height(*xy)))
            return index[xy]
        manual=world.navigation.get('manual',{}).get(k)
        if manual is not None:
            def manual_vertex(i):
                x,y=manual['vertices'][i];xy=(cx*4096+x,cy*4096+y)
                if xy not in index:index[xy]=len(vertices);vertices.append((*xy,world.height(*xy)))
                return index[xy]
            for fi,(a,b,c,state) in enumerate(manual['faces']):
                if state:triangles.append(tuple(manual_vertex(i) for i in (a,b,c)));flags.append(64 if state==2 else 0);sources.append(('manual',cx,cy,fi))
        else:
            for j in range(N):
                for i in range(N):
                    t=tiles[j*N+i]
                    if not t:continue
                    for half,(state,coords) in enumerate(zip(triangle_states(t),(((i,j),(i+1,j),(i+1,j+1)),((i,j),(i+1,j+1),(i,j+1))))):
                        if state:triangles.append(tuple(vertex(*xy) for xy in coords));flags.append(64 if state==2 else 0);sources.append((cx*N+i,cy*N+j,half))
        if not triangles:continue
        m=dict(vertices=vertices,triangles=triangles,flags=flags,edges=[[-1]*3 for t in triangles],external=[],sources=sources);meshes[cx,cy]=m
        for ti,t in enumerate(triangles):
            for ei,(a,b) in enumerate(zip(t,t[1:]+t[:1])):
                edge_map[tuple(sorted((vertices[a],vertices[b])))].append(((cx,cy),ti,ei))
    for entries in edge_map.values():
        if len(entries)>2:raise ValueError('Non-manifold navmesh edge')
        if len(entries)==2:
            for (cell,ti,ei),(other,ot,oe) in (entries,entries[::-1]):
                m=meshes[cell]
                if cell==other:m['edges'][ti][ei]=ot
                else:
                    m['edges'][ti][ei]=len(m['external']);m['flags'][ti]|=1<<ei
                    m['external'].append((nav_id(*other),ot))
    return meshes

def parts(world,cx,cy,mesh,version=12,cancel=lambda:False):
    p=struct.pack;v=mesh['vertices'];t=mesh['triangles'];e=mesh['edges'];f=mesh['flags'];ext=mesh['external']
    out=[('NVER',p('<I',version)),('DATA',p('<6I',cell_id(cx,cy),len(v),len(t),len(ext),0,0)),('NVVX',b''.join(p('<3f',*a) for a in v)),('NVTR',b''.join(p('<6hI',*a,*b,c) for a,b,c in zip(t,e,f)))]
    if ext:out.append(('NVEX',b''.join(p('<IIH',0,other,ti) for other,ti in ext)))
    if world.navigation.get('spatial_grid'):
        from ftt.navigation.native_nav_grid import build_grid
        out.append(('NVGD',build_grid(v,t,cancel=cancel)))
    return out

def export_meshes(world):return build_meshes(world) if world.navigation.get('export') else {}

def verify_records(world,recs):
    from core import fid,U
    expected=export_meshes(world); actual={r.id:r for r in recs if r.typ=='NAVM' and any(k==1 for k,_ in r.path)}
    if set(actual)!={nav_id(*k) for k in expected}:raise ValueError('NAVM count mismatch')
    for (x,y),m in expected.items():
        r=actual[nav_id(x,y)];d=r.fields();p=dict(parts(world,x,y,m,U('<I',d['NVER'])[0]))
        if d!=p or r.path[-2:]!=((6,fid(cell_id(x,y))),(9,fid(cell_id(x,y)))):raise ValueError('NAVM record validation failed')

def components(meshes):
    ids={nav_id(*k):m for k,m in meshes.items()}; unseen={(i,t) for i,m in ids.items() for t in range(len(m['triangles']))}; sizes=[]
    while unseen:
        q=[unseen.pop()];count=0
        while q:
            i,t=q.pop();count+=1;m=ids[i]
            for j,e in enumerate(m['edges'][t]):
                if e<0:continue
                dest=m['external'][e] if m['flags'][t]&(1<<j) else (i,e)
                if dest in unseen:unseen.remove(dest);q.append(dest)
        sizes.append(count)
    return sorted(sizes,reverse=True)


def inspect_tiles(cells, cancel=lambda:False):
    """Topology of fixed-diagonal triangles without height sampling or mesh encoding.

    Return stable region IDs (largest first), sizes, and stitched border counts.
    Triangle keys are global tile X/Y and half (0 southeast, 1 northwest).
    Point-only contact is deliberately not an adjacency.
    """
    active=set()
    for k,tiles in cells.items():
        if cancel():raise InterruptedError('Connectivity check canceled')
        cx,cy=map(int,k.split(','))
        for i,tile in enumerate(tiles):
            for half,state in enumerate(triangle_states(tile)):
                if state:active.add((cx*N+i%N,cy*N+i//N,half))
    def neighbors(t):
        x,y,h=t
        return ((x,y,1),(x,y-1,1),(x+1,y,1)) if h==0 else ((x,y,0),(x,y+1,0),(x-1,y,0))
    unseen=set(active);groups=[]
    while unseen:
        if cancel():raise InterruptedError('Connectivity check canceled')
        seed=unseen.pop();group=[seed];stack=[seed]
        while stack:
            t=stack.pop()
            for n in neighbors(t):
                if n in unseen:unseen.remove(n);group.append(n);stack.append(n)
            if len(group)%1024==0 and cancel():raise InterruptedError('Connectivity check canceled')
        groups.append(group)
    groups.sort(key=lambda g:(-len(g),min(g)))
    labels={t:i for i,g in enumerate(groups) for t in g};borders=defaultdict(int)
    for x,y,h in active:
        if h==0:
            for nx,ny,nh in neighbors((x,y,h)):
                a=(x//N,y//N);b=(nx//N,ny//N)
                if a!=b and (nx,ny,nh) in active:borders[tuple(sorted((a,b)))]+=1
    return labels,[len(g) for g in groups],dict(borders)


def inspect_world(world,cancel=lambda:False):
    if not world.navigation.get('manual'):return inspect_tiles(world.navigation.get('cells',{}),cancel)
    meshes=build_meshes(world,cancel);by_id={nav_id(*k):(k,m) for k,m in meshes.items()}
    unseen={(i,t) for i,(_,m) in by_id.items() for t in range(len(m['triangles']))};groups=[];borders=defaultdict(int)
    for i,(cell,m) in by_id.items():
        for other,_ in m['external']:
            if i<other:borders[tuple(sorted((cell,by_id[other][0])))]+=1
    while unseen:
        if cancel():raise InterruptedError('Connectivity check canceled')
        seed=unseen.pop();stack=[seed];group=[seed]
        while stack:
            i,t=stack.pop();_,m=by_id[i]
            for j,e in enumerate(m['edges'][t]):
                if e<0:continue
                dest=m['external'][e] if m['flags'][t]&(1<<j) else (i,e)
                if dest in unseen:unseen.remove(dest);stack.append(dest);group.append(dest)
            if len(group)%1024==0 and cancel():raise InterruptedError('Connectivity check canceled')
        groups.append(group)
    groups.sort(key=lambda g:(-len(g),min(g)))
    return {by_id[i][1]['sources'][t]:label for label,g in enumerate(groups) for i,t in g},[len(g) for g in groups],dict(borders)
