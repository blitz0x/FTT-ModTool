"""NVForever authored material v1. No changes to diffuse/NIF or source files.
Contract: https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/pbr-materials.md
"""
import base64, io, math, re, struct
from pathlib import Path

ROLES={'orm':'_orm.dds','normal':'_n.dds','height':'_p.dds'}
SCALARS={'roughness_scale':(0,2,1.),'reflectance':(0,1,.5),'metal_gain':(1,40,12.),'parallax_depth':(0,.08,.03)}
NEW_SCALARS={"roughness_scale":1.,"reflectance":.30,"metal_gain":12.,"parallax_depth":.015}
# SCALARS retains engine defaults for existing sparse material files.
MAX_BYTES=128*1024*1024

def stem(path):
    # ASCII folding matches NVForever; strict relative paths protect ZIP/MO2 output.
    p=path.strip().replace('\\','/').translate(str.maketrans('ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'))
    parts=p.split('/')
    if len(parts)<2 or parts[0]!='textures' or any(not x or x in ('.','..') or x.endswith((' ','.')) or re.search(r'[<>:"|?*\x00-\x1f]',x) for x in parts):
        raise ValueError('Enter a relative textures/ diffuse path, without Data/ or traversal.')
    if parts[1] in ('pbr','interface','pipboy3000'):raise ValueError('This path is not an eligible diffuse texture.')
    name,sep,ext=parts[-1].rpartition('.')
    if not sep or not name or ext not in ('dds','tga'):raise ValueError('Use the resolved diffuse .dds or .tga path.')
    key='textures/pbr/'+'/'.join(parts[1:-1]+[name])
    from mo2_resources import asset_name
    asset_name(key+'.toml')
    return key

