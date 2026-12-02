"""Static NIF character assembly; no invented geometry, skinning or FaceGen.
The comparison uses identical geometry and different diffuse resources.
"""
from dataclasses import dataclass, field

# New Vegas reference characters face +Y; Camera yaw 180 looks from +Y.
CHARACTER_FRONT_YAW=180
CHARACTER_BACK_YAW=0
import hashlib, struct
from sculpt import active
from meshes import Mesh
from ftt.characters.character_workshop import path_for, resolve
from ftt.characters.body_studio import piece_vertices, shape_frames, shape_settings


def named_npcs(index, query='', limit=500):
    q=query.casefold().split()
    rows=[r for r in index.winners.values() if r.typ=='NPC_' and r.top and not r.flags&0x20 and (r.name or r.edid) and index.editable(r)]
    rows=[r for r in rows if all(w in f'{r.name} {r.edid} {r.source} {r.id:08x}'.casefold() for w in q)]
    rows.sort(key=lambda r:(not bool(r.name), not r.name.casefold().startswith(query.casefold().strip()), (r.name or r.edid).casefold(),r.source,r.id))
    return rows[:limit],len(rows)

@dataclass(frozen=True)
class Outfit:
    label:str
    path:str
    flags:int


# Match display names, not guessed FormIDs. Resolve the actual winning armor
# record and the sex-specific equipped mesh from the indexed plugins.
COMMON_OUTFITS=('Leather Armor','Leather Armor, Reinforced','Metal Armor','Metal Armor, Reinforced','Combat Armor','Combat Armor, Reinforced','NCR Ranger Combat Armor','NCR Trooper Armor','Vault 21 Jumpsuit','Vault 13 Jumpsuit','Wasteland Clothing','Merc Adventurer Outfit','Merc Cruiser Outfit','Raider Blastmaster Armor','T-45d Power Armor','T-51b Power Armor')

def outfit_for(character,row):
    try:
        d=character.index.read(row).fields();flags=d.get('BMDT',b'')
        if len(flags)<4:return None
        flags=struct.unpack_from('<I',flags)[0]
        path=path_for(d.get('MOD3' if character.female else 'MODL',b''),'model')
        if path:return Outfit(row.name or row.edid,path,flags)
    except (OSError,ValueError,KeyError,struct.error):return None
    return None

def preview_outfits(character,common=False):
    names={n.casefold():i for i,n in enumerate(COMMON_OUTFITS)}
    rows=[r for r in character.index.winners.values() if r.typ=='ARMO' and r.top and not r.flags&0x20 and (r.name or r.edid) and (not common or r.name.casefold() in names)]
    rows.sort(key=lambda r:(names.get(r.name.casefold(),len(names)),r.source!='falloutnv.esm',(r.name or r.edid).casefold(),r.id))
    result=[];seen=set()
    for row in rows:
        o=outfit_for(character,row)
        if not o or not o.flags&4:continue  # body outfits only, not helmets/accessories
        key=(o.path,o.flags)
        if key in seen:continue
        seen.add(key);result.append(o)
    return result

def outfits(character):
    result=[];seen=set()
    for k,b in character.parts:
        if k!='CNTO' or len(b)<8 or struct.unpack_from('<i',b,4)[0]<=0:continue
        row=resolve(character.index,character.row,b[:4],'ARMO')
        if not row or row.identity in seen:continue
        seen.add(row.identity);o=outfit_for(character,row)
        if o:result.append(o)
    counts={o.label:sum(x.label==o.label for x in result) for o in result}
    return sorted([Outfit(o.label+(f" [{i+1}]" if counts[o.label]>1 else ""),o.path,o.flags) for i,o in enumerate(result)],key=lambda o:(not bool(o.flags&4),o.label.casefold()))

@dataclass
class Piece:
    label:str
    mesh:Mesh
    resource:object=None
    target:str=None
    original:bytes=None
    model_resource:object=None
    preview_placement:bool=False
    scalp_checked:bool=False
    unfitted_mesh:Mesh=None  # aligned geometry before scalp fitting; preview only
    head_local_fallback:bool=False  # bounding-box placement, not a resolved attachment
    auto_hair_offset:tuple=(0,0,0)  # geometry-derived rigid translation, % head height
    color_delta:object=None  # Legacy diagnostic; unsafe EGT preview is disabled.
    outfit_path:str=None


