"""Experimental fixed box, convex hull and compound collision for simple stream-34 static NIFs.
Layout: niftools/nifxml (bhkRigidBodyCInfo550_660, bhkBoxShape).
NifSkope glnode.cpp: Fallout 3/NV Havok units = game units / 7.
No MOPP, dynamic bodies or destructive replacement of existing Havok graphs.
"""
from itertools import product
import math, struct
from copy import copy
from meshes import Reader, parse_nif, IDENTITY
from asset_workshop import ModelCopy, P

SCALE=7.0
MATERIALS={'Stone':0,'Glass':3,'Metal':5,'Wood':9,'Heavy Metal':11,'Hollow Metal':16,'Broken Concrete':19}
ALLOWED={'NiNode','BSFadeNode','NiTriShape','NiTriStrips','NiTriShapeData','NiTriStripsData','BSShaderPPLightingProperty','BSShaderTextureSet','NiAlphaProperty','NiMaterialProperty','NiVertexColorProperty','NiSpecularProperty'}

def bounds(mesh,padding=0.,minimum=1.):
    if not math.isfinite(padding) or not 0<=padding<=1024:raise ValueError('Padding must be 0–1024 game units.')
    if not math.isfinite(minimum) or not 0.1<=minimum<=1024:raise ValueError('Minimum thickness must be 0.1–1024 game units.')
    out=[]
    for a,b in mesh.bounds:
        if not all(math.isfinite(x) and abs(x)<1e8 for x in (a,b)):raise ValueError('Invalid model bounds')
        center=(a+b)/2;half=max((b-a)/2+padding,minimum/2);out.append((center-half,center+half))
    return tuple(out)

def edges(box):
    v=list(product(*box));return [(a,b) for i,a in enumerate(v) for j,b in enumerate(v) if i<j and (i^j) in (1,2,4)]

def header(model):
    r=Reader(model.raw);r.skip(model.raw.index(b'\n')+1);start=r.p;_,_,_,num,_=r.get('IBIII')
    for _ in range(3):r.skip(r.get('B'))
    prefix=model.raw[:r.p];types=[r.string() for _ in range(r.get('H'))];ids=[r.get('H') for _ in range(num)];r.skip(num*4)
    n=r.count();r.skip(4);names=[r.string() for _ in range(n)];groups=r.count();groupdata=r.take(groups*4)
    return prefix,start+9,types,ids,names,groups,groupdata

def root_info(model):
    r=Reader(model.tail);roots=r.refs()
    if r.p!=len(r.b) or len(roots)!=1 or roots[0]!=0 or model.kinds[0] not in ('NiNode','BSFadeNode'):raise ValueError('Collision generation requires a single root NiNode or BSFadeNode at block 0.')
    if set(model.kinds)-ALLOWED:raise ValueError('Existing collision, extra data, controllers or unsupported nodes found. Original collision is preserved.')
    r=Reader(model.blocks[0]);name=r.get('i');extra=r.refs();ctrl=r.get('i');flags=r.get('I');translation=r.get('3f');rotation=r.get('9f');scale=r.get('f');props=r.refs();offset=r.p;coll=r.get('i')
    if extra or ctrl!=-1 or translation!=(0.,0.,0.) or rotation!=IDENTITY or scale!=1. or coll!=-1:raise ValueError('Requires an untransformed, collision-free root without extra data.')
    return offset

from collision_surface import SHAPE as SURFACE_SHAPE, surface_hulls
SHAPES=('Box','Convex Hull','Compound (Mesh Islands)',SURFACE_SHAPE)
PROPERTY=P('III',0,0,0x80000000)


def mesh_islands(mesh):
    """Weld exact positions (including UV seams), then connect face vertices."""
    parent={};points={}
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for face in mesh.faces:
        ids=[]
        for i in face:
            v=tuple(mesh.vertices[i]);j=points.setdefault(v,len(points));parent.setdefault(j,j);ids.append(j)
        for j in ids[1:]:parent[find(j)]=find(ids[0])
    groups={}
    for v,i in points.items():groups.setdefault(find(i),[]).append(v)
    return list(groups.values())


