"""Experimental topology-preserving Fallout NV stream 34 shape writer.
Only existing triangle vertex streams are changed. No new skin or morph topology.
"""
import math, struct
from meshes import Reader, SHAPES, NODES, geom, transformed, parse_nif, character_gore_name
from sculpt import active as sculpt_active
from ftt.characters.body_studio import shape_frames, is_body, SLIDERS, FACE_SLIDERS, shape_settings


def rewrite(raw, deform):
    old=parse_nif(raw)
    r=Reader(raw);r.skip(raw.index(b'\n')+1)
    version,endian,user,num,bs=r.get('IBIII')
    if (version,endian,user,bs)!=(0x14020007,1,11,34):raise ValueError('Unsupported shape NIF version')
    for _ in range(3):r.skip(r.get('B'))
    types=[r.string().decode('ascii') for _ in range(r.get('H'))];kinds=[types[r.get('H')&0x7fff] for _ in range(num)];sizes=[r.get('I') for _ in range(num)]
    n=r.count();r.skip(4);names=[r.string().decode('cp1252',errors='replace') for _ in range(n)];r.skip(4*r.count())
    offsets=[];blocks=[]
    for size in sizes:offsets.append(r.p);blocks.append(r.take(size))
    roots=r.refs();out=bytearray(raw);done={};changed=0
    def forward(p,chain):
        for t,m,s in chain:
            x,y,z=p
            p=(t[0]+s*(m[0]*x+m[3]*y+m[6]*z),t[1]+s*(m[1]*x+m[4]*y+m[7]*z),t[2]+s*(m[2]*x+m[5]*y+m[8]*z))
        return p
    def inverse(p,chain):
        for t,m,s in reversed(chain):
            x=(p[0]-t[0])/s;y=(p[1]-t[1])/s;z=(p[2]-t[2])/s
            p=(m[0]*x+m[1]*y+m[2]*z,m[3]*x+m[4]*y+m[5]*z,m[6]*x+m[7]*y+m[8]*z)
        return p
    def checked_chain(chain):
        # Each transform is constant for a triangle stream, not per vertex.
        for t,m,s in chain:
            if abs(s)<1e-8:raise ValueError('Singular NIF transform')
            if any(abs(sum(m[i+3*k]*m[j+3*k] for k in range(3))-(i==j))>1e-3 for i in range(3) for j in range(3)):raise ValueError('Non-orthogonal NIF transform')
        return [(t,m,s) for t,m,s in chain if t!=(0.,0.,0.) or m!=(1.,0.,0.,0.,1.,0.,0.,0.,1.) or s!=1.]
    def visit(idx,chain,seen):
        nonlocal changed
        if idx<0 or idx>=num or idx in seen or len(chain)>100:return
        typ=kinds[idx]
        if typ not in SHAPES|NODES:return
        b=Reader(blocks[idx]);nameidx=b.get('i');b.refs();b.skip(4);flags=b.get('I');t=b.get('3f');m=b.get('9f');s=b.get('f');b.refs();b.skip(4)
        chain=[(t,m,s)]+chain
        if typ not in SHAPES:
            for child in b.refs():visit(child,chain,seen|{idx})
            return
        ref=b.get('i')
        if not 0<=ref<num or kinds[ref] not in ('NiTriShapeData','NiTriStripsData'):raise ValueError('Unsupported triangle stream')
        verts,faces,uv=geom(blocks[ref],kinds[ref]);n=len(verts)
        if not n:return
        chain=checked_chain(chain)
        def apply(v):return [inverse(p,chain) for p in deform([forward(p,chain) for p in v])]
        new=apply(verts)
        if ref in done:
            if any(math.dist(a,b)>1e-4 for a,b in zip(done[ref],new)):raise ValueError('Instanced triangle data needs different deformations')
            return
        done[ref]=new
        if all(math.dist(a,b)<1e-5 for a,b in zip(verts,new)):return
        q=Reader(blocks[ref]);q.skip(9);base=offsets[ref];struct.pack_into('<'+str(n*3)+'f',out,base+q.p,*(x for v in new for x in v));q.skip(n*12);flags=q.get('H');has_norm=q.get('B')
        # Transform normal/tangent directions via local Jacobian, preserving seams.
        if has_norm:
            eps=max(.001,max(math.dist(a,b) for a,b in zip(verts,new))*.0001)
            samples=[tuple(v[k]+(eps if k==j else 0) for k in range(3)) for v in verts for j in range(3)]
            shifted=apply(samples)
            def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
            def unit(v):
                norm=math.sqrt(sum(x*x for x in v));return tuple(x/norm for x in v) if norm>1e-10 else None
            jac=[[(tuple((shifted[3*i+j][k]-new[i][k])/eps for k in range(3))) for j in range(3)] for i in range(n)]
            for channel in range(3 if flags&4096 else 1):
                for i,cols in enumerate(jac):
                    off=q.p;old=q.get('3f');a,b,c=cols
                    basis=[cross(b,c),cross(c,a),cross(a,b)] if channel==0 else cols
                    v=unit(tuple(sum(old[j]*basis[j][k] for j in range(3)) for k in range(3)))
                    if v:struct.pack_into('<3f',out,base+off,*v)
        center=tuple((min(v[i] for v in new)+max(v[i] for v in new))/2 for i in range(3));radius=max(math.dist(center,v) for v in new)
        struct.pack_into('<4f',out,base+q.p,*center,radius);changed+=1
    for root in roots:visit(root,[],set())
    baked=bytes(out);new=parse_nif(baked)
    if old.faces!=new.faces or old.uvs!=new.uvs or len(old.vertices)!=len(new.vertices):raise ValueError('Shape topology changed')
    return baked,changed


