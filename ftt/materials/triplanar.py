"""Bake object-space scalar/color material projection to the game's original UV atlas.
No shader, NIF, or native material format changes. Normal projection is deliberately
excluded until per-face tangent-space conversion is verified against NVForever.
"""
import math
import numpy as np
from PIL import Image, ImageChops
from ftt.characters.face_paint import bary, inside
from ftt.materials.material_brush import ROLES
from ftt.materials.mesh_uv_diagnostics import preview_normals


def periodic_sample(src,uv):
    h,w=src.shape[:2];xy=uv*np.array((w,h))-.5
    ij=np.floor(xy).astype(np.int64);f=xy-ij;x,y=ij.T;u,v=f.T
    u=u[:,None];v=v[:,None]
    return ((1-v)*((1-u)*src[y%h,x%w]+u*src[y%h,(x+1)%w])+
            v*((1-u)*src[(y+1)%h,x%w]+u*src[(y+1)%h,(x+1)%w]))


def raster_tiles(uv,size,wrap):
    w,h=size;lo=np.floor(uv.min(axis=0));hi=np.ceil(uv.max(axis=0))
    if not np.isfinite(uv).all() or np.abs(uv).max()>10000:raise ValueError('Invalid or extreme UV coordinates.')
    if wrap and np.prod(hi-lo)>256:raise ValueError('Too many repeated UV tiles for safe projection.')
    offsets=((x,y) for y in range(int(lo[1]),int(hi[1])) for x in range(int(lo[0]),int(hi[0]))) if wrap else [(0,0)]
    for ox,oy in offsets:
        q=(uv-(ox,oy))*(w,h);a,b=np.floor(np.clip(q.min(axis=0),0,(w,h))).astype(int);c,d=np.ceil(np.clip(q.max(axis=0),0,(w,h))).astype(int)
        for row in range(b,d,64):
            end=min(d,row+64);yy,xx=np.ogrid[row:end,a:c];bc=bary(q,xx+.5,yy+.5)
            if bc is not None:
                valid=inside(bc);iy,ix=np.nonzero(valid)
                if len(iy):yield iy+row,ix+a,np.column_stack([v[iy,ix] for v in bc])


def extend_gutters(images,occupied,radius=4):
    # Copy actual projected values into empty gutters, matching the automatic
    # material coverage padding at Apply. Never overwrite an occupied texel.
    valid=occupied.copy()
    for _ in range(radius):
        previous=valid.copy()
        for axis in (0,1):
            for shift in (-1,1):
                new=~valid & np.roll(previous,shift,axis)
                if not new.any():continue
                y,x=np.nonzero(new);sy=(y-shift)%valid.shape[0] if axis==0 else y;sx=(x-shift)%valid.shape[1] if axis==1 else x
                for im in images.values():im[y,x]=im[sy,sx]
                valid[y,x]=True


