"""Exterior door-landing inspection and opt-in, experimental FNV door metadata.
No NAVI/NVGD generation. Only explicitly enabled writer-owned NAVMs are modified.
References: https://tes5edit.github.io/fopdoc/FalloutNV/Records/NAVM.html
https://github.com/TES5Edit/TES5Edit/blob/dev-4.1.6/Core/wbDefinitionsFNV.pas (XNDP).
"""
import math, struct
from collections import defaultdict
from dataclasses import dataclass

MAX_HEIGHT_ERROR=64.0
DOOR_FLAG=0x400

@dataclass(frozen=True)
class Landing:
    door:int
    label:str
    position:tuple
    cell:tuple
    triangle:int|None
    status:str


def triangle_at(vertices,triangles,position,max_height=MAX_HEIGHT_ERROR):
    """Deterministic containment and interpolated height; no nearest-face guessing."""
    x,y,z=position[:3]; matches=[]; xy_match=False
    for i,(ia,ib,ic) in enumerate(triangles):
        a,b,c=(vertices[j] for j in (ia,ib,ic))
        den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
        if abs(den)<1e-9:continue
        u=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/den
        v=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/den
        w=1-u-v
        if min(u,v,w)<-1e-7:continue
        xy_match=True; error=abs(z-(u*a[2]+v*b[2]+w*c[2]))
        if error<=max_height:matches.append((error,i))
    if matches:return min(matches)[1],'Linked triangle'
    return None,'Height mismatch' if xy_match else 'No walkable triangle'


def endpoints(world):
    """Incoming landings on exterior doors, in the same coordinates used for XTEL."""
    from ftt.travel.door_network import ref_id,link_landing
    from world_gates import gates,gate_ids,gate_view
    from ftt.travel.arrival import landing
    from interiors import exterior_id
    from ftt.travel.landing_visual import transform
    for link in world.door_links:
        for side in ('a','b'):
            k=tuple(link[side])
            if k[0]==-1:yield ref_id(k),link.get('label') or f'Door {k[1]}',link_landing(world,k,link,side)[:3]
    for link in world.cross_links:
        for side in ('a','b'):
            slot,c,obj=link[side]
            if slot==world.world_slot and c==-1:yield ref_id((c,obj)),link.get('label') or f'Cross-location door {obj}',link_landing(world,(c,obj),link,side)[:3]
    for slot,q,a in gates(world):
        yield gate_ids(slot)[1],f'World entrance {slot+1}',landing(gate_view(world,q,a))[:3]
    for c in world.interiors:
        for o in c['objects']:
            l=o.get('link')
            if l:
                x,y=l['x'],l['y'];d=l['distance']
                yield exterior_id(c,o),c['name']+' entrance',transform(x,y,world.height(x,y)+l['offset'],l['angle'],-d if l.get('reverse_outside') else d,l.get('turn_outside',0))[:3]


def inspect(world,cancel=lambda:False):
    from ftt.navigation.navigation import build_meshes
    meshes=build_meshes(world,cancel);out=[]
    for door,label,pos in endpoints(world):
        if cancel():raise InterruptedError('Door inspection canceled')
        cell=tuple(math.floor(p/4096) for p in pos[:2]);m=meshes.get(cell)
        tri,status=triangle_at(m['vertices'],m['triangles'],pos) if m else (None,'No walkable mesh in arrival cell')
        out.append(Landing(door,label,pos,cell,tri,status))
    return out