def baked_character(character):
    """Bake reference body/head and directly carried outfits. Keep draft unchanged."""
    from copy import copy
    from ftt.characters.character_preview import load_pieces,resolved_pieces
    from ftt.characters.outfit_fit import isolated
    private=isolated(character)
    c=copy(character);c.private_meshes=dict(character.private_meshes)
    if not (private or any(character.shape_values.values()) or sculpt_active(character) or getattr(character,'outfit_corrections',{})):return c
    if character.templated:raise ValueError('Inherited NPC shape cannot be exported')
    labels={"Head","Upper body","Left hand","Right hand"}
    if any(character.shape_values.get(k,0) for k in FACE_SLIDERS) or sculpt_active(character,"Face"):labels.update(("Ears","Mouth","Lower teeth","Upper teeth","Tongue","Left eye","Right eye"))
    pieces,_=load_pieces(character,None,facegen=False,library=character.library,load_textures=False,labels=labels);pieces=resolved_pieces(character,pieces,True);frames=shape_frames(pieces,*shape_settings(character),getattr(character,'sculpt_strokes',[]))
    for active,frame in [(SLIDERS,frames[0]),(FACE_SLIDERS,frames[1])]:
        if (any(character.shape_values.get(k,0) for k in active) or sculpt_active(character,'Body' if active is SLIDERS else 'Face')) and not frame:raise ValueError('Required reference body or head mesh is unavailable; shape not exported')
    if private:
        required={r for r in character.resources if character.body_mesh_allowed(r) and r.label.split(' mesh')[0] in ('Upper body','Left hand','Right hand')}
        loaded={p.model_resource for p in pieces if p.model_resource and is_body(p)}
        if not any(r.label.startswith('Upper body mesh') for r in required) or not required<=loaded:
            raise ValueError('Cannot isolate body: one or more reference body meshes could not be loaded')
    count=0;body_changed=False;face_changed=False
    for piece in pieces:
        r=piece.model_resource
        # Preview-only attachment placement must not leak into NIF baking.
        if piece.preview_placement or not r or not c.body_mesh_allowed(r):continue
        body=is_body(piece);frame=frames[0 if body else 1];values={k:character.shape_values.get(k,0) for k in (SLIDERS if body else FACE_SLIDERS)}
        deforming=bool(any(values.values()) or sculpt_active(character,'Body' if body else 'Face'))
        if not frame or not (deforming or body and private):continue
        if r in character.shared_meshes:raise ValueError('Reset the shared mesh replacement before baking NPC-only sliders')
        raw=character.private_meshes[r][0] if r in character.private_meshes else character.library.read_asset(r.path)
        data,n=rewrite(raw,lambda v:frame.deform(v,values)) if deforming else (raw,0)
        if n or body and private:
            c.private_meshes[r]=(data if n else raw,parse_nif(data if n else raw));count+=n
        if n:
            if body:body_changed=True
            else:face_changed=True
    if (any(character.shape_values.get(k,0) for k in SLIDERS) or sculpt_active(character,'Body')) and not body_changed:raise ValueError('No body vertices matched the slider regions')
    if (any(character.shape_values.get(k,0) for k in FACE_SLIDERS) or sculpt_active(character,'Face')) and not face_changed:raise ValueError('No head vertices matched the slider regions')
    if private or getattr(character,'outfit_corrections',{}):
        from ftt.characters.outfit_fit import bake_outfits
        c.fitted_outfits=bake_outfits(character)
    c.shape_values={};c.sculpt_strokes=[];c.outfit_corrections={};c.individual_body=False;return c