def project(mesh,ids,maps,channels,size,scale=1.,rotation=0.,selection=None,progress=None):
    """Return baked maps, coverage, counts. Refuse shared UV pixels in the work area.
    Texture positions use the exact first UV set and the existing repeat convention.
    """
    w,h=map(int,size)
    if max(w,h)>4096 or min(w,h)<4 or w%4 or h%4:raise ValueError('3D projection currently requires a 4–4096 pixel target, divisible by four. Existing textures are not resized.')
    if not math.isfinite(scale) or not .25<=scale<=32 or not math.isfinite(rotation) or not -180<=rotation<=180:raise ValueError('Projection scale must be 0.25–32; rotation −180–180 degrees.')
    roles={ROLES[c] for c in channels if c in ROLES and c!='Normal'}&maps.keys()
    if not roles:raise ValueError('Enable Base Color, Roughness, Metallic, Ambient Occlusion or Height. 3D normal-map projection is not supported yet.')
    src={r:np.asarray(maps[r].convert('RGBA')) for r in roles};out={r:np.zeros((h,w,4),np.uint8) for r in roles}
    # 0 unoccupied, 1 boundary, 2 interior, 3 conflicting interior.
    owners=np.zeros((h,w),np.uint8)
    p=np.asarray(mesh.vertices,dtype=np.float64);f=np.asarray(mesh.faces,dtype=int);uv=np.asarray(mesh.uvs,dtype=np.float64);ids=sorted(set(ids))
    if not ids:raise ValueError('No paintable faces use this texture.')
    verts=p[np.unique(f[ids])];extent=np.ptp(verts,axis=0).max()
    if not np.isfinite(verts).all() or extent<1e-9:raise ValueError('No usable model geometry.')
    p=(p-verts.min(axis=0))/extent;normals=preview_normals(mesh);a=math.radians(rotation);c,s=math.cos(a),math.sin(a)
    skipped=0
    for i,idx in enumerate(ids):
        if progress and i%128==0:progress(f'Projecting material • {i:,} / {len(ids):,} faces')
        tri=f[idx];t=uv[tri];pts=p[tri]
        if not np.isfinite(t).all():raise ValueError('The model contains invalid UV coordinates.')
        gn=np.cross(pts[1]-pts[0],pts[2]-pts[0]);length=np.linalg.norm(gn)
        d=t[1]-t[0];e=t[2]-t[0]
        if length<1e-12 or abs(d[0]*e[1]-d[1]*e[0])<1e-12:skipped+=1;continue
        for y,x,bc in raster_tiles(t,(w,h),bool(getattr(mesh,'paint_repeat_uv',False))):
            strict=(bc>1e-6).all(axis=1);old=owners[y,x];conflict=strict&(old>=2)
            owners[y[conflict],x[conflict]]=3
            take=(old==0)|((old==1)&strict)
            if not take.any():continue
            y,x,bc,strict=y[take],x[take],bc[take],strict[take];owners[y,x]=np.where(strict,2,1)
            pos=bc@pts;n=bc@normals[tri];bad=np.linalg.norm(n,axis=1)<1e-8;n[bad]=gn/length
            weights=np.abs(n)**4;weights/=np.maximum(weights.sum(axis=1,keepdims=True),1e-20)
            coords=[pos[:,[1,2]]*np.array((1,-1)),pos[:,[0,2]]*np.array((1,-1)),pos[:,[0,1]]]
            coords=[(q@np.array(((c,-s),(s,c))))*scale for q in coords]
            for role,pixels in src.items():
                values=sum(periodic_sample(pixels,q)*weights[:,axis,None] for axis,q in enumerate(coords))
                out[role][y,x]=np.rint(np.clip(values,0,255)).astype(np.uint8)
    coverage=Image.fromarray((owners>0).astype(np.uint8)*255,'L')
    if selection is not None:coverage=ImageChops.multiply(coverage,selection.mask((w,h)))
    conflict_count=int(np.count_nonzero((owners==3)&(np.asarray(coverage)>0)))
    if conflict_count:raise ValueError(f'{conflict_count:,} shared UV pixels in the work area. These faces use the same game texels; choose a non-overlapping area or use ordinary UV painting. Nothing was changed.')
    if not coverage.getbbox():raise ValueError('No projected pixels in the selected work area.')
    if progress:progress('Preparing projected texture gutters…')
    extend_gutters(out,owners>0)
    return {r:Image.fromarray(im,'RGBA') for r,im in out.items()},coverage,{'degenerate':skipped,'pixels':int(np.count_nonzero(np.asarray(coverage)))}


def stamp_entry(images):
    import asset_materials as am
    from ftt.materials.pbr_materials import encode,validate_entry,stem
    from ftt.materials.texture_import import encode_dds
    entry={'diffuse':'textures/ftt_sampled_materials/projected.dds','maps':{},'scalars':{}}
    for role,image in images.items():
        if role=='albedo':entry['albedo']=am.encoded(encode_dds(image))
        else:entry['maps'][role]=am.encoded(encode(image,role))
    validate_entry(stem(entry['diffuse']),entry)
    return entry