def load_pieces(character,outfit=None,working=True,only_hair=False,facegen=None,library=None,load_textures=True,labels=None):
    pieces=[];notes=[];seen=set();resources=character.resources if working else getattr(character,'original_resources',character.resources)
    if working and getattr(character,'remove_eyebrows',False):
        from ftt.characters.eyebrow_parts import candidates
        removed=set(candidates(character).values())
        resources=[r for r in resources if r.row not in removed]
        notes.extend('Removed eyebrow add-on: '+(r.name or r.edid) for r in removed)
    # Separate worker-owned archive index from the component inspector.
    from meshes import MeshLibrary
    library=library if library is not None else MeshLibrary(character.library.root)
    from ftt.characters.facegen_preview import morph_for, preview_geometry_coefficients
    from ftt.characters.native_facegen import effective
    coeff=None;geometry_coeff=None;geometry_source='NPC coefficients only';head_morphed=False
    basis_mode=getattr(character,'facegen_basis_preview','Race + NIF')
    tri_base=basis_mode in ('Race + TRI','NPC + TRI')
    enabled=getattr(character,'facegen_preview',True) if facegen is None else facegen
    texture_only=working and getattr(character,'texture_only',False)
    if enabled and not getattr(character,'templated',False) and any(k in ('FGGS','FGGA') for k,_ in getattr(character,'parts',[])):
        try:
            coeff=effective(character,working);geometry_coeff=coeff
            if enabled and basis_mode in ('Race + TRI','Race + NIF'):geometry_coeff,geometry_source,_=preview_geometry_coefficients(character,coeff)
        except ValueError as e:notes.append(f'FaceGen reference fallback: {e}')
    def add(label,path,texture=None,model_resource=None):
        nonlocal head_morphed
        # The two race eye slots can share a local mesh, but remain separate attachments.
        key=(path,label) if label in ('Left eye','Right eye') else path
        if key in seen:return True
        seen.add(key)
        try:
            bind=label not in ('Head','Upper body','Left hand','Right hand') and not label.startswith('Inventory outfit:')
            mesh=None
            if enabled and coeff is not None and (label=='Head' or head_morphed and label in ('Hair','Ears','Mouth','Lower teeth','Upper teeth','Tongue')):
                try:
                    morph=morph_for(library,path,geometry_coeff,tri_base=tri_base)
                    mesh=library.load(path,character_preview=True,bind_candidates=bind,vertex_morph=morph,**({} if load_textures else {"load_textures":False}))
                    notes.append(f'{label}: experimental FaceGen applied to {morph.mapped} verified vertices (EGM basis {morph.basis}; {geometry_source}; {", ".join(sorted(morph.methods))}).')
                    if label=='Head':head_morphed=True
                except (ValueError,OSError,struct.error) as e:
                    if label=='Head' or 'Asset not found' not in str(e):notes.append(f'{label}: FaceGen reference fallback: {e} [asset: {path}]')
            if mesh is None:mesh=library.load(path,character_preview=True,bind_candidates=bind,**({} if load_textures else {"load_textures":False}))
            notes.extend(f'{label}: {note}' for note in mesh.preview_notes)
            paths=list(dict.fromkeys(p for _,_,p in mesh.parts if p))
            # Override only an exact diffuse match or an unambiguous one-material mesh.
            target=texture.path if texture and texture.path in paths else paths[0] if texture and len(paths)==1 else None
            if texture and not target and label in ('Left eye','Right eye') and not paths and len(mesh.uvs)==len(mesh.vertices) and len(set(mesh.uvs))>1:
                # EYES supplies the diffuse when the race mesh has no diffuse slot.
                from dataclasses import replace
                target=texture.path;mesh=replace(mesh,parts=[(a,b,target) for a,b,_ in mesh.parts or [(0,len(mesh.faces),None)]])
            if texture and not target:notes.append(f'{label}: cannot map record texture to a unique diffuse slot')
            if mesh.texture_errors:notes.append(f'{label}: {len(mesh.texture_errors)} missing texture(s)')
            original=None
            if load_textures and texture and target:
                try:original=library.read_asset(texture.path)
                except (OSError,ValueError) as e:notes.append(f'{label}: {e}')
            piece=Piece(label,mesh,texture,target,original,model_resource)
            if label.startswith("Inventory outfit:"):piece.outfit_path=path
            if label=='Head' and texture_only:notes.append('Edited head: custom texture mode; NPC and private race tint coefficients neutralized on export.')
            brow_paths=[p for p in paths if any(word in p.lower() for word in ('brow','eyebrow'))]
            if brow_paths or 'brow' in label.lower() or 'brow' in path.lower():notes.append(f'{label}: possible separate eyebrow mesh/material: '+', '.join(brow_paths or [path]))
            pieces.append(piece);return True
        except Exception as e:notes.append(f'{label}: {e}');return False
    eye=next((r for r in resources if r.row.typ=='EYES' and r.kind=='texture'),None)
    flags=outfit.flags if outfit and add('Inventory outfit: '+outfit.label,outfit.path) else 0
    # Resolve head first so incompatible head morphs cannot leave independently
    # morphed attachments on a reference face. Eyes retain their authored shape.
    for r in sorted(resources,key=lambda r: r.label.split(' mesh')[0]!='Head'):
        if r.kind!='model' or r.label=='NPC model' or only_hair and r.label!='Hair mesh':continue
        label=r.label.split(' mesh')[0]
        if labels is not None and label not in labels:continue
        if flags&4 and label=='Upper body' or flags&8 and label=='Left hand' or flags&16 and label=='Right hand' or flags&2 and label=='Hair' or flags&1 and ('shared race' in r.label and label not in ('Upper body','Left hand','Right hand') or label.startswith('Head part')):continue
        texture=next((t for t in resources if t.kind=='texture' and t.row==r.row and t.label.split(' texture')[0]==label),None)
        if label in ('Left eye','Right eye') and eye:texture=eye
        if label=='Upper body' and not texture:texture=next((t for t in resources if t.label.startswith('Body skin texture')),None)
        add(label,r.path,texture,r)
    if not only_hair and not flags&1 and any(p.label=='Head' for p in pieces):
        for label in ('Left eye','Right eye'):
            if not any(p.label==label for p in pieces):notes.append(f'{label}: no loaded race eye mesh')
    if enabled and coeff is not None:
        notes.append('Eyes: reference eyeball shape retained; placement follows the assembled head.')
        if not head_morphed:notes.append('FaceGen: head unavailable; attachment geometry morphs skipped to keep reference pose consistent.')
    return aligned_pieces(pieces,notes)


