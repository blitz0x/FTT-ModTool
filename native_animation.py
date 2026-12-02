"""Read-only Fallout stream-34 skeleton/KF subset and reference-space skinning.
Format reference: https://github.com/niftools/nifxml/blob/develop/nif.xml
Unknown or malformed animation assets fail closed; no game writes.
"""
from dataclasses import dataclass
from bisect import bisect_right
import math
from meshes import Reader, IDENTITY, transformed, NODES, MAX_BYTES


def blocks(raw):
    r=Reader(raw);end=raw.find(b'\n',0,128)
    if end<0 or not raw.startswith(b'Gamebryo File Format'):raise ValueError('Not a Gamebryo animation asset')
    r.skip(end+1);version,endian,user,n,bs=r.get('IBIII')
    if (version,endian,user,bs)!=(0x14020007,1,11,34) or n>50000:raise ValueError('Unsupported animation NIF/KF stream')
    for _ in range(3):r.skip(r.get('B'))
    types=[r.string().decode('ascii') for _ in range(r.get('H'))];ids=[r.get('H')&0x7fff for _ in range(n)];sizes=[r.get('I') for _ in range(n)]
    count=r.count();r.skip(4);names=[r.string().decode('cp1252',errors='replace') for _ in range(count)];r.skip(4*r.count())
    if any(i>=len(types) for i in ids):raise ValueError('Invalid animation block type')
    blobs=[r.take(s) for s in sizes];roots=r.refs()
    return [types[i] for i in ids],blobs,names,roots


def name_at(names,i):return names[i].casefold() if 0<=i<len(names) else ''

REST=((0.,0.,0.),IDENTITY,1.)
def nif_rotation(raw):
    # Bethesda Matrix3 is serialized as three rows (nifly Matrix3/Sync).
    # The preview transform helper and quaternion math use column-major tuples.
    return tuple(raw[j*3+i] for i in range(3) for j in range(3))

def skin_transform(r):
    m=nif_rotation(r.get('9f'));p=r.get('3f');s=r.get('f');t=(p,m,s)
    if not valid(t):raise ValueError('Invalid skin bind transform')
    return t

def valid(t):
    p,m,s=t
    return all(math.isfinite(x) and abs(x)<1e6 for x in (*p,*m,s)) and .0001<s<100 and all(abs(sum(m[i+3*k]*m[j+3*k] for k in range(3))-(i==j))<.03 for i in range(3) for j in range(3))
def compose(a,b):
    p,m,s=a;q,n,k=b
    return transformed(q,p,m,s),tuple(sum(m[i+3*h]*n[h+3*j] for h in range(3)) for j in range(3) for i in range(3)),s*k

def inverse(a):
    p,m,s=a;n=tuple(m[j+3*i] for j in range(3) for i in range(3));return transformed(tuple(-x for x in p),(0,0,0),n,1/s),n,1/s

def quat(q):
    l=math.sqrt(sum(x*x for x in q))
    if not math.isfinite(l) or l<1e-8 or l>1e5:raise ValueError('Invalid animation quaternion')
    w,x,y,z=(a/l for a in q)
    return (1-2*(y*y+z*z),2*(x*y+w*z),2*(x*z-w*y),2*(x*y-w*z),1-2*(x*x+z*z),2*(y*z+w*x),2*(x*z+w*y),2*(y*z-w*x),1-2*(x*x+y*y))

@dataclass
class Bone:
    name:str
    parent:int
    local:tuple


def skeleton(raw):
    kinds,blobs,names,roots=blocks(raw);bones=[];seen=set();named=set()
    def walk(i,parent,depth):
        if not 0<=i<len(kinds) or kinds[i] not in NODES:return
        if depth>100 or i in seen or len(bones)>=2048:raise ValueError('Invalid skeleton hierarchy')
        seen.add(i);r=Reader(blobs[i]);name=name_at(names,r.get('i'));r.refs();r.skip(4+4);t=(r.get('3f'),nif_rotation(r.get('9f')),r.get('f'));r.refs();r.skip(4);children=r.refs()
        if not valid(t):raise ValueError('Invalid bone transform')
        if name and name in named:raise ValueError('Duplicate skeleton bone '+name)
        named.add(name);n=len(bones);bones.append(Bone(name,parent,t))
        for child in children:walk(child,n,depth+1)
    for i in roots:walk(i,-1,0)
    if not bones:raise ValueError('No skeleton bones found')
    return bones


