"""Low-poly static surface collision authoring. No MOPP bytecode is emitted.
Each triangle becomes a thin convex prism; optionally use a collision-only OBJ.
"""
from pathlib import Path
import math
from meshes import Mesh
from obj_import import cross, sub, unit

SHAPE='Mesh Surface (Triangle Prisms)'
LIMIT=64


def read_proxy(path,scale=1.):
    """Read geometry only, no MTL, texture, or external resource access."""
    path=Path(path)
    if path.suffix.lower()!='.obj' or path.stat().st_size>4*1024*1024:
        raise ValueError('Choose a collision OBJ no larger than 4 MiB.')
    if not math.isfinite(scale) or not 0<scale<=100000:
        raise ValueError('Proxy scale must be positive and finite (max 100000).')
    verts=[];faces=[]
    for number,line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(),1):
        a=line.partition('#')[0].split()
        if not a:continue
        try:
            if a[0]=='v':
                if len(a)!=4:raise ValueError('Expected XYZ vertex')
                v=tuple(float(x)*scale for x in a[1:])
                if not all(math.isfinite(x) and abs(x)<1e8 for x in v):raise ValueError('Invalid vertex')
                verts.append(v)
                if len(verts)>20000:raise ValueError('Too many vertices in collision proxy')
            elif a[0]=='f':
                if len(a)!=4:raise ValueError('Triangulate collision faces before export')
                ids=[]
                for token in a[1:]:
                    i=int(token.split('/')[0]);i=i-1 if i>0 else len(verts)+i if i<0 else -1
                    if not 0<=i<len(verts):raise ValueError('Invalid face index')
                    ids.append(i)
                faces.append(tuple(ids))
                if len(faces)>LIMIT:raise ValueError(f'Collision proxy exceeds {LIMIT} triangles; simplify it first')
            elif a[0] in ('l','p','curv','surf'):raise ValueError('Only triangle geometry is supported')
        except (ValueError,OverflowError) as e:raise ValueError(f'Collision OBJ line {number}: {e}') from e
    if not faces:raise ValueError('Collision OBJ contains no triangles')
    return Mesh(verts,faces)


def surface_hulls(mesh,thickness):
    from collision import convex
    if not math.isfinite(thickness) or not .1<=thickness<=1024:raise ValueError('Surface thickness must be 0.1–1024 game units.')
    if not 1<=len(mesh.faces)<=LIMIT:raise ValueError(f'Mesh Surface supports 1–{LIMIT} triangles. Use a simplified collision OBJ for larger models.')
    out=[];seen=set()
    for i,face in enumerate(mesh.faces):
        if len(face)!=3 or any(not isinstance(j,int) or not 0<=j<len(mesh.vertices) for j in face):raise ValueError(f'Invalid collision triangle {i+1}')
        a,b,c=(tuple(mesh.vertices[j]) for j in face)
        if not all(math.isfinite(x) and abs(x)<1e8 for v in (a,b,c) for x in v):raise ValueError(f'Invalid collision triangle {i+1}')
        key=tuple(sorted((a,b,c)))
        if key in seen:continue
        seen.add(key)
        try:n=unit(cross(sub(b,a),sub(c,a)))
        except ValueError as e:raise ValueError(f'Degenerate collision triangle {i+1}') from e
        d=tuple(x*thickness/2 for x in n)
        points=[tuple(x+s*y for x,y in zip(v,d)) for s in (-1,1) for v in (a,b,c)]
        h=convex(points,thickness)
        if len(h[0])!=6:raise ValueError(f'Triangle {i+1} collapsed at Havok float32 precision')
        out.append(h)
    return out
