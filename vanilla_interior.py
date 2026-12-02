"""Read-only FalloutNV interior scene loader and door placement math."""
import math,mmap
from core import U,HEADER,Rec,BASE_TYPES,fid,fields,record,P,COMP

MOVABLE_TYPES={"STAT","SCOL","MSTT","FURN","CONT"}


def load_scene(master,cell_id,records=None,source=None,land=None,scenery=False):
    """Read only the selected interior's block/subblock/child groups.

    The scene is not a project interior and original references are never exported.
    Positions are original game coordinates, including negative coordinates.
    """
    cell=source or master.interiors.get(cell_id)
    if cell is None:raise ValueError('Select a loaded original-game location.')
    if hasattr(master,'location_sources'):
        from location_sources import load
        return load(master,cell_id,records,land,scenery=scenery)
    if cell_id>>24:raise ValueError('Load the DLC source first.')
    refs=[];skipped=0
    target=cell.path
    with master.path.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as buf:
        def visit(start,end,path):
            nonlocal skipped
            i=start
            while i<end:
                if i+24>end:raise ValueError('Truncated interior group')
                tag,n=U('<4sI',buf,i)
                if tag==b'GRUP':
                    if n<24 or i+n>end:raise ValueError('Invalid interior group')
                    label,kind=U('<4si',buf,i+8);p=path+((kind,label),)
                    if (len(p)<=len(target) and p==target[:len(p)]) or (path==target and kind==6 and label==fid(cell_id)) or (len(path)>len(target) and kind in (8,9,10) and label==fid(cell_id)):
                        visit(i+24,i+n,p)
                    i+=n;continue
                if i+24+n>end:raise ValueError('Truncated interior record')
                if tag==b'LAND' and land is not None and len(path)>len(target):
                    _,_,flags,form,_,version,_=HEADER.unpack_from(buf,i)
                    if not flags&0x20:land.append(Rec('LAND',form,flags,version,bytes(buf[i+24:i+24+n]),path))
                if tag==b'REFR' and len(path)>len(target):
                    _,_,flags,form,_,version,_=HEADER.unpack_from(buf,i)
                    if not flags&0x20:
                        r=Rec('REFR',form,flags,version,bytes(buf[i+24:i+24+n]),path)
                        d=r.fields();base=U('<I',d['NAME'])[0] if len(d.get('NAME',b''))>=4 else 0;e=master.entries.get(base)
                        if e and e.typ in BASE_TYPES and len(d.get('DATA',b''))>=24:
                            x,y,z,rx,ry,rz=U('<6f',d['DATA']);scale=U('<f',d['XSCL'])[0] if len(d.get('XSCL',b''))>=4 else 1.
                            if all(map(math.isfinite,(x,y,z,rx,ry,rz,scale))) and scale>0:
                                if records is not None:records[form]=r
                                refs.append(dict(ref=form,base=base,movable=bool(not form>>24 and e.typ in MOVABLE_TYPES and not flags&0x800 and "XTEL" not in d and "XESP" not in d and path[-1][0] in (8,9)),x=x,y=y,offset=z,angle_x=math.degrees(rx),angle_y=math.degrees(ry),angle=math.degrees(rz),scale=scale,disabled=bool(flags&0x800)));i+=24+n;continue
                        skipped+=1
                i+=24+n
        visit(0,len(buf),())
    return refs,skipped


def plane_position(camera,sx,sy,z):
    o,d=camera.ray(sx,sy)
    if not math.isfinite(z) or abs(d[2])<1e-9:raise ValueError('Invalid placement plane')
    t=(z-o[2])/d[2];return o[0]+t*d[0],o[1]+t*d[1],z


def surface_position(camera,sx,sy,geometry,cut_z=math.inf,horizontal=True,return_depth=False):
    """Nearest visible horizontal-ish surface of loaded meshes, not collision."""
    best=None
    for mesh,vertices in geometry:
        projected=[camera.project(*v) for v in vertices]
        for a,b,c in mesh.faces:
            p,q,r=projected[a],projected[b],projected[c]
            if not min(p[0],q[0],r[0])<=sx<=max(p[0],q[0],r[0]) or not min(p[1],q[1],r[1])<=sy<=max(p[1],q[1],r[1]):continue
            va,vb,vc=vertices[a],vertices[b],vertices[c];u=[vb[i]-va[i] for i in range(3)];v=[vc[i]-va[i] for i in range(3)];normal=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]);length=math.sqrt(sum(n*n for n in normal))
            if not length or (horizontal and abs(normal[2])/length<.65):continue
            den=(q[1]-r[1])*(p[0]-r[0])+(r[0]-q[0])*(p[1]-r[1])
            if abs(den)<1e-9:continue
            f=((q[1]-r[1])*(sx-r[0])+(r[0]-q[0])*(sy-r[1]))/den;g=((r[1]-p[1])*(sx-r[0])+(p[0]-r[0])*(sy-r[1]))/den;h=1-f-g
            if min(f,g,h)<-1e-6:continue
            depth=f*p[2]+g*q[2]+h*r[2]
            pos=tuple(f*va[i]+g*vb[i]+h*vc[i] for i in range(3))
            if pos[2]>cut_z+1e-5:continue
            if best is None or depth<best[0]:best=(depth,pos)
    return best if return_depth else best[1] if best else None


