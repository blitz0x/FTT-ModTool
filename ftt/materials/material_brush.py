"""UV material brush: a transient coverage mask and final baked project maps.
Library materials are read-only sources. Applied passes retain editor-only snapshots.
"""
from copy import deepcopy, copy
import io, math
import numpy as np
from PIL import Image, ImageChops
import asset_materials as am
from ftt.materials.pbr_materials import encode, validate_entry, stem
from ftt.materials.texture_import import encode_dds

BLEND_MODES=('Normal','Multiply','Screen','Overlay','Darken','Lighten','Add','Subtract')

def color_blend(before,stamp,mode):
    if mode not in BLEND_MODES:raise ValueError('Unknown material blend mode.')
    if mode=='Normal':return stamp
    a=before.convert('RGB');b=stamp.convert('RGB')
    f={'Multiply':ImageChops.multiply,'Screen':ImageChops.screen,'Overlay':ImageChops.overlay,'Darken':ImageChops.darker,'Lighten':ImageChops.lighter,'Add':ImageChops.add,'Subtract':ImageChops.subtract}[mode]
    return f(a,b).convert('RGBA')

CHANNELS=('Base Color','Ambient Occlusion','Roughness','Metallic','Normal','Height')
ROLES={'Base Color':'albedo','Ambient Occlusion':'orm','Roughness':'orm','Metallic':'orm','Normal':'normal','Height':'height'}
DEFAULT={'orm':(255,166,0,255),'normal':(128,128,255,255),'height':(128,128,128,255)}

def read(raw,normal=False):
    with Image.open(io.BytesIO(raw)) as im:out=im.convert('RGBA')
    if normal:
        from ftt.materials.mesh_uv_diagnostics import is_two_channel_normal
        if is_two_channel_normal(raw):
            a=np.array(out);xy=a[...,:2].astype(np.float32)/127.5-1
            a[...,2]=np.rint((np.sqrt(np.maximum(0,1-np.sum(xy*xy,axis=-1)))*.5+.5)*255).astype(np.uint8)
            out=Image.fromarray(a,'RGBA')
    return out

def maps(entry):
    return {k:read(am.decoded(v),k=='normal') for k,v in {**entry['maps'],**({'albedo':entry['albedo']} if 'albedo' in entry else {})}.items()}

def normal_unit(a):
    n=a[...,:3].astype(np.float32)/127.5-1
    # Flat/BC5 decoded maps may have no blue channel; reconstruct positive Z.
    n[...,2]=np.where(n[...,2]<0,np.sqrt(np.maximum(0,1-n[...,0]**2-n[...,1]**2)),n[...,2])
    norm=np.linalg.norm(n,axis=-1,keepdims=True)
    return n/np.maximum(norm,1e-6)

def sample(im,size,box,scale,rotation,role,source_pixels=None):
    """Periodic, bilinear UV sampling. Normal XY rotates with the texture."""
    w,h=size;l,t,r,b=box;u=(np.arange(l,r,dtype=np.float32)+.5)/w-.5;v=(np.arange(t,b,dtype=np.float32)+.5)/h-.5
    a=math.radians(rotation);c,s=math.cos(a),math.sin(a)
    x=((u[None,:]*c+v[:,None]*s)*scale+.5)*im.width-.5
    y=((-u[None,:]*s+v[:,None]*c)*scale+.5)*im.height-.5
    ix=np.floor(x).astype(np.int32);iy=np.floor(y).astype(np.int32);fx=(x-ix)[...,None];fy=(y-iy)[...,None]
    src=np.asarray(im) if source_pixels is None else source_pixels;x0=ix%im.width;x1=(ix+1)%im.width;y0=iy%im.height;y1=(iy+1)%im.height
    out=(src[y0,x0]*(1-fx)+src[y0,x1]*fx)*(1-fy)+(src[y1,x0]*(1-fx)+src[y1,x1]*fx)*fy
    if role=='normal':
        n=normal_unit(out);nx=n[...,0].copy();ny=n[...,1].copy();n[...,0]=c*nx-s*ny;n[...,1]=s*nx+c*ny;out[...,:3]=(n*.5+.5)*255
    return Image.fromarray(np.rint(np.clip(out,0,255)).astype(np.uint8),'RGBA')

