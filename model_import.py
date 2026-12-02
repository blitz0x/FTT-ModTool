"""Import self-contained, textured Fallout NV static NIFs into project storage.
Native NIF and experimental triangulated OBJ conversion; no collision synthesis.
"""
from pathlib import Path
from types import SimpleNamespace
import re, uuid
from asset_workshop import ModelCopy, Variant
from meshes import MAX_BYTES, normalize, parse_nif
from ftt.materials.texture_import import import_texture

SOURCE='FTT imported model'
# Explicitly supported geometry/property nodes; Havok blocks are kept verbatim.
STATIC={'NiNode','BSFadeNode','NiTriShape','NiTriStrips','NiTriShapeData','NiTriStripsData',
        'BSShaderPPLightingProperty','Lighting30ShaderProperty','BSShaderTextureSet',
        'NiAlphaProperty','NiMaterialProperty','NiVertexColorProperty','NiSpecularProperty',
        'NiStencilProperty','NiStringExtraData','NiIntegerExtraData','NiFloatExtraData',
        'BSXFlags','BSBound','BSInvMarker','BSFurnitureMarker','BSSegmentedTriShape'}

def read_model(path,scale=1.0):
    p=Path(path)
    if p.suffix.lower()=='.obj':
        from obj_import import load_obj
        return load_obj(p,scale)
    if p.suffix.lower()!='.nif':raise ValueError('Import a native Fallout New Vegas NIF (20.2.0.7 / stream 34).')
    if p.stat().st_size>MAX_BYTES:raise ValueError('Model exceeds 64 MiB limit.')
    model=ModelCopy(p.read_bytes())
    unknown=sorted(set(model.kinds)-STATIC-{k for k in model.kinds if k.startswith('bhk')})
    if unknown:raise ValueError('Unsupported static model blocks: '+', '.join(unknown))
    mesh=parse_nif(model.raw)
    if not mesh.uvs or any(not tex for _,count,tex in mesh.parts if count):raise ValueError('Every visible mesh needs UV coordinates and a supported Base Color texture slot.')
    slots={slot:normalize(src) for slot,src in model.slots() if src}
    if not slots or any(not p.endswith('.dds') for p in slots.values()):raise ValueError('Native texture slots must reference DDS paths.')
    if not {p if p.startswith('textures/') else 'textures/'+p for s,p in slots.items() if s[1]==0}.issuperset({t for _,_,t in mesh.parts if t}):raise ValueError('Model has unsupported external texture references.')
    return model

def suggest_name(path):
    return ('FTT_'+re.sub(r'[^A-Za-z0-9_]','_',Path(path).stem))[:64]

def find_texture(root,source):
    """Only resolve within the chosen folder; never follow a NIF absolute path."""
    root=Path(root).resolve();key=normalize(source);parts=key.split('/')
    options=[parts,parts[1:] if parts[0]=='textures' else parts,[parts[-1]]]
    for option in options:
        p=root
        for part in option:
            q=p/part
            if not q.exists() and p.is_dir():
                matches=[x for x in p.iterdir() if x.name.casefold()==part.casefold()]
                if len(matches)!=1:break
                q=matches[0]
            p=q
        else:
            if p.is_file() and p.resolve().is_relative_to(root):return p
    return None

def variant_row(index,item,base):
    if item['variant_source']==[SOURCE,0]:
        from world_records import decode
        from core import string
        d=decode(str(base),item)[2]
        return SimpleNamespace(source=SOURCE,id=0,typ='STAT',edid=string(d['EDID']),model=string(d['MODL']))
    return index.by_key.get(tuple(item['variant_source']))

def create_import(world,master,model,paths,edid):
    from asset_variants import create
    # No external source dependency: every nonempty slot must be supplied.
    required={s for s,p in model.slots() if p}
    if set(paths)!=required:raise ValueError('Supply a texture for every referenced slot before importing.')
    v=Variant.__new__(Variant);v.index=None;v.row=SimpleNamespace(source=SOURCE,id=0,typ='STAT',edid=edid);v.library=None;v.model=model;v.token=uuid.uuid4().hex[:16];v.replacements={}
    cache={};total=0
    for slot,path in paths.items():
        p=Path(path).resolve()
        if p not in cache:
            try:cache[p]=import_texture(p)
            except (OSError,ValueError) as exc:raise ValueError(f"Invalid texture for slot {slot}: {p.name}: {exc}") from exc
        raw=cache[p];total+=len(raw)
        if total>256*1024*1024:raise ValueError('Imported texture budget exceeded (256 MiB).')
        v.replacements[slot]=raw
    return create(world,master,v,edid)