def clip_triangles(vertices,faces,cut_z):
    """Clip each triangle against a world-space horizontal plane (software fallback)."""
    out=[]
    for face in faces:
        poly=[vertices[i] for i in face];clipped=[]
        for a,b in zip(poly,poly[1:]+poly[:1]):
            ia,ib=a[2]<=cut_z,b[2]<=cut_z
            if ia:clipped.append(a)
            if ia!=ib:
                t=(cut_z-a[2])/(b[2]-a[2]);clipped.append(tuple(a[i]+t*(b[i]-a[i]) for i in range(3)))
        for i in range(1,len(clipped)-1):out.append((clipped[0],clipped[i],clipped[i+1]))
    return out


def moved_records(master,route):
    """Build transform-only overrides, preserving all other subrecords and original groups."""
    edits=route.get('moves',{})
    if not edits:return []
    if route.get('kind','interior')!='interior':raise ValueError('Object moves require an original interior')
    original={};refs,_=load_scene(master,int(route['cell']),original);allowed={str(o['ref']):o for o in refs if o['movable']}
    result=[]
    for key,values in edits.items():
        if key not in allowed:raise ValueError('Original reference is missing or cannot be moved: '+str(key))
        r=original[int(key)];old=r.fields()['DATA'];x,y,z,rx,ry,rz=U('<6f',old)
        data=P('<6f',float(values['x']),float(values['y']),float(values['offset']),rx,ry,math.radians(float(values['angle'])))
        parts=[(k,data+v[24:] if k=='DATA' else v) for k,v in fields(r.data())]
        result.append((r.path[-1][0],record('REFR',r.id,parts,r.flags&~COMP,r.version)))
    return result


def load_mojave_scene(master,coords,records=None,scenery=False,landscape=None):
    """One original exterior cell, plus persistent scenery within its bounds."""
    from core import decode_height
    from meshes import Mesh
    source=master.mojave_cells.get(coords)
    if source is None:raise ValueError('Select an existing Mojave cell')
    lands=[];refs,skipped=load_scene(master,source.id,records=records,source=source,land=lands,scenery=scenery)
    cx,cy=coords;ox,oy=cx*4096,cy*4096
    if master.mojave_persistent:
        per,extra=load_scene(master,master.mojave_persistent.id,source=master.mojave_persistent)
        refs.extend(dict(o,movable=False) for o in per if ox<=o['x']<ox+4096 and oy<=o['y']<oy+4096)
    if not scenery:
        for o in refs:o['movable']=False
    if len(lands)!=1 or len(lands[0].fields().get('VHGT',b''))<1093:raise ValueError('Selected Mojave cell has no supported LAND height data')
    land_parts=list(fields(lands[0].data()))
    if landscape:
        from original_landscape import edit_parts
        land_parts=edit_parts(lands[0],landscape,master)
    heights=decode_height(dict(land_parts)['VHGT']);vertices=[(x*128,y*128,8*heights[y][x]) for y in range(33) for x in range(33)];faces=[]
    for y in range(32):
        for x in range(32):
            a=y*33+x;faces.extend(((a,a+1,a+34),(a,a+34,a+33)))
    # Four base material regions, with the original shared height grid.
    from landscape import swatch
    from location_sources import canonical
    mats={}
    for tag,b in land_parts:
        if tag=='BTXT' and len(b)>=5 and b[4]<4:
            tex=U('<I',b)[0];ctx=getattr(lands[0],'preview_context',None)
            mats[b[4]]=canonical(tex,ctx) if ctx else tex
    # Group triangles by quadrant so the existing renderer can apply per-range diffuse maps.
    faces=[];parts=[];tex_ids={}
    for q in range(4):
        first=len(faces);x0=q%2*16;y0=q//2*16
        for y in range(y0,y0+16):
            for x in range(x0,x0+16):
                a=y*33+x;faces.extend(((a,a+1,a+34),(a,a+34,a+33)))
        tex=mats.get(q) or getattr(master,'terrain_texture',0);path=getattr(master,'landscape_paths',{}).get(tex);parts.append((first,len(faces)-first,path));tex_ids[q]=tex
    terrain=Mesh(vertices,faces,uvs=[(x/256,y/256) for x,y,_ in vertices],parts=parts)
    terrain.original_materials={path:tex_ids[q] for q,(_,_,path) in enumerate(parts) if path}
    terrain.colors=[tuple(v/255 for v in swatch(tex_ids[min(3,(y>=2048)*2+(x>=2048))],getattr(master,'entries',{}).get(tex_ids[min(3,(y>=2048)*2+(x>=2048))]))) for x,y,_ in vertices]
    return refs,skipped,terrain,dict(ref=-999,base=-999,movable=False,disabled=False,x=ox,y=oy,offset=0,angle=0,scale=1.)