def skin_weights(kinds,blobs,names,ref,n,bind_info=None):
    """Named weights from NiSkinData; verify vertex coverage before use."""
    if not 0<=ref<len(kinds) or kinds[ref] not in ('NiSkinInstance','BSDismemberSkinInstance'):return None
    r=Reader(blobs[ref]);data,partition,root=r.get('3i');refs=r.refs()
    if not 0<=data<len(kinds) or kinds[data]!='NiSkinData' or len(refs)>2048:raise ValueError('Invalid skin data')
    labels=[]
    for i in refs:
        if not 0<=i<len(kinds) or kinds[i] not in NODES:raise ValueError('Invalid skin bone')
        name=name_at(names,Reader(blobs[i]).get('i'))
        if not name:raise ValueError('Unnamed skin bone')
        labels.append(name)
    r=Reader(blobs[data]);global_bind=skin_transform(r);count=r.count(2048);has=r.get('B')
    if count!=len(labels):raise ValueError('Skin bone count mismatch')
    weights=[{} for _ in range(n)];bone_binds={}
    for name in labels:
        bone_binds[name]=skin_transform(r);r.skip(16);nv=r.get('H')
        if has:
            for _ in range(nv):
                i,w=r.get('Hf')
                if i>=n or not math.isfinite(w) or not 0<=w<=1.001:raise ValueError('Invalid skin weight')
                if w>0:weights[i][name]=weights[i].get(name,0)+w
    if not has:
        # Some FNV models store weights only in hardware partitions.
        if not 0<=partition<len(kinds) or kinds[partition]!='NiSkinPartition':raise ValueError('Missing skin weights')
        q=Reader(blobs[partition])
        for _ in range(q.count(65536)):
            nv,nt,nb,ns,nw=q.get('5H');palette=[q.get('H') for _ in range(nb)]
            if not 1<=nw<=8 or any(i>=count for i in palette):raise ValueError('Invalid skin palette')
            mapping=[q.get('H') for _ in range(nv)] if q.get('B') else list(range(nv))
            if not q.get('B'):raise ValueError('Missing partition weights')
            ws=[q.get(f'{nw}f') for _ in range(nv)];lengths=[q.get('H') for _ in range(ns)]
            if q.get('B'):q.skip(2*(sum(lengths) if ns else 3*nt))
            if not q.get('B'):raise ValueError('Missing partition bone indices')
            for i,row in zip(mapping,ws):
                ix=q.get(f'{nw}B');ix=(ix,) if nw==1 else ix;row=(row,) if nw==1 else row
                if i>=n or any(not math.isfinite(w) or not 0<=w<=1.001 for w in row):raise ValueError('Invalid partition weights')
                found={}
                for b,w in zip(ix,row):
                    if not w:continue
                    if b>=nb:raise ValueError('Invalid partition bone index')
                    name=labels[palette[b]];found[name]=found.get(name,0)+w
                if not weights[i]:weights[i]=found
                elif any(abs(weights[i].get(k,0)-found.get(k,0))>.02 for k in weights[i].keys()|found.keys()):raise ValueError('Conflicting partition weights')
    out=[]
    for row in weights:
        total=sum(row.values());out.append(tuple((k,w/total) for k,w in row.items()) if .5<=total<=1.5 else ())
    if bind_info is not None:bind_info.update(global_bind=global_bind,bones=bone_binds)
    return out


def keys(r,n,rotation=False):
    count=r.count(100000)
    if not count:return []
    typ=r.get('I')
    if typ not in (1,2,3,5):raise ValueError('Unsupported key interpolation '+str(typ))
    out=[]
    for _ in range(count):
        t=r.get('f');v=r.get(f'{n}f');v=(v,) if n==1 else v
        if typ==2 and not rotation:r.skip(8*n)
        if typ==3:r.skip(12)
        if not all(math.isfinite(x) and abs(x)<1e8 for x in (t,*v)) or out and t<out[-1][0]:raise ValueError('Invalid animation key')
        out.append((t,v))
    return out,typ