def convex(points,minimum):
    """Compute outward half-spaces from float32 Havok-space vertices."""
    try:
        import numpy as np
        from scipy.spatial import ConvexHull,QhullError
    except ImportError as e:raise ValueError('Convex collision requires SciPy. Run Install_Collision_Support.bat (Windows) or install scipy in the app Python environment.') from e
    a=np.asarray(points,dtype=np.float64)
    if len(a)<3 or not np.isfinite(a).all() or np.max(np.abs(a))>=1e8:raise ValueError('Invalid hull vertices.')
    a=np.unique(a,axis=0);center=a.mean(axis=0);_,sing,vh=np.linalg.svd(a-center,full_matrices=False)
    if len(sing)<2 or sing[1]<=max(sing[0],1)*1e-9:raise ValueError('Collinear collision island; use Box or repair geometry.')
    if len(sing)<3 or sing[2]<=max(sing[0],1)*1e-9:
        # Planar meshes need a physical volume; extrude along their normal.
        delta=vh[-1]*minimum/2;a=np.concatenate((a+delta,a-delta))
    a=np.unique((a/SCALE).astype(np.float32),axis=0).astype(np.float64)
    try:h=ConvexHull(a)
    except QhullError as e:raise ValueError('Cannot construct a nondegenerate convex hull.') from e
    if len(h.vertices)>255:raise ValueError('Hull exceeds 255 vertices. Simplify the mesh or split it into smaller islands.')
    vertices=sorted(tuple(map(float,a[i])) for i in h.vertices)
    planes=[]
    for eq in h.equations:
        plane=tuple(map(float,eq))
        if not any(max(abs(x-y) for x,y in zip(plane,p))<1e-7 for p in planes):planes.append(plane)
    return vertices,sorted(planes),[]


def hulls(mesh,shape='Convex Hull',minimum=1.):
    bounds(mesh,0,minimum)
    if len(mesh.vertices)>150000 or len(mesh.faces)>300000:raise ValueError('Collision source exceeds the interactive hull limit; simplify the model first.')
    if shape=='Compound (Mesh Islands)':groups=mesh_islands(mesh)
    elif shape=='Convex Hull':groups=[[mesh.vertices[i] for i in sorted({i for f in mesh.faces for i in f})]]
    else:raise ValueError('Unknown collision shape')
    if not 1<=len(groups)<=64:raise ValueError('Compound collision requires 1–64 connected mesh islands.')
    return [convex(p,minimum) for p in groups]


def hull_block(hull,material):
    verts,planes,_=hull
    return P('If',MATERIALS[material],.005)+PROPERTY*2+P('I',len(verts))+b''.join(P('4f',*v,0) for v in verts)+P('I',len(planes))+b''.join(P('4f',*p) for p in planes)