def load_comparison(character,outfit=None):
    original,notes=load_pieces(character,outfit,False)
    from ftt.characters.native_facegen import changed
    if not character.hair_choice and not changed(character) and not getattr(character,'texture_only',False) and not getattr(character,'remove_eyebrows',False):return original,original,notes
    edited,more=load_pieces(character,outfit,True)
    return original,edited,list(dict.fromkeys(notes+(["Edited FaceGen: "+n for n in more if n.startswith("Head: ") and ("FaceGen" in n or "EGT" in n)] if changed(character) else [])+more))


def eye_rim(head,side):
    """Find the actual eyelid boundary, including welded UV seams."""
    cache=getattr(head,'_preview_eye_rims',None)
    if cache is None:cache={};head._preview_eye_rims=cache
    if side in cache:return cache[side]
    from collections import Counter,defaultdict
    b=head.bounds;h=b[2][1]-b[2][0];w=b[0][1]-b[0][0];d=b[1][1]-b[1][0];cx=sum(b[0])/2
    if min(h,w,d)<=1e-5:return None
    epsilon=max(h*1e-5,1e-6);keys=[tuple(round(x/epsilon) for x in v) for v in head.vertices];points=dict(zip(keys,head.vertices));edges=Counter()
    for face in head.faces:
        a,c,e=(keys[i] for i in face)
        for u,v in ((a,c),(c,e),(e,a)):
            if u!=v:edges[tuple(sorted((u,v)))]+=1
    graph=defaultdict(set)
    for (a,c),n in edges.items():
        if n==1:graph[a].add(c);graph[c].add(a)
    seen=set();candidates=[]
    for k in graph:
        if k in seen:continue
        stack=[k];loop=[];seen.add(k)
        while stack:
            v=stack.pop();loop.append(v)
            for n in graph[v]-seen:seen.add(n);stack.append(n)
        if not 5<=len(loop)<=250 or any(len(graph[v])!=2 for v in loop):continue
        pts=[points[v] for v in loop];bounds=[(min(v[i] for v in pts),max(v[i] for v in pts)) for i in range(3)];center=tuple(sum(x)/2 for x in bounds)
        x,y,z=center;dx=(x-cx)*side/w;tz=(z-b[2][0])/h;dy=(b[1][1]-y)/d;span=(bounds[0][1]-bounds[0][0])/w
        if .08<dx<.44 and .42<tz<.87 and 0<=dy<.50 and .035<span<.43:
            score=abs(dx-.20)+abs(tz-.68)+dy*.35+abs(span-.18)*.25
            candidates.append((score,center,pts))
    cache[side]=min(candidates,key=lambda v:v[0])[2] if candidates else None
    return cache[side]


def eye_socket(head,side):
    rim=eye_rim(head,side)
    return tuple((min(v[i] for v in rim)+max(v[i] for v in rim))/2 for i in range(3)) if rim else None