def sample(k,t,default,rotation=False):
    if not k:return default
    rows,typ=k;i=bisect_right(rows,t,key=lambda x:x[0]);a=rows[max(0,i-1)];b=rows[min(i,len(rows)-1)]
    if a[0]==b[0] or typ==5:return a[1]
    f=(t-a[0])/(b[0]-a[0]);v=b[1]
    if rotation and sum(x*y for x,y in zip(a[1],v))<0:v=tuple(-x for x in v)
    return tuple(x+(y-x)*f for x,y in zip(a[1],v))


def spline(points,u):
    # Open uniform cubic B-spline (de Boor), clamped endpoints.
    n=len(points);p=3
    if n<4:raise ValueError('Too few spline points')
    knots=[0.]*4+[i/(n-3) for i in range(1,n-3)]+[1.]*4
    u=max(0.,min(1.,u));k=min(n-1,bisect_right(knots,u)-1);d=[list(points[j+k-p]) for j in range(p+1)]
    for r in range(1,p+1):
        for j in range(p,r-1,-1):
            i=j+k-p;den=knots[i+p-r+1]-knots[i];a=(u-knots[i])/den if den else 0
            d[j]=[(1-a)*x+a*y for x,y in zip(d[j-1],d[j])]
    return tuple(d[p])


def track(kinds,blobs,i,cache=None):
    typ=kinds[i];r=Reader(blobs[i]);channels=[]
    if typ in ('NiTransformInterpolator','BSRotAccumTransfInterpolator'):
        p,q,s=r.get('3f'),r.get('4f'),r.get('f');ref=r.get('i');rot=pos=scale=[]
        if ref!=-1:
            if not 0<=ref<len(kinds) or kinds[ref] not in ('NiTransformData','NiKeyframeData'):raise ValueError('Missing transform data')
            k=Reader(blobs[ref]);rot=keys(k,4,True);pos=keys(k,3);scale=keys(k,1)
        def evaluate(t):return sample(pos,t,p),sample(rot,t,q,True),sample(scale,t,(s,))[0]
        return evaluate
    if typ not in ('NiBSplineTransformInterpolator','NiBSplineCompTransformInterpolator'):raise ValueError('Unsupported animation track '+typ)
    start,stop,data,basis=r.get('2f2i');p,q,s=r.get('3f'),r.get('4f'),r.get('f');handles=r.get('3I');compact=typ=='NiBSplineCompTransformInterpolator';ranges=r.get('6f') if compact else (0,1)*3
    if not math.isfinite(start) or not math.isfinite(stop) or stop<=start:raise ValueError('Invalid spline time range')
    if not 0<=data<len(kinds) or not 0<=basis<len(kinds) or kinds[data]!='NiBSplineData' or kinds[basis]!='NiBSplineBasisData':raise ValueError('Missing spline data')
    n=Reader(blobs[basis]).count(8192)
    cache={} if cache is None else cache
    if data not in cache:
        d=Reader(blobs[data]);nf=d.count(2000000);floats=d.get(f'{nf}f') if nf else ();nc=d.count(2000000);shorts=d.get(f'{nc}h') if nc else ();cache[data]=(floats,shorts)
    values=cache[data][int(compact)]
    if isinstance(values,(float,int)):values=(values,)
    for j,(handle,width) in enumerate(zip(handles,(3,4,1))):
        if handle in (65535,4294967295):channels.append(None);continue
        if not 4<=n<=8192 or handle+n*width>len(values):raise ValueError('Invalid spline handle')
        a,b=ranges[j*2:j*2+2];rows=[tuple(a+b*v/32767 if compact else v for v in values[k:k+width]) for k in range(handle,handle+n*width,width)]
        if any(not math.isfinite(v) or abs(v)>1e8 for row in rows for v in row):raise ValueError('Invalid spline value')
        channels.append(rows)
    def evaluate(t):
        u=(t-start)/(stop-start);a,b,c=[spline(rows,u) if rows else default for rows,default in zip(channels,(p,q,(s,)))];return a,b,c[0]
    return evaluate


