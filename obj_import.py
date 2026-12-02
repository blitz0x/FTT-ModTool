"""Bounded static Wavefront OBJ -> experimental Bethesda stream 34 NIF.
OBJ must have triangulated UV-mapped faces; no external tool required.
"""
from pathlib import Path
import math, struct
from collections import defaultdict
from meshes import IDENTITY, MAX_BYTES, parse_nif
from asset_workshop import ModelCopy

def P(fmt,*v):return struct.pack('<'+fmt,*v)
def sized(s):return P('I',len(s))+s

def unit(v):
    n=math.hypot(*v)
    if n<1e-12:raise ValueError('Degenerate face or normal')
    return tuple(x/n for x in v)
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])

def local_file(root,name):
    p=(root/name.replace('\\','/')).resolve()
    return p if p.is_relative_to(root.resolve()) and p.is_file() else None

def load_obj(path,scale=1.0):
    path=Path(path);root=path.parent.resolve()
    if not math.isfinite(scale) or not 0<scale<=100000:raise ValueError('Invalid import scale')
    if path.stat().st_size>MAX_BYTES:raise ValueError('OBJ exceeds 64 MiB')
    vertices=[];uvs=[];normals=[];groups=defaultdict(list);material='Default';libs=[]
    def vec(args,n):
        if len(args)<n:raise ValueError('Incomplete coordinate')
        v=tuple(float(x) for x in args[:n])
        if not all(math.isfinite(x) and abs(x)<1e7 for x in v):raise ValueError('Invalid coordinate')
        return v
    def idx(s,arr):
        i=int(s);i=i-1 if i>0 else len(arr)+i if i<0 else -1
        if not 0<=i<len(arr):raise ValueError('OBJ index out of range')
        return i
    for line_no,line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(),1):
        line=line.partition('#')[0].strip()
        if not line:continue
        # Accept tabs as standard whitespace too.
        fields=line.split(None,1);tag=fields[0];rest=fields[1] if len(fields)>1 else '';a=rest.split()
        try:
            if tag=='v':
                v=tuple(x*scale for x in vec(a,3))
                if any(abs(x)>=1e8 for x in v):raise ValueError('Scaled vertex exceeds game coordinate limit')
                vertices.append(v)
            elif tag=='vt':u,v=vec(a,2);uvs.append((u,1-v))
            elif tag=='vn':normals.append(unit(vec(a,3)))
            elif tag=='usemtl':material=rest.strip() or 'Default'
            elif tag=='mtllib':libs.append(rest.strip())
            elif tag=='f':
                if len(a)!=3:raise ValueError('Triangulate faces in Blender before exporting OBJ')
                face=[]
                for token in a:
                    p=token.split('/')
                    if len(p) not in (2,3) or not p[1]:raise ValueError('Every face corner needs a UV coordinate')
                    face.append((idx(p[0],vertices),idx(p[1],uvs),idx(p[2],normals) if len(p)==3 and p[2] else None))
                groups[material].append(face)
            elif tag in ('l','p','curv','surf'):raise ValueError('Only triangle mesh geometry is supported')
        except (ValueError,OverflowError) as e:raise ValueError(f'OBJ line {line_no}: {e}') from e
    if not groups:raise ValueError('OBJ contains no triangles')
    if len(groups)>256:raise ValueError('Maximum 256 material groups')
    maps={}
    for name in libs:
        p=local_file(root,name)
        if not p:continue
        if p.stat().st_size>4*1024*1024:raise ValueError('MTL exceeds 4 MiB')
        current=None
        for line in p.read_text(encoding='utf-8-sig').splitlines():
            a=line.partition('#')[0].strip().split(None,1)
            if len(a)!=2:continue
            if a[0]=='newmtl':current=a[1].strip()
            elif a[0]=='map_Kd' and current and not a[1].startswith('-'):
                f=local_file(root,str(p.parent.relative_to(root)/a[1].strip().strip('"')))
                if f and f.suffix.lower() in ('.dds','.png','.jpg','.jpeg'):maps[current]=f
    blocks=[];kinds=[];names=[];hints={};children=[]
    def add(kind,b):kinds.append(kind);blocks.append(b);return len(blocks)-1
    def av(name,props):return P('iiiI3f9ffI',name,0,-1,14,0,0,0,*IDENTITY,1,len(props))+b''.join(P('i',x) for x in props)+P('i',-1)
    add('NiNode',b'');names.append('Root')
    for material,faces in groups.items():
        vs=[];ts=[];ns=[];tris=[];lookup={}
        for j,face in enumerate(faces):
            v=[vertices[c[0]] for c in face];normal=unit(cross(sub(v[1],v[0]),sub(v[2],v[0])))
            triangle=[]
            for c in face:
                key=(c,j if c[2] is None else -1)
                if key not in lookup:
                    lookup[key]=len(vs);vs.append(vertices[c[0]]);ts.append(uvs[c[1]]);ns.append(normals[c[2]] if c[2] is not None else normal)
                triangle.append(lookup[key])
            tris.append(triangle)
        if len(vs)>65535 or len(tris)>65535:raise ValueError('Material group exceeds 65535 vertices or triangles; split mesh/material in Blender')
        # Per-corner UV seams are retained. Compute
        # an orthogonal tangent frame for the native normal-map vertex stream.
        ta=[[0.,0.,0.] for _ in vs];bi=[[0.,0.,0.] for _ in vs]
        for a,b,c in tris:
            e1=sub(vs[b],vs[a]);e2=sub(vs[c],vs[a]);du1,dv1=sub(ts[b],ts[a]);du2,dv2=sub(ts[c],ts[a]);det=du1*dv2-du2*dv1
            if abs(det)<1e-12:continue
            t=tuple((e1[i]*dv2-e2[i]*dv1)/det for i in range(3));bt=tuple((e2[i]*du1-e1[i]*du2)/det for i in range(3))
            for v in (a,b,c):
                for i in range(3):ta[v][i]+=t[i];bi[v][i]+=bt[i]
        tangents=[];bitangents=[]
        for n,t,b in zip(ns,ta,bi):
            t=sub(t,tuple(dot(t,n)*x for x in n))
            if math.hypot(*t)<1e-12:t=cross(n,(1,0,0) if abs(n[0])<.9 else (0,1,0))
            t=unit(t);b2=cross(n,t);sign=-1 if dot(b2,b)<0 else 1
            tangents.append(t);bitangents.append(tuple(sign*x for x in b2))
        center=tuple((min(v[i] for v in vs)+max(v[i] for v in vs))/2 for i in range(3));radius=max(math.dist(center,v) for v in vs)
        s=len(blocks);children.append(s);nameidx=len(names);names.append(material)
        add('NiTriShape',av(nameidx,[s+2])+P('iiIiB',s+1,-1,0,-1,0))
        data=P('iHBBB',0,len(vs),0,0,1)+b''.join(P('3f',*v) for v in vs)+P('HB',0x1041,1)+b''.join(P('3f',*n) for stream in (ns,tangents,bitangents) for n in stream)+P('4fB',*center,radius,0)+b''.join(P('2f',*uv) for uv in ts)+P('HiHI B',0x4000,-1,len(tris),len(tris)*3,1)+b''.join(P('3H',*t) for t in tris)+P('H',0)
        add('NiTriShapeData',data)
        # Default lighting shader, depth test/write, no skin or alpha flags.
        add('BSShaderPPLightingProperty',P('iiiHIII fIi 4f',-1,0,-1,1,1,0x80000000,1,1.,3,s+3,0,0,4,1))
        tex=f'textures\\obj_material_{s}.dds'.encode('ascii')
        add('BSShaderTextureSet',P('I',6)+sized(tex)+P('5I',0,0,0,0,0))
        if material in maps:hints[s+3,0]=maps[material]
    blocks[0]=av(0,[])+P('I',len(children))+b''.join(P('i',x) for x in children)+P('I',0)
    types=list(dict.fromkeys(kinds));strings=[n.encode('cp1252',errors='replace') for n in names]
    raw=b'Gamebryo File Format, Version 20.2.0.7\n'+P('IBIII',0x14020007,1,11,len(blocks),34)+b'\0\0\0'+P('H',len(types))+b''.join(sized(t.encode()) for t in types)+b''.join(P('H',types.index(k)) for k in kinds)+b''.join(P('I',len(b)) for b in blocks)+P('II',len(strings),max(map(len,strings)))+b''.join(sized(n) for n in strings)+P('I',0)+b''.join(blocks)+P('Ii',1,0)
    model=ModelCopy(raw);mesh=parse_nif(raw)
    if len(mesh.faces)!=sum(map(len,groups.values())):raise ValueError('Converted triangle count differs from OBJ')
    model.texture_hints=hints
    return model