def generate(model,material='Stone',padding=0.,minimum=1.,shape_type='Box',proxy=None):
    """Return a detached ModelCopy. Geometry and existing block IDs stay intact."""
    if material not in MATERIALS:raise ValueError('Unknown collision material')
    offset=root_info(model);mesh=parse_nif(model.raw);box=bounds(mesh,padding,minimum)
    if proxy is not None and shape_type!=SURFACE_SHAPE:raise ValueError('Collision proxy requires Mesh Surface.')
    if shape_type=='Box':
        center=tuple((a+b)/2/SCALE for a,b in box);half=tuple((b-a)/2/SCALE for a,b in box);h=[]
    else:
        if padding:raise ValueError('Box padding is not used for hulls. Set it to zero.')
        center=(0.,0.,0.);h=surface_hulls(proxy if proxy is not None else mesh,minimum) if shape_type==SURFACE_SHAPE else hulls(mesh,shape_type,minimum)
    prefix,num_offset,types,ids,names,groups,groupdata=header(model)
    if groups:raise ValueError('Grouped NIF block tables are not supported.')
    blocks=list(model.blocks);n=len(blocks);collision,body,shape=range(n,n+3)
    compound=shape_type in ('Compound (Mesh Islands)',SURFACE_SHAPE) and len(h)>1
    count=1+len(h) if compound else 1
    bsx=shape+count
    if bsx+1>50000:raise ValueError('Too many NIF blocks')
    # NiObjectNET extras inserted before the controller; attach collision to root.
    root=blocks[0];blocks[0]=root[:4]+P('Ii',1,bsx)+root[8:offset]+P('i',collision)+root[offset+4:]
    # bhkNiCollisionObject: target, flags ACTIVE, body ref.
    blocks.append(P('iHi',0,1,body))
    # bhkWorldObject + bhkEntity (32 bytes), then 550/660 rigid body info.
    filt=P('BBH',1,0,0);response=P('BBH',1,0,0xffff)
    rigid=P('i',shape)+filt+P('4xB3xIII',1,0,0,0x80000000)+response
    rigid+=b'\0'*4+filt+b'\0'*4+response+b'\0'*4
    rigid+=P('4f4f',*center,0,0,0,0,1)+b'\0'*32 # translation, quaternion, velocities
    rigid+=b'\0'*48+b'\0'*16 # inertia tensor and center of mass (fixed body)
    rigid+=P('8f',0,.1,.05,.5,0,104.4,31.57,.1)+P('4B',7,1,1,1)+b'\0'*12+P('II',0,0)
    blocks.append(rigid)
    kinds=['bhkCollisionObject','bhkRigidBodyT']
    if shape_type=='Box':
        radius=min(.05,min(half)*.1);blocks.append(P('If8x4f',MATERIALS[material],radius,*half,0));kinds.append('bhkBoxShape')
    else:
        if compound:
            refs=range(shape+1,shape+1+len(h))
            blocks.append(P('I',len(h))+b''.join(P('i',r) for r in refs)+P('I',MATERIALS[material])+PROPERTY*2+P('I',len(h))+b'\0'*(4*len(h)))
            kinds.append('bhkListShape')
        blocks.extend(hull_block(x,material) for x in h);kinds.extend(['bhkConvexVerticesShape']*len(h))
    if b'BSX' not in names:names.append(b'BSX')
    blocks.append(P('iI',names.index(b'BSX'),2))
    for kind in (*kinds,'BSXFlags'):
        k=kind.encode('ascii')
        if k not in types:types.append(k)
        ids.append(types.index(k))
    prefix=prefix[:num_offset]+P('I',len(blocks))+prefix[num_offset+4:]
    sized=lambda b:P('I',len(b))+b
    raw=prefix+P('H',len(types))+b''.join(map(sized,types))+b''.join(P('H',x) for x in ids)+b''.join(P('I',len(b)) for b in blocks)+P('II',len(names),max(map(len,names),default=0))+b''.join(map(sized,names))+P('I',groups)+groupdata+b''.join(blocks)+model.tail
    result=ModelCopy(raw)
    new=parse_nif(raw)
    if (new.vertices,new.faces,new.uvs,new.parts)!=(mesh.vertices,mesh.faces,mesh.uvs,mesh.parts):raise ValueError('Collision changed visible model geometry')
    if shape_type=='Box':
        actual=inspect_box(result)
        if actual is None or any(abs(a-b)>max(1e-4,abs(b)*1e-6) for p,q in zip(actual,box) for a,b in zip(p,q)):raise ValueError('Collision bounds failed round-trip validation')
    else:
        actual=inspect_hulls(result)
        if len(actual)!=len(h) or any(v!=[tuple(x*SCALE for x in q) for q in expected[0]] or planes!=[struct.unpack('<4f',P('4f',*q)) for q in expected[1]] for (v,planes),expected in zip(actual,h)):raise ValueError('Collision hull failed round-trip validation')
    result.texture_hints=dict(getattr(model,'texture_hints',{}));return result

def inspect_box(model):
    """Decode a simple root-attached box, not arbitrary game collision graphs."""
    try:
        if model.kinds[0] not in ('NiNode','BSFadeNode'):return None
        r=Reader(model.blocks[0]);r.skip(4);r.refs();r.skip(8)
        if r.get('3f')!=(0.,0.,0.) or r.get('9f')!=IDENTITY or r.get('f')!=1.:return None
        r.refs();c=r.get('i')
        if not 0<=c<len(model.blocks) or model.kinds[c]!='bhkCollisionObject':return None
        target,flags,b=struct.unpack('<iHi',model.blocks[c]);
        if target!=0 or not 0<=b<len(model.blocks) or model.kinds[b]!='bhkRigidBodyT':return None
        body=model.blocks[b];s=struct.unpack_from('<i',body)[0]
        if not 0<=s<len(model.blocks) or model.kinds[s]!='bhkBoxShape' or len(body)!=236:return None
        center=struct.unpack_from('<3f',body,52);rotation=struct.unpack_from('<4f',body,68)
        if rotation!=(0.,0.,0.,1.):return None
        half=struct.unpack_from('<3f',model.blocks[s],16)
        if not all(math.isfinite(x) for x in center+half) or min(half)<=0:return None
        return tuple(((a-b)*SCALE,(a+b)*SCALE) for a,b in zip(center,half))
    except (ValueError,IndexError,struct.error):return None