@dataclass
class Clip:
    start:float
    stop:float
    tracks:dict
    skipped:tuple=()
    @property
    def duration(self):return self.stop-self.start


def load_clip(raw):
    kinds,blobs,names,roots=blocks(raw);i=next((i for i in roots if 0<=i<len(kinds) and kinds[i]=='NiControllerSequence'),None)
    if i is None:raise ValueError('No controller sequence in KF')
    r=Reader(blobs[i]);r.skip(4);n=r.count(2048);r.skip(4);tracks={};skipped=[];cache={}
    for _ in range(n):
        ref,ctrl,priority=r.get('iiB');name=name_at(names,r.get('i'));r.skip(16)
        if not name or not 0<=ref<len(kinds):continue
        try:tracks[name]=track(kinds,blobs,ref,cache)
        except ValueError as e:skipped.append(f'{name}: {e}')
    r.skip(4+4+4);freq,start,stop=r.get('3f')
    if not all(math.isfinite(x) for x in (freq,start,stop)) or not 0<stop-start<=300 or not tracks:raise ValueError('No supported timed skeletal tracks')
    return Clip(start,stop,tracks,tuple(skipped))


def world_pose(bones,clip=None,t=0):
    out=[]
    for b in bones:
        local=b.local
        if clip and b.name in clip.tracks:
            p,q,s=clip.tracks[b.name](t);old,m,k=local
            # FLT_MAX denotes an absent channel. Keep skeleton reference there.
            p=p if all(math.isfinite(x) and abs(x)<1e6 for x in p) else old
            try:rot=quat(q)
            except ValueError:rot=m
            s=s if math.isfinite(s) and .0001<s<100 else k
            local=(p,rot,s)
            if not valid(local):raise ValueError('Invalid sampled bone '+b.name)
        out.append(compose(out[b.parent],local) if b.parent>=0 else local)
    return out


class BoundWeights(list):
    # List API retained for callers, with immutable validation metadata.
    def __init__(self,rows,frame,edges,extent):
        super().__init__(rows);self.frame=frame;self.edges=edges;self.extent=extent


def binding_frame(mesh,rest,names,extent):
    # C is the exact mesh-local -> displayed-reference transform. Each source
    # bind maps local skin -> bone. If the external skeleton really matches,
    # C * inverse(skinToBone) * inverse(restBone) must be common to its bones.
    candidates={}
    for chain,info in getattr(mesh,'animation_bindings',[]):
        for name,bind in info.get('bones',{}).items():
            if name not in names:continue
            try:candidate=compose(compose(chain,inverse(bind)),rest[names[name]])
            except (ValueError,ZeroDivisionError):continue
            if valid(candidate):candidates.setdefault(name,[]).append(candidate)
    # Only trust a consistent, independently supported coordinate conversion.
    # Single-bone head attachments cannot determine the whole character frame.
    values=[rows[0] for rows in candidates.values()]
    if len(values)<3:return REST,0
    def agrees(a,b):
        return (math.dist(a[0],b[0])<=max(.15,.035*extent) and max(abs(x-y) for x,y in zip(a[1],b[1]))<.12 and abs(a[2]-b[2])<.04*max(a[2],b[2]))
    best=max(values,key=lambda a:sum(agrees(a,b) for b in values));n=sum(agrees(best,b) for b in values)
    if n<max(3,math.ceil(.70*len(values))):return REST,0
    return best,n


class UnsafePose(ValueError):
    """A sampled pose failed geometry validation; other samples may be usable."""

def check_deformation(mesh,vs,weights):
    extent=weights.extent
    # Check absolute and relative change: tiny UV seams should not cause false
    # positives, but long stretched edges and runaway transforms must fail.
    for a,b,old in weights.edges:
        new=math.dist(vs[a],vs[b])
        if new>old*3.5+extent*.025:
            raise UnsafePose(f'Unsafe skeletal deformation: edge {a}/{b} stretched {new:.2f} from {old:.2f}')
    if any(math.dist(a,b)>extent*1.35 for a,b in zip(mesh.vertices,vs)):
        raise UnsafePose('Unsafe skeletal deformation: excessive vertex displacement')
    for axis in range(3):
        old=max(v[axis] for v in mesh.vertices)-min(v[axis] for v in mesh.vertices)
        new=max(v[axis] for v in vs)-min(v[axis] for v in vs)
        if new>max(extent*2.2,old*3.5):raise UnsafePose('Unsafe skeletal deformation: expanded model bounds')


