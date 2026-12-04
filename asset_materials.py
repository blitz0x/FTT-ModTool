"""Project-owned, texture-path scoped asset editing. Never modify source assets."""
import base64, io
from copy import deepcopy
from meshes import normalize
from ftt.materials.pbr_materials import stem,validate_entry,encode,SCALARS,NEW_SCALARS
from ftt.materials.texture_import import validate_dds

CHANNELS={'Ambient Occlusion':'R','Roughness':'G','Metallic':'B'}
PAINT_TARGETS=('Base Color',*CHANNELS,'Height')

def target(path):
    p=normalize(path)
    p=p if p.startswith('textures/') else 'textures/'+p
    stem(p)
    if not p.endswith('.dds'):raise ValueError('Asset painting requires a DDS diffuse target.')
    return p

def encoded(raw):return base64.b64encode(raw).decode('ascii')
def decoded(value):return base64.b64decode(value,validate=True)

def blank(path):return {'diffuse':target(path),'maps':{},'scalars':{}}

def base_color(entry,source):return decoded(entry['albedo']) if 'albedo' in entry else source

def paint_input(entry,source,role):
    from PIL import Image
    from ftt.materials.texture_import import encode_dds
    raw=base_color(entry,source)
    if role=='Base Color':return raw
    if role not in PAINT_TARGETS:raise ValueError('Unknown paint target')
    key='orm' if role in CHANNELS else 'height'
    if key in entry['maps']:
        with Image.open(io.BytesIO(decoded(entry['maps'][key]))) as im:channel=im.convert('RGB').getchannel(CHANNELS.get(role,'R'))
    else:
        with Image.open(io.BytesIO(raw)) as im:size=im.size
        channel=Image.new('L',size,{'Ambient Occlusion':255,'Roughness':166,'Metallic':0,'Height':128}[role])
    return encode_dds(channel.convert('RGBA'))

def paint_result(entry,role,raw):
    from PIL import Image
    e=deepcopy(entry);e.pop('paint_layers',None);validate_dds(raw)
    if role=='Base Color':e['albedo']=encoded(raw)
    elif role in CHANNELS or role=='Height':
        with Image.open(io.BytesIO(raw)) as im:channel=im.convert('RGB').convert('L')
        key='orm' if role in CHANNELS else 'height'
        if key=='orm':
            if key in e['maps']:
                with Image.open(io.BytesIO(decoded(e['maps'][key]))) as im:channels=list(im.convert('RGB').split())
                if channels[0].size!=channel.size:raise ValueError('Map size changed while painting.')
            else:channels=[Image.new('L',channel.size,v) for v in (255,166,0)]
            channels['RGB'.index(CHANNELS[role])]=channel;image=Image.merge('RGB',channels)
        else:image=channel.convert('RGB')
        e['maps'][key]=encoded(encode(image,key))
        if not entry['maps']:e['scalars']=dict(NEW_SCALARS)
    else:raise ValueError('Unknown paint target')
    validate_entry(stem(e['diffuse']),e);return e

def assign(entry,material,path,replace_color=False):
    from pbr_library import project_copy
    if replace_color and not material.get('albedo'):raise ValueError('This library material has no Base Color map to replace the target.')
    e=project_copy(material,target(path),replace_color)
    if not replace_color and 'albedo' in entry:e['albedo']=entry['albedo']
    validate_entry(stem(e['diffuse']),e);return e

def overlay(mesh,entries,library=None):
    """Preview only. Bind each saved material to its actual diffuse face ranges."""
    mesh.asset_pbr={}
    for start,count,path in mesh.parts:
        if not path:continue
        try:e=entries.get(stem(path))
        except ValueError:continue
        if not e or normalize(e['diffuse'])!=normalize(path):continue
        if 'albedo' in e:mesh.textures[path]=decoded(e['albedo'])
        if e['maps']:
            maps={k:decoded(v) for k,v in e['maps'].items()}
            normal=getattr(mesh,'normal_paths',{}).get(start)
            if 'normal' not in maps and normal and library is not None:
                try:maps['normal']=library.read_asset(normal)
                except (ValueError,OSError):pass
            mesh.asset_pbr[start]=(maps,e['scalars'])
    return mesh

def paint_geometry(mesh,path,raw):
    """Select the surface and enable bounded repeating-UV projection."""
    from copy import copy
    import math
    ids=[i for start,count,p in mesh.parts if p==path for i in range(start,start+count)]
    if not ids or len(mesh.uvs)!=len(mesh.vertices):raise ValueError('No paintable UV surface for this slot.')
    for i in ids:
        uv=[mesh.uvs[j] for j in mesh.faces[i]]
        if any(not math.isfinite(v) or abs(v)>10000 for xy in uv for v in xy):raise ValueError('Invalid or excessive UV coordinates. Use 2D painting.')
        spans=[max(1,math.ceil(max(p[k] for p in uv))-math.floor(min(p[k] for p in uv))) for k in (0,1)]
        if spans[0]*spans[1]>256:raise ValueError('Surface repeats more than 256 times per triangle. Use 2D painting.')
    m=copy(mesh);m.parts=list(mesh.parts);m.textures=dict(mesh.textures);m.textures[path]=raw;m.asset_pbr=dict(getattr(mesh,'asset_pbr',{}));m.paint_repeat_uv=True;return m,ids


LIVE_ROLES={'Base Color':0,'Ambient Occlusion':1,'Roughness':2,'Metallic':3,'Height':4}

class PaintPreview:
    """Transient bindings for a paint document. No DDS encoding during a stroke."""
    def __init__(self,mesh,path,entry,source,role):
        self.role=role;self.selected={a for a,n,k in mesh.parts if k==path}
        self.maps=dict(getattr(mesh,'asset_pbr',{}));self.base=base_color(entry,source)
        if not self.base or not self.selected:raise ValueError('Missing paintable material surface or Base Color.')
        self.material=({k:decoded(v) for k,v in entry['maps'].items()},dict(entry['scalars']) if entry['maps'] or role=='Base Color' else dict(NEW_SCALARS))
        self.mesh=mesh
    def bind(self,key,live,composite):
        m=self.mesh;m.asset_pbr=dict(self.maps);m.asset_pbr_live={};m.live_textures={}
        if composite:
            # The selected channel is sampled independently of the original baked maps.
            m.textures[key]=self.base
            for a in self.selected:
                if self.role!='Base Color' or self.material[0]:m.asset_pbr[a]=self.material
                if self.role!='Base Color':m.asset_pbr_live[a]=(LIVE_ROLES[self.role],key,live)
            if self.role=='Base Color':m.live_textures[key]=live
        else:
            for a in self.selected:m.asset_pbr.pop(a,None)
            m.live_textures[key]=live
        return m
