"""Editor-only, portable material layer data. Never exported as game assets."""
import io, math, base64
from copy import deepcopy
from PIL import Image

MAX_LAYERS=24

def png(im):
    b=io.BytesIO();im.save(b,'PNG');return base64.b64encode(b.getvalue()).decode('ascii')

def mask_image(value,size):
    if not isinstance(value,str) or len(value)>100*1024**2:raise ValueError('Invalid layer mask size.')
    with Image.open(io.BytesIO(base64.b64decode(value,validate=True))) as im:
        if im.format!='PNG' or im.mode!='L' or im.size!=tuple(size):raise ValueError('Invalid layer mask format or dimensions.')
        return im.copy()

def validate(data,key):
    from ftt.materials.pbr_materials import validate_entry,stem
    from ftt.materials.texture_import import validate_dds
    from ftt.materials.material_brush import CHANNELS,BLEND_MODES
    if not isinstance(data,dict) or set(data)-{'work_areas'}!={'version','base','source','legacy_normal','size','layers'} or data['version']!=1:raise ValueError('Invalid material layer document.')
    size=data['size'];layers=data['layers'];base=data['base']
    if not isinstance(size,list) or len(size)!=2 or any(type(v)!=int or not 1<=v<=8192 for v in size) or not isinstance(layers,list) or len(layers)>MAX_LAYERS:raise ValueError('Invalid material layer dimensions/count.')
    if not isinstance(base,dict) or 'paint_layers' in base:raise ValueError('Nested material layers are not allowed.')
    if base.get('maps') or 'albedo' in base:validate_entry(key,base)
    elif set(base)!={'diffuse','maps','scalars'} or stem(base['diffuse'])!=key or base['scalars']:raise ValueError('Invalid layer base.')
    for name in ('source','legacy_normal'):
        v=data[name]
        if name=='legacy_normal' and v is None:continue
        if not isinstance(v,str) or len(v)>180*1024**2:raise ValueError('Invalid layer source.')
        validate_dds(base64.b64decode(v,validate=True))
    areas=data.get('work_areas',{})
    if not isinstance(areas,dict) or len(areas)>64:raise ValueError('Invalid saved work areas.')
    from ftt.materials.polygon_selection import validate_recipe
    for name,area in areas.items():
        if not isinstance(name,str) or not name.strip() or len(name)>80:raise ValueError('Invalid saved work area.')
        validate_recipe(area)
    for l in layers:
        if not isinstance(l,dict) or set(l)-{'blend','visible','locked'}!={'name','stamp','mask','channels','scale','rotation','opacity'} or l.get('blend','Normal') not in BLEND_MODES:raise ValueError('Invalid material layer.')
        if any(type(l[k]) is not bool for k in ('visible','locked') if k in l):raise ValueError('Invalid layer flags.')
        if not isinstance(l['name'],str) or len(l['name'])>120 or not isinstance(l['channels'],list) or not set(l['channels'])<=set(CHANNELS):raise ValueError('Invalid layer name/channels.')
        for k,lo,hi in [('scale',.25,32),('rotation',-180,180),('opacity',0,100)]:
            v=l[k]
            if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError('Invalid layer settings.')
        s=l['stamp']
        if not isinstance(s,dict) or 'paint_layers' in s:raise ValueError('Nested layer source.')
        validate_entry(stem(s['diffuse']),s);mask_image(l['mask'],size)

def doc_from_mask(mask):
    from ftt.materials.paint_layers import LayerDocument
    from ftt.characters.face_paint import TILE
    d=LayerDocument(Image.new('RGBA',mask.size,(0,0,0,255)))
    for y in range(0,mask.height,TILE):
        for x in range(0,mask.width,TILE):
            k=(x//TILE,y//TILE);p=mask.crop(d.box(k))
            if p.getbbox():d.layer().paint[k]=p.convert('RGBA')
    d.composite(d.keys());d.take_dirty();return d