class Rig:
    def __init__(self,bones,clip):
        self.bones=bones;self.clip=clip;self.names={b.name:i for i,b in enumerate(bones) if b.name};self.reference=world_pose(bones);self.rest=[inverse(x) for x in self.reference]
        self.matched=len(self.names.keys()&clip.tracks.keys())
        if not self.matched:raise ValueError('Animation has no matching skeleton bones')
    def motion_anchor(self):
        # Fallout's accumulated root is Bip01, with optional NonAccum child.
        # Do not use the head or an arbitrary animated limb as a motion root.
        for name in ('bip01 nonaccum','bip01','npc root [root]','root'):
            if name in self.names:return self.names[name]
        roots=[i for i,b in enumerate(self.bones) if b.parent<0]
        return roots[0] if len(roots)==1 else None
    def pose(self,elapsed,in_place=False,frame=REST):
        worlds=world_pose(self.bones,self.clip,self.clip.start+max(0.,min(elapsed,self.clip.duration)))
        poses=[compose(a,b) for a,b in zip(worlds,self.rest)]
        if in_place:
            anchor=self.motion_anchor()
            if anchor is not None:
                # Compare the actual world-space bone origins, not the skinning
                # matrix's translation (which includes its rotation pivot).
                delta=tuple(a-b for a,b in zip(worlds[anchor][0],self.reference[anchor][0]))
                # Lock the complete world-space root translation, including Z.
                # Local pelvis, spine and limb movement is retained. Removing
                # all axes also makes this independent of the preview basis.
                poses=[(tuple(a-b for a,b in zip(p,delta)),m,s) for p,m,s in poses]
        return poses
    def bind(self,mesh):
        if mesh is None:raise ValueError('No character model')
        if len(mesh.vertices)>40000:raise ValueError('Animation preview limited to 40,000 vertices per model')
        rows=getattr(mesh,'animation_weights',[])
        if len(rows)!=len(mesh.vertices):raise ValueError('No animation weights')
        active={i for f in mesh.faces for i in f};out=[];weighted=0
        for i,row in enumerate(rows):
            if i not in active:out.append(());continue
            if not row or any(name not in self.names for name,_ in row):raise ValueError('Missing compatible skin weights / head attachment; reference pose retained')
            out.append(tuple((self.names[name],w) for name,w in row));weighted+=bool(row)
        if not weighted:raise ValueError('No weighted vertices')
        extent=max(1e-4,*(b-a for a,b in mesh.bounds))
        frame,n= binding_frame(mesh,self.rest,self.names,extent)
        edges={(min(a,b),max(a,b)) for f in mesh.faces for a,b in zip(f,(f[1],f[2],f[0])) if a!=b}
        bound=BoundWeights(out,frame,[(a,b,math.dist(mesh.vertices[a],mesh.vertices[b])) for a,b in sorted(edges)],extent)
        bound.bind_matches=n;bound.active=tuple(sorted(active));bound.floor=min(mesh.vertices[i][2] for i in active)
        return bound
    def deform(self,mesh,weights,pose):
        import copy
        result=copy.copy(mesh);vs=[]
        if isinstance(weights,BoundWeights) and weights.frame!=REST:
            frame=weights.frame;inv=inverse(frame);pose=[compose(compose(frame,p),inv) for p in pose]
        matrices=[(t,tuple(x*s for x in m)) for t,m,s in pose]
        for v,row in zip(mesh.vertices,weights):
            if not row:vs.append(v);continue
            x=y=z=0.
            for i,w in row:
                (tx,ty,tz),m=matrices[i];a,b,c=v
                x+=(tx+m[0]*a+m[3]*b+m[6]*c)*w;y+=(ty+m[1]*a+m[4]*b+m[7]*c)*w;z+=(tz+m[2]*a+m[5]*b+m[8]*c)*w
            if not all(math.isfinite(a) and abs(a)<1e8 for a in (x,y,z)):raise UnsafePose('Invalid posed vertex')
            vs.append((x,y,z))
        if isinstance(weights,BoundWeights):check_deformation(mesh,vs,weights)
        result.vertices=vs
        for key in ('bounds','_preview_normals','_lighting_shades'):result.__dict__.pop(key,None)
        return result