def annotate(blob,world_ids,interior_cells=None,*,only_doors=None):
    """Annotate enabled generated cells using reciprocal XTEL arrival positions.

    interior_cells maps canonical, already relocated CELL IDs to saved drafts.
    A blocked nearest draft surface must not fall through to another floor.
    Existing exterior-only settings retain their behavior.
    """
    from core import walk,fields,record,P,U,COMP
    from multiworld_export import parse,encode,Group
    from ftt.navigation.interior_navigation import unpack_draft,height
    from ftt.navigation.interior_nav_doors import HEIGHT_TOLERANCE
    interior_cells=interior_cells or {}
    if not world_ids and not interior_cells:return blob,[]
    recs=list(walk(blob));by={r.id:r for r in recs};meshes={};patches={};links=defaultdict(list);issues=[]
    def owner(r):return next((U('<I',label)[0] for kind,label in r.path if kind==1),None)
    def cell_owner(r):return next((U('<I',label)[0] for kind,label in reversed(r.path) if kind==6),None)
    drafts={cid:unpack_draft(c['navigation']) for cid,c in interior_cells.items()}
    for r in recs:
        if r.typ!='NAVM':continue
        f=r.fields();cid=U('<I',f['DATA'])[0];wid=owner(r)
        if wid in world_ids:
            xy=U('<ii',by[cid].fields()['XCLC']);key=('world',wid,xy)
        elif wid is None and cid in interior_cells:key=('interior',cid)
        else:continue
        v=list(struct.iter_unpack('<3f',f['NVVX']));t=list(struct.iter_unpack('<6hI',f['NVTR']))
        if key in meshes:raise ValueError('Ambiguous generated navigation cell')
        meshes[key]=(r,v,t)
    for r in recs:
        if r.typ!='REFR' or (only_doors is not None and r.id not in only_doors):continue
        wid=owner(r);cid=cell_owner(r);inside=wid is None and cid in interior_cells
        if not inside and wid not in world_ids:continue
        f=r.fields();xtel=f.get('XTEL')
        if not xtel:continue
        other=by.get(U('<I',xtel)[0]);back=other.fields().get('XTEL') if other and other.typ=='REFR' else None
        if not back or U('<I',back)[0]!=r.id:
            issues.append(f'{r.id:08X}: missing reciprocal teleport');continue
        pos=U('<3f',back,4);xy=tuple(math.floor(p/4096) for p in pos[:2]);key=('interior',cid) if inside else ('world',wid,xy);m=meshes.get(key)
        if inside:
            candidates=[]
            for i,face in enumerate(drafts[cid]['faces']):
                h=height(face[:3],*pos[:2])
                if h is not None and abs(h-pos[2])<=HEIGHT_TOLERANCE:candidates.append((abs(h-pos[2]),not bool(face[3]),i))
            if candidates and min(candidates)[1]:
                issues.append(f'{r.id:08X}: Blocked interior landing in {interior_cells[cid]["name"]}');continue
        tri,status=triangle_at(m[1],[t[:3] for t in m[2]],pos,HEIGHT_TOLERANCE if inside else MAX_HEIGHT_ERROR) if m else (None,'No walkable mesh in arrival cell')
        if tri is None:
            issues.append(f'{r.id:08X}: {status} in '+(interior_cells[cid]['name'] if inside else f'{xy[0]}, {xy[1]}'));continue
        if 'XNDP' in f:raise ValueError('Generated door already contains navigation metadata')
        nav=m[0].id;links[nav].append((r.id,tri));parts=list(fields(r.data()));idx=next(i for i,(k,_) in enumerate(parts) if k=='DATA');parts.insert(idx,('XNDP',P('<IhH',nav,tri,0)));patches[r.id]=record(r.typ,r.id,parts,r.flags&~COMP,r.version)
    for nav,entries in links.items():
        r=by[nav];f=r.fields();entries=list(struct.iter_unpack('<IHH',f.get('NVDP',b'')))+[(door,tri,0) for door,tri in entries];counts=list(U('<6I',f['DATA']));counts[5]=len(entries);selected={t for _,t,_ in entries};tris=list(struct.iter_unpack('<6hI',f['NVTR']));parts=[]
        for k,b in fields(r.data()):
            if k=='NVDP':continue
            if k=='DATA':b=P('<6I',*counts)
            if k=='NVTR':b=b''.join(P('<6hI',*t[:6],t[6]|(DOOR_FLAG if i in selected else 0)) for i,t in enumerate(tris))
            parts.append((k,b))
            if k=='NVTR':parts.append(('NVDP',b''.join(P('<IHH',door,tri,0) for door,tri,_ in sorted(entries))))
        patches[nav]=record(r.typ,r.id,parts,r.flags&~COMP,r.version)
    if not patches:return blob,issues
    nodes=parse(blob)
    def apply(ns):
        for i,n in enumerate(ns):
            if isinstance(n,Group):apply(n.children)
            else:ns[i]=patches.get(U('<I',n,12)[0],n)
    apply(nodes);result=b''.join(map(encode,nodes));verify(result);return result,issues


def verify(blob):
    """Check reciprocal NVDP/XNDP and exact flag/count consistency after remapping."""
    from core import walk,U
    recs={r.id:r for r in walk(blob)};expected={};annotated=set()
    for r in recs.values():
        if r.typ!='NAVM':continue
        f=r.fields();data=f.get('NVDP')
        if data is None:continue
        annotated.add(r.id)
        entries=list(struct.iter_unpack('<IHH',data));triangles=list(struct.iter_unpack('<6hI',f['NVTR']));flags={i for i,t in enumerate(triangles) if t[6]&DOOR_FLAG}
        if U('<6I',f['DATA'])[5]!=len(entries) or flags!={t for _,t,_ in entries}:raise ValueError('Navigation door count/flag mismatch')
        for door,tri,pad in entries:
            if door in expected or tri>=len(triangles) or pad:raise ValueError('Invalid navigation door entry')
            expected[door]=(r.id,tri,0)
    for r in recs.values():
        if r.typ=='REFR' and 'XNDP' in r.fields():
            value=U('<IhH',r.fields()['XNDP'])
            if r.id in expected or value[0] in annotated:
                if value!=expected.pop(r.id,None):raise ValueError('Invalid navigation door link')
                nav=recs[value[0]];cell=U('<I',nav.fields()['DATA'])[0]
                world=next((label for kind,label in nav.path if kind==1),None)
                door_world=next((label for kind,label in r.path if kind==1),None)
                if world!=door_world:raise ValueError('Navigation door is assigned to the wrong worldspace')
                if world is None and not any(kind==6 and U('<I',label)[0]==cell for kind,label in r.path):raise ValueError('Interior navigation door is assigned to the wrong cell')
                target=recs.get(U('<I',r.fields()['XTEL'])[0]) if 'XTEL' in r.fields() else None
                back=target.fields().get('XTEL') if target and target.typ=='REFR' else None
                if not back or U('<I',back)[0]!=r.id:raise ValueError('Navigation door lacks reciprocal teleport')
                from ftt.navigation.interior_nav_doors import HEIGHT_TOLERANCE
                nf=nav.fields();v=list(struct.iter_unpack('<3f',nf['NVVX']));ts=list(struct.iter_unpack('<6hI',nf['NVTR']));pos=U('<3f',back,4)
                if world is not None:
                    owner_cell=recs.get(cell);xy=owner_cell.fields().get('XCLC',b'') if owner_cell else b''
                    if len(xy)<8 or U('<ii',xy)!=tuple(math.floor(p/4096) for p in pos[:2]):raise ValueError('Exterior navigation door is assigned to the wrong arrival cell')
                actual,_=triangle_at(v,[t[:3] for t in ts],pos,HEIGHT_TOLERANCE if world is None else MAX_HEIGHT_ERROR)
                if actual!=value[1]:raise ValueError('Navigation door triangle does not contain its arrival')
    if expected:raise ValueError('Missing navigation door reference')