class Brush:
    def __init__(self,entry,source,legacy_normal=None):
        self.entry=deepcopy({k:v for k,v in entry.items() if k!='paint_layers'});self.layers=[];self.above=[];self.edit_template=None;self.work_areas={};self.active_opacity=100;self.blend_mode='Normal';self.source=source;self.legacy_normal=legacy_normal;self.base=maps(entry)
        if 'albedo' not in self.base:self.base['albedo']=read(source)
        if 'normal' not in self.base and legacy_normal:self.base['normal']=read(legacy_normal,True)
        self.size=self.base['albedo'].size;self.committed_roles=set();self.stamp={};self.channels=set();self.scale=1.;self.rotation=0.
        if max(self.size)>8192:raise ValueError('Target texture exceeds 8192 pixels.')
    def select(self,entry):
        self.active_opacity=100;self.blend_mode='Normal';self.stamp_entry={k:v for k,v in entry.items() if k not in ('paint_layers','asset_source')};self.stamp=maps(entry);self.channels={c for c in CHANNELS if ROLES[c] in self.stamp}
    def settings(self,channels,scale,rotation):
        if not math.isfinite(scale) or not .25<=scale<=32 or not math.isfinite(rotation) or not -180<=rotation<=180:raise ValueError('UV Scale must be 0.25–32; rotation must be −180–180 degrees.')
        self.channels={c for c in channels if c in CHANNELS and ROLES[c] in self.stamp};self.scale=scale;self.rotation=rotation
    def roles(self):return {ROLES[c] for c in self.channels}
    def destination(self,role,size):
        if role in self.base:return self.base[role].resize(size,Image.Resampling.BILINEAR) if self.base[role].size!=size else self.base[role].copy()
        return Image.new('RGBA',size,DEFAULT[role])
    def blend(self,role,before,stamp,mask):
        if role=='orm':
            out=list(before.split());src=stamp.split()
            for i,ch in enumerate(CHANNELS[1:4]):
                if ch in self.channels:out[i]=Image.composite(src[i],out[i],mask)
            return Image.merge('RGBA',out)
        if role=='normal':
            a=np.asarray(mask,dtype=np.float32)[...,None]/255.;n=normal_unit(np.asarray(before))*(1-a)+normal_unit(np.asarray(stamp))*a
            n/=np.maximum(np.linalg.norm(n,axis=-1,keepdims=True),1e-6)
            out=np.array(before);rgb=np.rint(np.clip((n*.5+.5)*255,0,255)).astype(np.uint8);out[...,:3]=np.where(a>0,rgb,out[...,:3]);return Image.fromarray(out,'RGBA')
        if role=='albedo':stamp=color_blend(before,stamp,self.blend_mode)
        out=Image.composite(stamp,before,mask);out.putalpha(before.getchannel('A'));return out
    def composite_pass(self,mask):
        """Resolve this pass into uncompressed maps, without touching project data."""
        mask=mask.convert('L');result={}
        if self.active_opacity!=100:mask=mask.point(lambda x:round(x*self.active_opacity/100))
        if not mask.getbbox():return result
        for role in sorted(self.roles()):
            size=self.base[role].size if role in self.base else self.size
            if role!='albedo' and size==(4,4):size=self.size
            if role!='albedo':size=tuple(max(4,((v+3)//4)*4) for v in size)
            out=self.destination(role,size);coverage=mask.resize(size,Image.Resampling.BILINEAR)
            bbox=coverage.getbbox()
            if not bbox:continue
            src=np.asarray(self.stamp[role])
            for y in range(bbox[1],bbox[3],128):
                box=(bbox[0],y,bbox[2],min(y+128,bbox[3]));m=coverage.crop(box)
                if m.getbbox():out.paste(self.blend(role,out.crop(box),sample(self.stamp[role],size,box,self.scale,self.rotation,role,src),m),box)
            result[role]=out
        return result
    def layer_record(self,mask,name='Material',opacity=None):
        from ftt.materials.material_layers import png
        if not mask.getbbox() or not self.roles():return None
        record=dict(name=name[:120],stamp=self.stamp_entry,mask=png(mask.convert('L')),channels=sorted(self.channels),scale=self.scale,rotation=self.rotation,opacity=self.active_opacity if opacity is None else opacity)
        if self.blend_mode!='Normal':record['blend']=self.blend_mode
        return record
    def document(self,layers):
        return dict(version=1,base=self.entry,source=am.encoded(self.source),legacy_normal=am.encoded(self.legacy_normal) if self.legacy_normal else None,size=list(self.size),layers=layers,**({'work_areas':deepcopy(self.work_areas)} if self.work_areas else {}))
    @classmethod
    def restore(cls,data):
        from ftt.materials.material_layers import mask_image
        b=cls(data['base'],am.decoded(data['source']),am.decoded(data['legacy_normal']) if data['legacy_normal'] else None)
        if list(b.size)!=data['size']:raise ValueError('Material layer base dimensions changed.')
        b.work_areas=deepcopy(data.get('work_areas',{}))
        for l in data['layers']:
            if not l.get('visible',True):continue
            b.select(l['stamp']);b.settings(l['channels'],l['scale'],l['rotation'])
            b.active_opacity=l['opacity'];b.blend_mode=l.get('blend','Normal');mask=mask_image(l['mask'],b.size)
            changed=b.composite_pass(mask);b.base={**b.base,**changed};b.committed_roles|=set(changed)
        b.layers=list(data['layers']);b.active_opacity=100;b.blend_mode='Normal';return b
    def begin_edit(self,index):
        """Keep layers above the edited mask in their original order."""
        layer=self.layers[index]
        if layer.get('locked',False) or not layer.get('visible',True):raise ValueError('Unlock and show the layer before editing its mask.')
        b=Brush.restore(self.document(self.layers[:index]));b.above=list(self.layers[index+1:]);b.edit_template=layer
        b.select(layer['stamp']);b.settings(layer['channels'],layer['scale'],layer['rotation']);b.active_opacity=layer['opacity'];b.blend_mode=layer.get('blend','Normal')
        return b
    def finish_edit(self,mask,name):
        from ftt.materials.material_layers import png
        if self.edit_template is None:return self
        l={**self.edit_template,'name':name[:120],'stamp':self.stamp_entry,'mask':png(mask.convert('L')),'channels':sorted(self.channels),'scale':self.scale,'rotation':self.rotation,'opacity':self.active_opacity}
        if self.blend_mode!='Normal':l['blend']=self.blend_mode
        else:l.pop('blend',None)
        b=Brush.restore(self.document(self.layers+[l]+self.above));b.select(self.stamp_entry);b.settings(self.channels,self.scale,self.rotation);b.blend_mode=self.blend_mode
        return b
    def next_pass(self,mask,entry,name='Material'):
        if self.edit_template is not None:
            b=self.finish_edit(mask,name);b.select(entry);return b

        # Share immutable base images; changed roles get new image buffers.
        from ftt.materials.material_layers import MAX_LAYERS
        record=self.layer_record(mask,name)
        if record and len(self.layers)>=MAX_LAYERS:raise ValueError('Maximum 24 material layers. Remove or flatten layers before adding more.')
        next_brush=copy(self);next_brush.select(entry);next_brush.layers=self.layers+([record] if record else [])
        changed=self.composite_pass(mask)
        next_brush.base={**self.base,**changed};next_brush.committed_roles=self.committed_roles|set(changed)
        return next_brush
    def bake(self,mask,name=None):
        if self.edit_template is not None:
            return self.finish_edit(mask,name or self.edit_template['name']).bake(Image.new('L',self.size),name)
        changed=self.composite_pass(mask)
        roles=self.committed_roles|set(changed)
        if not roles and name is None:raise ValueError('Paint at least one enabled material channel before applying.')
        e=deepcopy(self.entry)
        for role in sorted(roles):
            out=changed[role] if role in changed else self.base[role]
            raw=encode_dds(out) if role=='albedo' else encode(out,role)
            if role=='albedo':e['albedo']=am.encoded(raw)
            else:e['maps'][role]=am.encoded(raw)
        # The engine requires ORM or Height to activate a material. Normal-only
        # painting needs a neutral ORM if the target did not already have one.
        if 'normal' in e['maps'] and not ({'orm','height'}&set(e['maps'])):
            e['maps']['orm']=am.encoded(encode(Image.new('RGBA',(4,4),DEFAULT['orm']),'orm'))
        if e['maps'] and not self.entry['maps']:
            from ftt.materials.pbr_materials import NEW_SCALARS
            e['scalars']=dict(NEW_SCALARS)
        if name is not None:
            from ftt.materials.material_layers import MAX_LAYERS
            record=self.layer_record(mask,name)
            layers=self.layers+([record] if record else [])
            if len(layers)>MAX_LAYERS:raise ValueError('Maximum 24 material layers.')
            if not e['maps'] and 'albedo' not in e:e['albedo']=am.encoded(self.source)
            if layers or self.work_areas:e['paint_layers']=self.document(layers)
        validate_entry(stem(e['diffuse']),e);return e

class Preview:
    def __init__(self,mesh,path,brush):
        self.mesh=mesh;self.brush=brush;self.selected={a for a,n,p in mesh.parts if p==path};self.original=dict(getattr(mesh,'asset_pbr',{}));self.live={};self.stamps={};self.bases={};self.key=None;self.mask_view=False;self.before_pass=False;self.scalar_override=None;self.upper=[]
    def configure(self,key,mask,show_mask=False):
        from native_gl import LiveTexture
        self.key=key;self.mask_view=show_mask;size=mask.image.size;brush=self.brush;roles=brush.roles();all_roles=roles|{'albedo'}|set(brush.entry['maps'])|brush.committed_roles
        self.upper=[]
        from ftt.materials.material_layers import mask_image
        for layer in brush.above:
            if not layer.get('visible',True):continue
            upper=copy(brush);upper.select(layer['stamp']);upper.settings(layer['channels'],layer['scale'],layer['rotation']);upper.blend_mode=layer.get('blend','Normal')
            coverage=mask_image(layer['mask'],brush.size).resize(size,Image.Resampling.BILINEAR).point(lambda x:round(x*layer['opacity']/100))
            stamps={}
            for role in upper.roles():
                source=upper.stamp[role].copy();source.thumbnail((2048,2048),Image.Resampling.BILINEAR);stamps[role]=sample(source,size,(0,0,*size),upper.scale,upper.rotation,role)
            self.upper.append((upper,coverage,stamps));all_roles|=upper.roles()
        if 'normal' in brush.base and {'orm','height'}&all_roles:all_roles.add('normal')
        if 'normal' in all_roles and not {'orm','height'}&all_roles:all_roles.add('orm')
        self.stamps={};self.bases={}
        for role in all_roles:
            base=brush.destination(role,size);self.bases[role]=base
            if role in roles:
                source=brush.stamp[role].copy();source.thumbnail((2048,2048),Image.Resampling.BILINEAR);stamp=sample(source,size,(0,0,*size),brush.scale,brush.rotation,role);self.stamps[role]=stamp;im=brush.blend(role,base,stamp,mask.image.convert('L').point(lambda x:0 if self.before_pass else round(x*brush.active_opacity/100)))
            else:im=base.copy()
            im=self.composite_upper(role,im,(0,0,*size))
            if role in self.live:self.live[role].update(im)
            else:self.live[role]=LiveTexture(im)
        m=self.mesh;m.asset_pbr=dict(self.original);m.asset_pbr_live={};m.live_textures={key:mask if show_mask else self.live['albedo']}
        for a in self.selected:
            if show_mask or all_roles=={'albedo'}:m.asset_pbr.pop(a,None)
            else:
                from ftt.materials.pbr_materials import NEW_SCALARS
                m.asset_pbr[a]=({r:self.live[r] for r in all_roles if r!='albedo'},self.scalar_override if self.scalar_override is not None else brush.entry['scalars'] if brush.entry['maps'] else NEW_SCALARS)
    def composite_upper(self,role,image,box):
        for upper,coverage,stamps in self.upper:
            if role in stamps:image=upper.blend(role,image,stamps[role].crop(box),coverage.crop(box))
        return image
    def update(self,mask,box=None):
        if self.mask_view or self.before_pass:return
        box=box or (0,0,*mask.size);coverage=mask.crop(box).convert('L').point(lambda x:round(x*self.brush.active_opacity/100))
        for role,stamp in self.stamps.items():
            live=self.live[role];live.image.paste(self.composite_upper(role,self.brush.blend(role,self.bases[role].crop(box),stamp.crop(box),coverage),box),box);live.update(live.image,box)
    def forget(self,renderer):
        if renderer and self.key:
            for role in self.live:
                if role!='albedo':renderer.forget_live_texture('asset-pbr/'+self.key+'/'+role)