def inspect_hulls(model):
    """Decode simple root-attached static hulls and verify their half-spaces."""
    try:
        if not model.kinds or model.kinds[0] not in ('NiNode','BSFadeNode'):return []
        r=Reader(model.blocks[0]);r.skip(4);r.refs();r.skip(8)
        if r.get('3f')!=(0.,0.,0.) or r.get('9f')!=IDENTITY or r.get('f')!=1.:return []
        r.refs();c=r.get('i')
        if not 0<=c<len(model.blocks) or model.kinds[c]!='bhkCollisionObject':return []
        target,flags,b=struct.unpack('<iHi',model.blocks[c])
        if target!=0 or not 0<=b<len(model.blocks) or model.kinds[b]!='bhkRigidBodyT':return []
        body=model.blocks[b];s=struct.unpack_from('<i',body)[0]
        if len(body)!=236 or struct.unpack_from('<8f',body,52)!=(0.,0.,0.,0.,0.,0.,0.,1.) or not 0<=s<len(model.blocks):return []
        refs=[s]
        if model.kinds[s]=='bhkListShape':
            r=Reader(model.blocks[s]);n=r.count(64);refs=[r.get('i') for _ in range(n)];r.skip(28)
            if r.count(64)!=n or r.take(4*n)!=b'\0'*(4*n) or r.p!=len(r.b) or len(set(refs))!=n:return []
        result=[]
        for i in refs:
            if not 0<=i<len(model.blocks) or model.kinds[i]!='bhkConvexVerticesShape':return []
            r=Reader(model.blocks[i]);r.skip(32);nv=r.count(255);vertices=[r.get('4f') for _ in range(nv)];np=r.count(1024);planes=[r.get('4f') for _ in range(np)]
            if nv<4 or np<4 or r.p!=len(r.b) or not all(math.isfinite(x) for v in vertices+planes for x in v):return []
            for p in planes:
                if abs(sum(x*x for x in p[:3])-1)>1e-5:return []
                d=[sum(x*y for x,y in zip(v[:3],p[:3]))+p[3] for v in vertices];tol=max(1e-5,max(abs(x) for v in vertices for x in v)*1e-6)
                if max(d)>tol or abs(max(d))>tol:return []
            result.append(([tuple(x*SCALE for x in v[:3]) for v in vertices],planes))
        return result
    except (ValueError,IndexError,struct.error):return []


def hull_edges(decoded):
    # An edge lies on at least two distinct supporting planes.
    out=[]
    for vertices,planes in decoded:
        tol=max(1e-5,max(abs(x)/SCALE for v in vertices for x in v)*1e-6)
        supports=[{i for i,p in enumerate(planes) if abs(sum(x*y/SCALE for x,y in zip(v,p[:3]))+p[3])<=tol} for v in vertices]
        for i,a in enumerate(vertices):
            for j in range(i+1,len(vertices)):
                if len(supports[i]&supports[j])>=2:out.append((a,vertices[j]))
    return out

def commit_variant(world,base,material='Stone',padding=0.,minimum=1.,shape_type='Box',proxy=None):
    from asset_variants import items
    from asset_materials import decoded,encoded
    item=items(world).get(str(base))
    if not item or item.get('type')!='STAT':raise ValueError('Choose a project-owned static asset variant.')
    path=f"meshes/ftt_variants/{item['variant_token']}/model.nif"
    model=ModelCopy(decoded(world.variant_assets[path]));new=generate(model,material,padding,minimum,shape_type,proxy)
    result=copy(world);result.variant_assets={**world.variant_assets,path:encoded(new.raw)};result.validate();return result,new