def inspect_dds(raw,role):
    if role not in ROLES or not 128<=len(raw)<=MAX_BYTES or raw[:4]!=b'DDS ' or struct.unpack_from('<I',raw,4)[0]!=124 or struct.unpack_from('<I',raw,76)[0]!=32:raise ValueError('Invalid PBR DDS header or size')
    h,w=struct.unpack_from('<II',raw,12); n=struct.unpack_from('<I',raw,28)[0] or 1
    if not(4<=w<=8192 and 4<=h<=8192) or w%4 or h%4 or n!=max(w,h).bit_length():raise ValueError('PBR DDS needs sides divisible by four and a full mip chain to 1×1.')
    if struct.unpack_from('<I',raw,112)[0] or struct.unpack_from('<I',raw,24)[0]>1 or not struct.unpack_from('<I',raw,80)[0]&4:raise ValueError('Only compressed 2D PBR DDS textures are supported.')
    four=raw[84:88];offset=128
    fmt={b'DXT1':'BC1',b'DXT5':'BC3',b'BC4U':'BC4',b'ATI1':'BC4',b'ATI2':'BC5',b'BC5U':'BC5',b'BC5S':'BC5S'}.get(four)
    if four==b'DX10':
        if len(raw)<148:raise ValueError('Truncated DX10 header')
        code,dim,misc,count,_=struct.unpack_from('<5I',raw,128);offset=148
        if dim!=3 or misc&4 or count!=1:raise ValueError('Only a single 2D texture is supported.')
        fmt={71:'BC1',77:'BC3',80:'BC4',83:'BC5',84:'BC5S',98:'BC7'}.get(code)
    allowed={'orm':{'BC1','BC3','BC7'},'normal':{'BC1','BC3','BC5','BC5S','BC7'},'height':{'BC1','BC3','BC4','BC7'}}
    if fmt not in allowed[role]:raise ValueError(f'Unsupported {role} format (use linear, role-appropriate unsigned DDS except signed BC5 normals).')
    block=8 if fmt in ('BC1','BC4') else 16
    expected=offset+sum(((max(1,w>>i)+3)//4)*((max(1,h>>i)+3)//4)*block for i in range(n))
    if len(raw)!=expected:raise ValueError('DDS mip payload size does not match header.')
    return w,h,fmt

def encode(im,role):
    from PIL import Image
    im=im.convert('RGBA');w,h=im.size
    if not(4<=w<=8192 and 4<=h<=8192) or w%4 or h%4:raise ValueError('Choose dimensions divisible by four, from 4 to 8192.')
    head=None;levels=[];fmt='DXT1' if role=='orm' else 'DXT5'
    while True:
        # BC4_UNORM shares the exact DXT5 alpha block layout. Preserve full
        # eight-bit height endpoints instead of quantizing red to RGB565.
        src=im
        if role=='height':
            src=Image.new('RGBA',im.size,(0,0,0,255));src.putalpha(im.getchannel('R'))
        buf=io.BytesIO();src.save(buf,format='DDS',pixel_format=fmt);raw=buf.getvalue()
        if raw[84:88]!=fmt.encode():raise ValueError('Pillow DDS encoder unavailable; update Pillow.')
        if head is None:head=bytearray(raw[:128])
        payload=raw[128:]
        if role=='height':payload=b''.join(payload[i:i+8] for i in range(0,len(payload),16))
        levels.append(payload)
        if im.size==(1,1):break
        im=im.resize((max(1,im.width//2),max(1,im.height//2)),Image.Resampling.BOX)
    if role=='height':
        head[84:88]=b'BC4U';struct.pack_into('<I',head,80,4);struct.pack_into('<I',head,20,len(levels[0]))
    struct.pack_into('<I',head,8,struct.unpack_from('<I',head,8)[0]|0x20000)
    struct.pack_into('<I',head,28,len(levels));struct.pack_into('<I',head,108,struct.unpack_from('<I',head,108)[0]|0x400008)
    raw=bytes(head)+b''.join(levels);inspect_dds(raw,role);return raw

def import_map(path,role):
    from PIL import Image
    p=Path(path)
    if p.stat().st_size>MAX_BYTES:raise ValueError('Texture exceeds 128 MiB.')
    raw=p.read_bytes()
    if raw.startswith(b'DDS '):
        _,_,fmt=inspect_dds(raw,role)
        if role=='height' and fmt=='BC7':raise ValueError('NVForever does not support BC7 height maps. Convert to unsigned BC4 or BC1/BC3.')
        return raw
    with Image.open(io.BytesIO(raw)) as im:
        if im.format!='PNG':raise ValueError('Choose an authored DDS or lossless PNG.')
        if role=='normal':raise ValueError('Import an authored DDS normal with full, correctly filtered mips and green pointing down.')
        if im.width>8192 or im.height>8192:raise ValueError('Image too large.')
        if role=='height':im=im.convert('RGB').getchannel('R').convert('RGB')
        else:im=im.convert('RGB')
        return encode(im,role)

def pack_orm(size,channels,values):
    from PIL import Image
    if size not in (256,512,1024,2048):raise ValueError('Choose a supported resolution.')
    out=[]
    if len(channels)!=3 or len(values)!=3:raise ValueError('Three ORM channels are required.')
    for path,value in zip(channels,values):
        if not math.isfinite(value) or not 0<=value<=1:raise ValueError('Channel constants must be between 0 and 1.')
        if path:
            if Path(path).stat().st_size>MAX_BYTES:raise ValueError('Input too large.')
            with Image.open(path) as src:
                if src.width>8192 or src.height>8192:raise ValueError('Input too large.')
                out.append(src.convert('RGB').getchannel('R').resize((size,size),Image.Resampling.BOX))
        else:out.append(Image.new('L',(size,size),round(value*255)))
    return encode(Image.merge('RGB',out),'orm')

def validate_entry(key,entry):
    if not isinstance(entry,dict) or not {'diffuse','maps','scalars'}<=set(entry)<={'diffuse','maps','scalars','albedo','asset_source','paint_layers'} or stem(entry['diffuse'])!=key:raise ValueError('Invalid PBR material identity.')
    if 'paint_layers' in entry:
        from ftt.materials.material_layers import validate
        validate(entry['paint_layers'],key)
    if 'asset_source' in entry:
        source=entry['asset_source']
        if not isinstance(source,list) or len(source)!=2 or not isinstance(source[0],str) or not source[0] or len(source[0])>255 or any(c in source[0] for c in '/\\:') or type(source[1]) is not int or not 0<source[1]<=0xffffffff:raise ValueError('Invalid material source record.')
    if 'albedo' in entry:
        from ftt.materials.texture_import import validate_dds
        value=entry['albedo']
        if not isinstance(value,str) or len(value)>((MAX_BYTES+2)//3)*4 or not entry['diffuse'].lower().endswith('.dds'):raise ValueError('Base color replacement requires a DDS target and valid embedded texture.')
        validate_dds(base64.b64decode(value,validate=True))
    maps=entry['maps'];scalars=entry['scalars']
    if not isinstance(maps,dict) or not set(maps)<=set(ROLES) or (not ({'orm','height'}&set(maps)) and not (not maps and not scalars and 'albedo' in entry)):raise ValueError('A PBR set requires ORM or height.')
    if not isinstance(scalars,dict) or not set(scalars)<=set(SCALARS):raise ValueError('Unknown material scalar.')
    for k,v in scalars.items():
        lo,hi,_=SCALARS[k]
        if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError(f'{k} must be in {lo}–{hi}.')
    for role,value in maps.items():
        if not isinstance(value,str) or len(value)>((MAX_BYTES+2)//3)*4:raise ValueError('Invalid embedded PBR map.')
        inspect_dds(base64.b64decode(value,validate=True),role)

def validate(w):
    if not isinstance(w.pbr_materials,dict):raise ValueError('Invalid PBR material collection.')
    for key,entry in w.pbr_materials.items():validate_entry(key,entry)

def merge_assets(w,assets):
    # Never silently replace another project-owned asset, even by case alias.
    used={p.replace('\\','/').lower():p for p in assets}
    for key,entry in sorted(w.pbr_materials.items()):
        validate_entry(key,entry)
        files={key+ROLES[k]:base64.b64decode(v,validate=True) for k,v in entry['maps'].items()}
        if 'albedo' in entry:files[entry['diffuse'].replace('\\','/').lower()]=base64.b64decode(entry['albedo'],validate=True)
        if entry['scalars']:files[key+'.toml']=''.join(f'{k} = {float(v)}\n' for k,v in sorted(entry['scalars'].items())).encode('ascii')
        for p,raw in files.items():
            other=used.get(p.lower())
            if other is not None and (other!=p or assets[other]!=raw):raise ValueError('PBR asset path conflict: '+p)
            assets[p]=raw;used[p.lower()]=p