def eye_surface_depth(vertices,faces,x,z):
    """Front intersection of the actual eyeball triangles at a lid sample."""
    depths=[]
    for face in faces:
        a,b,c=(vertices[i] for i in face)
        if x<min(a[0],b[0],c[0])-1e-7 or x>max(a[0],b[0],c[0])+1e-7 or z<min(a[2],b[2],c[2])-1e-7 or z>max(a[2],b[2],c[2])+1e-7:continue
        ux,uz=b[0]-a[0],b[2]-a[2];vx,vz=c[0]-a[0],c[2]-a[2];det=ux*vz-uz*vx
        if abs(det)<1e-10:continue
        t=((x-a[0])*vz-(z-a[2])*vx)/det;u=(ux*(z-a[2])-uz*(x-a[0]))/det
        if min(t,u,1-t-u)>=-1e-6:depths.append(a[1]+t*(b[1]-a[1])+u*(c[1]-a[1]))
    return max(depths) if depths else None


def fit_eye_to_rim(vertices,faces,head,side):
    """Rigid preview fit: center on the eyelid and solve depth at its inner rim.

    No sphere-size assumptions, vertex stretching or source mutations. Reject
    uncertain fits, paired meshes and offsets incompatible with eye dimensions.
    """
    from statistics import median
    rim=eye_rim(head,side)
    if not rim or not vertices or not faces:return vertices,None
    b=[(min(v[i] for v in vertices),max(v[i] for v in vertices)) for i in range(3)]
    span=[hi-lo for lo,hi in b];w=head.bounds[0][1]-head.bounds[0][0]
    if min(span)<=1e-5 or span[0]>.55*w:return vertices,None
    center=tuple(sum(v)/2 for v in b);socket=eye_socket(head,side)
    dx=socket[0]-center[0];dz=socket[2]-center[2]
    if abs(dx)>span[0]*.65 or abs(dz)>span[2]*.65:return vertices,None
    shifted=[(x+dx,y,z+dz) for x,y,z in vertices]
    residual=[]
    for x,y,z in rim:
        surface=eye_surface_depth(shifted,faces,x,z)
        if surface is not None:residual.append(y-surface)
    if len(residual)<max(5,len(rim)//2):return vertices,None
    # A tiny clearance at the inner boundary, bounded by the most exposed
    # samples, avoids pushing the eye through the visible lid.
    residual.sort();dy=min(median(residual)+.025*span[1],residual[max(0,len(residual)//5)]+.10*span[1])
    if abs(dy)>span[1]*.75:return vertices,None
    if max(abs(dx),abs(dy),abs(dz))<1e-7:return vertices,(0.,0.,0.)
    return [(x,y+dy,z) for x,y,z in shifted],(dx,dy,dz)


def eye_side(label):
    # Facing +Y, anatomical left is -X.
    return -1 if label=='Left eye' else 1


def eye_fits(bounds,head,side):
    hb=head.bounds;h=hb[2][1]-hb[2][0];w=hb[0][1]-hb[0][0];d=hb[1][1]-hb[1][0]
    if min(h,w,d)<=1e-5:return False
    x,y,z=(sum(v)/2 for v in bounds)
    return (.28*h<=z-hb[2][0]<=.96*h and y>=sum(hb[1])/2
            and y<=hb[1][1]+.15*h and -.04*w<=(x-sum(hb[0])/2)*side<=.60*w
            and max(v[1]-v[0] for v in bounds)<=.70*h)


def placed_attachment(piece,head,notes,force_eye=False):
    from dataclasses import replace
    m=piece.mesh;hb=head.bounds;b=m.bounds;h=hb[2][1]-hb[2][0];w=hb[0][1]-hb[0][0];d=hb[1][1]-hb[1][0]
    if h<=1e-5:return None
    eye=piece.label in ('Left eye','Right eye');side=eye_side(piece.label)
    def fits(bounds):
        center=[sum(v)/2 for v in bounds]
        return (hb[2][0]-h*.12<=center[2]<=hb[2][1]+h*.25
                and all(hb[i][0]-h*.35<=center[i]<=hb[i][1]+h*.35 for i in (0,1))
                and all(bounds[i][1]-bounds[i][0]<=3*max(h,hb[i][1]-hb[i][0]) for i in range(3))
                and (not eye or eye_fits(bounds,head,side)))
    # Prefer actual bind coordinates over any estimated positions. Never write these to a NIF.
    if m.bind_vertices and len(m.bind_vertices)==len(m.vertices) and not force_eye:
        bind=replace(m,vertices=m.bind_vertices,bind_vertices=[])
        if fits(bind.bounds):
            notes.append(f'{piece.label}: using NIF skeleton-root bind coordinates in preview (not full skinning).')
            return replace(piece,mesh=bind,preview_placement=True)
    span=[hi-lo for lo,hi in b]
    if eye and min(w,d)>1e-5 and m.faces and .018*h<=max(span)<=.55*h and span[0]<=.55*w:
        # Use the real eye geometry, preserving its size, orientation and UVs.
        socket=eye_socket(head,side)
        if socket:
            x,y,z=socket;target=(x,y-span[1]*.23,z);method='eyelid opening'
        else:
            # Fallback for closed/split topology; use the actual head cross-section.
            x=sum(hb[0])/2+side*w*.20;z=hb[2][0]+h*.68
            front=[v[1] for v in head.vertices if v[1]>sum(hb[1])/2 and abs(v[0]-x)<w*.12 and abs(v[2]-z)<h*.09]
            y=max(front) if front else hb[1][1]-d*.15
            target=(x,y-span[1]*.20,z);method='estimated reference eye socket'
        delta=[target[i]-sum(b[i])/2 for i in range(3)]
        mm=replace(m,vertices=[tuple(v[i]+delta[i] for i in range(3)) for v in m.vertices],bind_vertices=[])
        notes.append(f'{piece.label}: approximate preview placement using {method}; original mesh unchanged.')
        return replace(piece,mesh=mm,preview_placement=True)
    if (piece.label=='Hair' and m.faces and .05*h<=span[2]<=3*h and max(abs(z) for z in b[2])<=3*h and all(span[i]<=3*max(h,hb[i][1]-hb[i][0]) for i in (0,1))):
        dx,dy=((sum(hb[i])-sum(b[i]))/2 for i in (0,1));dz=hb[2][1]+h*.08-b[2][1]
        mm=replace(m,vertices=[(x+dx,y+dy,z+dz) for x,y,z in m.vertices],bind_vertices=[])
        notes.append('Hair: approximate head-local preview placement; skeletal transform not resolved. Geometry-based alignment available; export uses original asset.')
        return replace(piece,mesh=mm,preview_placement=True,head_local_fallback=True)
    return None


def clear_hair_scalp(piece,head,notes):
    """Surface-aware preview clearance. Never mutate source hair geometry."""
    from dataclasses import replace
    from ftt.characters.hair_fit import fit_hair,preferred_bind,estimate_attachment_offset
    if piece.scalp_checked:return piece
    result=replace(piece,scalp_checked=True,unfitted_mesh=piece.mesh)
    m=piece.mesh
    if preferred_bind(m,head):
        m=replace(m,vertices=m.bind_vertices,bind_vertices=[])
        result=replace(result,mesh=m,preview_placement=True)
        notes.append("Hair: selected better-fitting NIF bind coordinates for preview.")
    out,moved,deep=fit_hair(m,head)
    if deep:notes.append(f'Hair: {deep} deeply embedded vertices left unchanged; exact head/skin assembly required.')
    if moved:
        notes.append(f'Hair: preview scalp conform adjusted {moved} rear/side/crown vertices; original mesh unchanged.')
        result=replace(result,mesh=replace(m,vertices=out,bind_vertices=[]),preview_placement=True)
    if result.head_local_fallback:
        offset=estimate_attachment_offset(result.unfitted_mesh,head)
        result=replace(result,auto_hair_offset=offset)
        notes.append(f"Hair ({getattr(piece.model_resource, 'path', 'unnamed style')}): geometry-derived fallback translation (X/Y/Z % head height): {offset}; rigid Raw default, Auto conform optional.")
    return result


def aligned_pieces(pieces,notes):
    head=next((p for p in pieces if p.label=='Head'),None)
    if not head:return pieces,notes
    low,high=head.mesh.bounds[2];height=high-low
    head_width=head.mesh.bounds[0][1]-head.mesh.bounds[0][0];head_depth=head.mesh.bounds[1][1]-head.mesh.bounds[1][0]
    if height<=1e-4:return pieces,notes
    kept=[];eye_original={}
    for p in pieces:
        eye=p.label in ('Left eye','Right eye')
        attachment=eye or p.label in ('Hair','Ears','Mouth','Lower teeth','Upper teeth','Tongue') or p.label.startswith('Head part')
        b=p.mesh.bounds
        # A duplicated single-eye asset needs its own slot placement; a genuinely
        # paired mesh should not be duplicated over the same two eyes.
        duplicate=eye and any(p.mesh.vertices==q.mesh.vertices for q in eye_original.values()) and not p.preview_placement
        if eye:eye_original[p.label]=p
        if duplicate and b[0][1]-b[0][0]>.55*(head.mesh.bounds[0][1]-head.mesh.bounds[0][0]):
            notes.append(f'{p.label}: shared paired-eye geometry already included.');continue
        eye_outside=eye and ((sum(b[2])/2<low+height*.28 or sum(b[2])/2>low+height*.96) and b[2][1]-b[2][0]<height*.55 or (min(head_width,head_depth)>1e-5 and not eye_fits(b,head.mesh,eye_side(p.label)) and (b[0][1]-b[0][0])<=.55*head_width))
        if attachment and not p.preview_placement and (duplicate or eye_outside or b[2][1]<low-height*.5 or b[2][0]>high+height*.5):
            moved=placed_attachment(p,head.mesh,notes,duplicate)
            if moved:kept.append(moved)
            else:notes.append(f'{p.label}: omitted from assembly; reference geometry is outside the head (skinning not supported). Inspect component separately.')
        else:kept.append(p)
    from dataclasses import replace
    result=[]
    for p in kept:
        if p.label=='Hair':p=clear_hair_scalp(p,head.mesh,notes)
        elif p.label in ('Left eye','Right eye'):
            verts,offset=fit_eye_to_rim(p.mesh.vertices,p.mesh.faces,head.mesh,eye_side(p.label))
            if offset is not None and verts is not p.mesh.vertices:
                p=replace(p,mesh=replace(p.mesh,vertices=verts,bind_vertices=[]),preview_placement=True)
                notes.append(f'{p.label}: eyelid surface fit (X/Y/Z adjustment {offset[0]:.3f}/{offset[1]:.3f}/{offset[2]:.3f}); preview only.')
            elif offset is None and eye_rim(head.mesh,eye_side(p.label)):
                notes.append(f'{p.label}: eyelid surface fit unavailable; retaining safe approximate placement.')
        result.append(p)
    return result,notes


def resolved_pieces(character,pieces,working=False):
    resolved=[]
    for piece in pieces:
        m=piece.mesh
        if working and piece.model_resource:
            replacement=character.private_meshes.get(piece.model_resource) or next((v for r,v in character.shared_meshes.items() if r.path==piece.model_resource.path),None)
            if replacement:
                from dataclasses import replace
                # Imported meshes retain the complete topology for export. Cache a
                # separate character-preview parse so hidden caps cannot return
                # when an edited mesh replaces the original during a slider drag.
                raw,full=replacement
                m=getattr(full,'_intact_character_preview',None)
                if m is None:
                    from meshes import parse_nif
                    try:
                        m=parse_nif(raw,character_preview=True,bind_candidates=False)
                        m.textures={p:full.textures[p] for _,_,p in m.parts if p in full.textures}
                        m.texture_errors=list(full.texture_errors)
                    except ValueError as e:
                        m=replace(full,preview_notes=[*full.preview_notes,f'Edited mesh preview filtering unavailable: {e}'])
                    full._intact_character_preview=m
                paths=list(dict.fromkeys(p for _,_,p in m.parts if p));target=piece.resource.path if piece.resource and piece.resource.path in paths else paths[0] if piece.resource and len(paths)==1 else None
                piece=replace(piece,mesh=m,target=target,preview_placement=False,scalp_checked=False,unfitted_mesh=None,head_local_fallback=False,auto_hair_offset=(0,0,0))
        resolved.append(piece)
    return aligned_pieces(resolved,[])[0] if working else resolved


def preview_eye_gaze(vertices,head,angle):
    """Rotate a single eyeball about its own center; never alter source or UVs.

    Paired-eye meshes and non-eye-sized geometry are deliberately untouched.
    Positive angle moves the forward (+Y) axis toward +X.
    """
    import math
    if not angle or not vertices or head is None:return vertices
    b=[(min(v[i] for v in vertices),max(v[i] for v in vertices)) for i in range(3)]
    w=head.bounds[0][1]-head.bounds[0][0]
    if w<=1e-6 or b[0][1]-b[0][0]>.55*w:return vertices
    x,y=(sum(b[i])/2 for i in (0,1));a=math.radians(max(-45,min(45,angle)));c,t=math.cos(a),math.sin(a)
    return [(x+(u-x)*c+(v-y)*t,y-(u-x)*t+(v-y)*c,z) for u,v,z in vertices]


def outfit_skin_resource(character,path):
    """Resolve an outfit's embedded skin diffuse to the actor's race resource.

    Exact paths win. Vanilla outfits also use the standard sex-specific
    upper-body/hand paths even when a race supplies a different skin path.
    Do not substitute garment textures or guess from an arbitrary material.
    """
    if not path:return None
    path=path.replace('\\','/').lower()
    resources=[r for r in getattr(character,'resources',()) if r.kind=='texture' and r.label.startswith(('Upper body texture','Body skin texture','Left hand texture','Right hand texture'))]
    exact=[r for r in resources if r.path.lower()==path]
    if exact:
        candidates=exact
    else:
        sex='female' if getattr(character,'female',False) else 'male'
        # Match only the authored vanilla skin paths, not armor paths that happen
        # to contain "body" or "skin" in their name.
        root='textures/characters/'+sex+'/'
        if path==root+'upperbody'+sex+'.dds':
            candidates=[r for r in resources if r.label.startswith(('Upper body texture','Body skin texture'))]
        elif path==root+'hand'+sex+'.dds':
            candidates=[r for r in resources if r.label.startswith(('Left hand texture','Right hand texture'))]
        else:return None
    if not candidates:return None
    # Two race slots can point at the same diffuse. Prefer the explicitly
    # edited slot; conflicting different edits cannot be resolved safely.
    replacements=getattr(character,'private_replacements',{})
    edited=[r for r in candidates if r in replacements]
    if edited:
        return edited[0] if all(replacements[r]==replacements[edited[0]] for r in edited) else None
    return candidates[0] if len({r.path for r in candidates})==1 else None


def combine(character,pieces,working=False,head_only=False,hide_hair=False,preview_hair_fit=True,hair_fit_head=None):
    result=Mesh([],[]);result.colors=[];result.alphas=[];result.hair_material_report=[];result.animation_weights=[];result.animation_bindings=[];result.outfit_inspection_ranges=[];result.outfit_reference_vertices=[];result.outfit_correction_ranges=[];result.paint_head_ranges=[];result.mapped_texture_resources=set();head=[];notes=[];budget=0;normal_budget=0
    from ftt.characters.hair_studio import color,flags
    resolved=resolved_pieces(character,pieces,working)
    frames=shape_frames(resolved,*shape_settings(character),getattr(character,'sculpt_strokes',[])) if working and (any(getattr(character,'shape_values',{}).values()) or active(character)) else None
    from ftt.characters.hair_preview_fit import settings_for,transform,DEFAULT as DEFAULT_FIT
    head_mesh=next((p.mesh for p in resolved if p.label=='Head'),hair_fit_head)
    eye_head=head_mesh
    if frames and head_mesh is not None:
        from dataclasses import replace
        hp=next((p for p in resolved if p.label=='Head'),None)
        if hp:eye_head=replace(head_mesh,vertices=piece_vertices(hp,character.shape_values,frames))
    from ftt.characters.outfit_inspection import skin_path
    known_skin={r.path.lower() for r in getattr(character,'resources',[]) if r.kind=='texture' and r.label.startswith(('Head','Upper body','Left hand','Right hand','Body skin','Ears'))}
    for piece in resolved:
        m=piece.mesh
        fit=DEFAULT_FIT
        if preview_hair_fit and piece.label=='Hair' and piece.model_resource:
            fit=settings_for(character,piece.model_resource.path,piece)
            if fit[0]=='Raw' and piece.unfitted_mesh is not None:
                from dataclasses import replace
                m=piece.unfitted_mesh;piece=replace(piece,mesh=m)
        if working and piece.model_resource and (piece.model_resource in character.private_meshes or any(r.path==piece.model_resource.path for r in character.shared_meshes)):
            notes.extend(f'{piece.label}: {note}' for note in m.preview_notes)
        is_head=piece.label not in ('Upper body','Left hand','Right hand') and not piece.label.startswith('Inventory outfit:')
        if head_only and not is_head:
            if not piece.preview_placement:result.animation_bindings.extend(m.skin_bindings)
            continue
        if head_only and hide_hair and (piece.label=='Hair' or piece.label.startswith('Head part')):continue
        if len(result.vertices)+len(m.vertices)>500000 or len(result.faces)+len(m.faces)>1000000:
            notes.append('Combined mesh budget exceeded: '+piece.label);continue
        v=len(result.vertices);f=len(result.faces);verts=piece_vertices(piece,character.shape_values,frames) if frames else m.vertices
        if piece.outfit_path:
            result.outfit_correction_ranges.append((piece.outfit_path,v,len(m.vertices)))
        if working and piece.outfit_path:
            from ftt.characters.outfit_correction import field_for,deform
            cx=sum(m.bounds[0])/2
            verts=deform(field_for(character,piece.outfit_path,cx),m.vertices,verts)
        result.outfit_reference_vertices.extend(m.vertices)
        if piece.label=='Head':result.preview_head_range=(v,len(verts))
        if piece.label=='Hair' and preview_hair_fit:verts=transform(verts,head_mesh,fit)
        if piece.label in ('Left eye','Right eye'):
            if frames and head_mesh is not None:
                verts,_=fit_eye_to_rim(verts,m.faces,eye_head,eye_side(piece.label))
            verts=preview_eye_gaze(verts,head_mesh,getattr(character,'preview_gaze',0))
        result.vertices.extend(verts);result.faces.extend(tuple(v+j for j in face) for face in m.faces);result.uvs.extend(m.uvs if len(m.uvs)==len(m.vertices) else [(0.,0.)]*len(m.vertices))
        # Head-local attachments are already aligned in preview space; move them
        # with the skull rather than applying mismatched original local weights.
        rows=m.skin_weights if len(m.skin_weights)==len(verts) else [()]*len(verts)
        if is_head:
            rows=[(('bip01 head',1.),) if piece.preview_placement or not row else row for row in rows]
        result.animation_weights.extend(rows)
        # Body/outfit reference binds calibrate a common skeleton coordinate frame.
        # Preview-repositioned hair and face attachments must not vote on it.
        if not is_head and not piece.preview_placement:
            result.animation_bindings.extend(m.skin_bindings)
        tint=(.9,.9,.9)
        if piece.label=='Hair' and piece.model_resource and hasattr(character,'hair_color'):
            rgb=color(character,working);hair_flags=flags(character,piece.model_resource.row)
            if rgb is not None and hair_flags is not None and not hair_flags&8:tint=tuple(x/255 for x in rgb)
        result.colors.extend([tint]*len(m.vertices));result.alphas.extend([1.]*len(m.vertices))
        if is_head:head.extend(m.vertices)
        for start,count,path in m.parts or [(0,len(m.faces),None)]:
            if piece.label.startswith('Inventory outfit:'):
                result.outfit_inspection_ranges.append((piece.label,'skin' if skin_path(path,known_skin) else 'garment',f+start,count))
            elif piece.label in ('Head','Ears','Upper body','Left hand','Right hand'):
                result.outfit_inspection_ranges.append((piece.label,'skin',f+start,count))
            # Only known skin components, not hair, eyes, teeth or armor.
            if path and piece.label in ('Head','Ears','Upper body','Left hand','Right hand'):
                if piece.target==path and piece.resource or path.startswith('textures/characters/') and not any(t in path for t in ('hair','eye','teeth','mouth','tongue')):
                    result.material_skin_ranges.add(f+start)
            raw=m.textures.get(path)
            resource=piece.resource if path and piece.target==path and piece.resource else None
            if piece.outfit_path or piece.label.startswith('Inventory outfit:'):
                resource=outfit_skin_resource(character,path)
                if resource:result.material_skin_ranges.add(f+start)
            if resource:
                if resource==piece.resource:raw=piece.original or raw
                if working:
                    raw=character.replacements.get(resource,character.private_replacements.get(resource,character.shared_replacements.get(resource.path,raw)))
                if raw:result.mapped_texture_resources.add(resource)
            if working and path in character.shared_replacements and not (resource and (resource in character.replacements or resource in character.private_replacements)):
                raw=character.shared_replacements[path]
            if raw:
                # Renderer caches by path; content-addressed keys prevent edited texture
                # from overwriting the original or showing a stale prior replacement.
                key='character_preview/'+hashlib.sha256(raw).hexdigest()+'.dds'
                if key in result.textures:path=key
                elif budget+len(raw)<=256*1024*1024:
                    result.textures[key]=raw;budget+=len(raw);path=key
                else:notes.append('Preview texture memory budget exceeded');path=None
            else:path=None
            if piece.label=='Hair':
                from ftt.characters.hair_material import policy
                mode,blend,profile,vertex,inferred=policy(m,start,raw if path else None,path)
                result.alpha_modes[f+start]=mode
                if blend is not None:result.blend_ranges[f+start]=blend
                if vertex:
                    for i in {i for face in m.faces[start:start+count] for i in face}:
                        result.alphas[v+i]=m.vertex_alpha[i]
                result.hair_material_report.append(f'{count} tris | {piece.resource.path if piece.resource and piece.target==next((p for a,b,p in m.parts if a==start),None) else next((p for a,b,p in m.parts if a==start),None)} | DDS alpha {profile} | vertex alpha {vertex} | test {mode} | blend {blend is not None}'+(' | inferred hair transparency' if inferred else ''))
            else:
                result.alpha_modes[f+start]=m.alpha_modes.get(start)
                if start in m.blend_ranges:result.blend_ranges[f+start]=m.blend_ranges[start]
            normal=m.normal_paths.get(start)
            if normal and piece.label!='Hair':
                normal_raw=m.normal_textures.get(normal)
                if working:normal_raw=character.shared_replacements.get(normal,normal_raw)
                if normal_raw:
                    key='character_normal/'+hashlib.sha256(normal_raw).hexdigest()+'.dds'
                    if key in result.normal_textures or normal_budget+len(normal_raw)<=64*1024*1024:
                        if key not in result.normal_textures:
                            result.normal_textures[key]=normal_raw;normal_budget+=len(normal_raw)
                        result.normal_paths[f+start]=key
            result.parts.append((f+start,count,path))
            if piece.label=='Head' and piece.resource and piece.target==next((p for a,b,p in m.parts if a==start),None) and path and len(m.uvs)==len(m.vertices):
                result.paint_head_ranges.append((f+start,count,path,piece.resource))
    return (result if result.faces else None),head,notes