def bind_comparison(rig,bases):
    """Use the same shared binding frame for playback and inspection."""
    weights=[rig.bind(m) for m in bases]
    if weights[0].bind_matches:
        for w in weights[1:]:w.frame=weights[0].frame;w.bind_matches=weights[0].bind_matches
    elif weights[1].bind_matches:
        weights[0].frame=weights[1].frame;weights[0].bind_matches=weights[1].bind_matches
    return weights


def comparison_pose(rig,bases,weights,elapsed,in_place=False,ground=False):
    """Validate both meshes before publishing either; share the floor offset."""
    pose=rig.pose(elapsed,in_place=in_place,frame=weights[0].frame)
    frames=[rig.deform(m,w,pose) for m,w in zip(bases,weights)]
    if in_place and ground and frames and frames[0].faces:
        # Use visible original geometry, excluding unused vertices and hidden
        # partitions. Keep the original's floor fixed without changing camera
        # or independently moving the edited model (height edits stay visible).
        active=weights[0].active
        dz=weights[0].floor-min(frames[0].vertices[i][2] for i in active)
        if abs(dz)>1e-6:
            for frame in frames:
                frame.vertices=[(x,y,z+dz) for x,y,z in frame.vertices]
                frame.__dict__.pop('bounds',None)
    return frames


def animation_paths(library):
    """List installed third-person character KF assets (loose files override archives)."""
    from meshes import normalize
    from pathlib import Path
    if library.archives is None:library.index()
    paths={k for a in library.archives for k in a.entries if k.endswith('.kf')}
    root=library.root
    folder=root
    for part in ('meshes','characters','_male'):
        folder=next((p for p in folder.iterdir() if p.name.lower()==part and p.is_dir()),None) if folder and folder.is_dir() else None
    if folder:
        for path in folder.rglob('*'):
            if path.suffix.lower()=='.kf' and path.is_file():paths.add(normalize(path.relative_to(root)))
    return sorted(p for p in paths if p.startswith('meshes/characters/_male/') and not any(x in p.split('/') for x in ('1stperson','_1stperson','firstperson','_firstperson')))

def find_assets(library,female):
    paths=[p for p in animation_paths(library) if 'idle' in p.rsplit('/',1)[-1] and '/specialanims/' not in p]
    def rank(p):
        name=p.rsplit('/',1)[-1];female_path='/female/' in p
        return (name!='mtidle.kf', '/locomotion/' not in p, '/male/' in p if female else female_path, female_path!=female, name not in ('idle.kf','mtidle1.kf'),len(p),p)
    return sorted(paths,key=rank)[:300]


def load_rig(library,female,path=None,external=None):
    skel='meshes/characters/_male/skeletonfemale.nif' if female else 'meshes/characters/_male/skeleton.nif'
    try:raw=library.read_asset(skel)
    except ValueError:
        if not female:raise
        raw=library.read_asset('meshes/characters/_male/skeleton.nif');skel='meshes/characters/_male/skeleton.nif'
    bones=skeleton(raw)
    if external is not None:
        from pathlib import Path
        external=Path(external)
        if external.stat().st_size>MAX_BYTES:raise ValueError('KF exceeds size limit')
        return Rig(bones,load_clip(external.read_bytes())),external.name,skel
    paths=[path] if path else find_assets(library,female)
    if not paths:raise ValueError('No third-person idle KF found in installed assets')
    errors=[]
    for path in paths[:12]:
        try:return Rig(bones,load_clip(library.read_asset(path))),path,skel
        except (ValueError,OSError) as e:errors.append(path+': '+str(e))
    raise ValueError('No compatible animation found. '+('; '.join(errors))[:900])
