"""NIF UV/frame inspection and non-destructive native material probes.
Conventions documented by NVForever docs/spec-notes/nif.md and pbr-materials.md.
No original mesh or project resources are changed by a diagnostic view.
"""
import math
import numpy as np
from PIL import Image, ImageFilter, ImageChops
from ftt.characters.face_paint import bary
from ftt.materials.material_paint_tools import Selection


def unit_rows(a):
    a=np.asarray(a,dtype=np.float64);length=np.linalg.norm(a,axis=-1,keepdims=True)
    return np.divide(a,length,out=np.zeros_like(a),where=length>1e-10)


def preview_normals(mesh):
    p=np.asarray(mesh.vertices,dtype=float);f=np.asarray(mesh.faces,dtype=int).reshape(-1,3)
    computed=np.zeros_like(p)
    if len(f):
        t=p[f];cross=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
        for i in range(3):np.add.at(computed,f[:,i],cross)
    n=unit_rows(computed);stored=np.asarray(getattr(mesh,'source_normals',[]),dtype=float)
    if stored.shape==p.shape:
        valid=np.isfinite(stored).all(axis=1)&(np.linalg.norm(stored,axis=1)>1e-10)
        n[valid]=unit_rows(stored[valid])
    return n.astype(np.float32)


def stored_frames(mesh):
    """NIF bitangent follows +U; NIF tangent follows +V. NVF uses -V for B.
    Store T.xyz and handedness; invalid shape ranges fall back to derivative TBN.
    """
    n=preview_normals(mesh);count=len(n);out=np.zeros((count,4),dtype=np.float32)
    t=np.asarray(getattr(mesh,'source_bitangents',[]),dtype=float)
    v=np.asarray(getattr(mesh,'source_tangents',[]),dtype=float)
    if t.shape!=n.shape or v.shape!=n.shape:return out
    valid=np.isfinite(t).all(axis=1)&np.isfinite(v).all(axis=1)&(np.linalg.norm(v,axis=1)>1e-10)
    t=unit_rows(np.where(np.isfinite(t),t,0)-n*np.sum(n*np.where(np.isfinite(t),t,0),axis=1,keepdims=True))
    valid&=(np.linalg.norm(t,axis=1)>.5)&(np.linalg.norm(n,axis=1)>.5)
    signs=np.sum(np.cross(n,t)*-np.where(np.isfinite(v),v,0),axis=1)
    f=np.asarray(mesh.faces,dtype=int).reshape(-1,3)
    for start,length,_ in mesh.parts or [(0,len(f),None)]:
        ids=np.unique(f[start:start+length]);
        if not len(ids) or not valid[ids].all():continue
        fallback=-1. if np.sum(signs[ids]<-1e-6)>np.sum(signs[ids]>1e-6) else 1.
        out[ids,:3]=t[ids];out[ids,3]=np.where(np.abs(signs[ids])>1e-6,np.sign(signs[ids]),fallback)
    return out


def is_two_channel_normal(raw):
    if not isinstance(raw,(bytes,bytearray)) or len(raw)<128:return False
    import struct
    four=raw[84:88]
    return four in (b'ATI2',b'BC5U',b'BC5S') or (four==b'DX10' and len(raw)>=148 and struct.unpack_from('<I',raw,128)[0] in (83,84))


def checker(size=(512,512)):
    w,h=size;y,x=np.ogrid[:h,:w];u=x*16//w;v=y*16//h
    a=np.empty((h,w,3),dtype=np.uint8);a[:]=np.where(((u+v)%2)[...,None],217,41)
    a[:,0:math.ceil(w/16)]=(230,56,38);a[0:math.ceil(h/16),:]=(38,179,230)
    return Image.fromarray(a,'RGB')


def analyze(mesh,ids,resolution=512):
    """Pixel-centre overlap estimate at an explicit resolution; no false count on shared edges."""
    f=np.asarray(mesh.faces,dtype=int)[list(ids)];uv=np.asarray(mesh.uvs,dtype=float)[f];p=np.asarray(mesh.vertices,dtype=float)[f]
    u=uv[:,1]-uv[:,0];v=uv[:,2]-uv[:,0];det=u[:,0]*v[:,1]-u[:,1]*v[:,0]
    world=np.linalg.norm(np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]),axis=1)
    valid=np.isfinite(uv).all(axis=(1,2))&(np.abs(det)>1e-10)&(world>1e-10)
    ratio=np.sqrt(np.abs(det[valid])/world[valid]);density=(float(np.percentile(ratio,95)/np.percentile(ratio,5)) if len(ratio) else 0.)
    counts=np.zeros((resolution,resolution),np.uint16);skipped=0
    for t in uv[valid]:
        low=np.floor(t.min(axis=0));high=np.ceil(t.max(axis=0))
        if np.prod(high-low)>256 or np.abs(t).max()>10000:skipped+=1;continue
        for oy in range(int(low[1]),int(high[1])):
            for ox in range(int(low[0]),int(high[0])):
                q=(t-(ox,oy))*resolution; a,b=np.floor(np.clip(q.min(axis=0),0,resolution)).astype(int);c,d=np.ceil(np.clip(q.max(axis=0),0,resolution)).astype(int)
                if c<=a or d<=b:continue
                yy,xx=np.ogrid[b:d,a:c];bc=bary(q,xx+.5,yy+.5)
                if bc is not None:
                    inside=(bc[0]>1e-7)&(bc[1]>1e-7)&(bc[2]>1e-7);sub=counts[b:d,a:c];sub[inside]=np.minimum(sub[inside].astype(np.uint32)+1,65535)
    mask=Image.fromarray(np.uint8(counts>1)*255,'L')
    return {'faces':len(f),'degenerate':int(np.sum(~valid)),'mirrored':int(np.sum(det[valid]<0)), 'repeated':int(np.sum(np.any((uv<0)|(uv>1),axis=(1,2)))), 'overlap_pixels':int(np.sum(counts>1)), 'covered_pixels':int(np.sum(counts>0)), 'density_ratio':density,'skipped':skipped,'resolution':resolution},mask


def padding_mask(active,occupied,radius=4):
    """Extend coverage into unused texels, never into any occupied face; wrap at tile edges.
    Active coverage is the source, occupied geometry is a barrier. Returns only added coverage.
    """
    if active.size!=occupied.size or radius not in (2,4,8,16):raise ValueError('Choose 2, 4, 8 or 16 pixels of padding.')
    a=np.asarray(active.convert('L'));used=np.asarray(occupied.convert('L'))>0
    cur=np.where(used,a,0).astype(np.uint8)
    # Iterative max propagation across unused texels only. Keep other islands as barriers.
    for _ in range(radius):
        neighbors=cur.copy()
        for axis in (0,1):
            for step in (-1,1):np.maximum(neighbors,np.roll(cur,step,axis),out=neighbors)
        cur=np.where(used,cur,neighbors)
    return Image.fromarray(np.where(~used & (a==0),cur,0).astype(np.uint8),'L')


def probe_entry(path,kind):
    import asset_materials as am
    from ftt.materials.pbr_materials import encode,validate_entry,stem
    from ftt.materials.texture_import import encode_dds
    if kind not in ('checker','chrome'):raise ValueError('Unknown diagnostic material.')
    path=am.target(path);e=am.blank(path);size=(512,512)
    e['albedo']=am.encoded(encode_dds(checker(size) if kind=='checker' else Image.new('RGB',size,(210,210,210))))
    e['maps']={role:am.encoded(encode(Image.new('RGB',size,color),role)) for role,color in [('orm',(255,217,0) if kind=='checker' else (255,20,255)),('normal',(128,128,255)),('height',(128,128,128))]}
    e['scalars']={'roughness_scale':1.,'reflectance':.5,'metal_gain':12.,'parallax_depth':0.}
    validate_entry(stem(path),e);return e


def install_probe(world,path,kind):
    """Only call on a frozen, isolated test copy of the project."""
    from ftt.materials.pbr_materials import stem
    e=probe_entry(path,kind);path=e['diffuse'];key=stem(path)
    old=world.pbr_materials.get(key,{})
    if 'asset_source' in old:e['asset_source']=old['asset_source']
    world.global_textures.pop(path,None);world.pbr_materials[key]=e
    return e


def padded_material_passes(brush, mask, occupied, radius=4):
    """Rebuild editable layers from their original sources, not compressed output.

    Extend only into empty texels of the loaded mesh. Existing nonzero coverage,
    layer settings, source data and all occupied texels are preserved. Idempotent
    on repeated application. Returns a detached brush and active mask.
    """
    from ftt.materials.material_brush import Brush
    from ftt.materials.material_layers import png, mask_image
    def pad(image):
        if not image.getbbox() or occupied.getextrema()==(255,255):return image
        extra=padding_mask(image,occupied,radius)
        return ImageChops.lighter(image,extra) if extra.getbbox() else image
    layers=[];changed=False
    for layer in brush.layers:
        if layer.get('locked') or not layer.get('visible',True):layers.append(layer);continue
        before=mask_image(layer['mask'],brush.size);after=pad(before)
        if after is not before:
            layers.append({**layer,'mask':png(after)});changed=True
        else:layers.append(layer)
    if changed:
        rebuilt=Brush.restore(brush.document(layers))
        rebuilt.select(brush.stamp_entry);rebuilt.settings(brush.channels,brush.scale,brush.rotation)
        rebuilt.active_opacity=brush.active_opacity;rebuilt.blend_mode=brush.blend_mode
    else:rebuilt=brush
    active=pad(mask)
    return rebuilt,active,changed or active is not mask
