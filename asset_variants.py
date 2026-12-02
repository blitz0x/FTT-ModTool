"""Project-owned static model variants. Unique resource paths, shared project catalog."""
from copy import copy, deepcopy
import re
from asset_workshop import ModelCopy
from asset_materials import encoded, decoded, blank, target
from meshes import model_path, normalize, MAX_BYTES
from ftt.materials.pbr_materials import stem, validate_entry
from ftt.materials.texture_import import validate_dds, MAX_TEXTURE_BYTES
from world_records import PLACEABLE, import_object, decode
from multiworld import worlds
from core import string
from records import Patch

MODEL_RE=re.compile(r'meshes/ftt_variants/([0-9a-f]{16})/model\.nif')
TEXTURE_RE=re.compile(r'textures/ftt_variants/([0-9a-f]{16})/[0-9]+_[0-9]+(?:_n)?\.dds')

def items(w):
    return {k:v for a in worlds(w).values() for k,v in a.custom_records.items() if 'variant_token' in v}

def create(w,master,variant,edid):
    """Prepare a detached project transaction; never mutate the live world."""
    variant.require_copy()
    if variant.row.typ not in PLACEABLE:raise ValueError('Choose a placeable world object for a project variant.')
    token=variant.token
    if not re.fullmatch('[0-9a-f]{16}',token):raise ValueError('Invalid variant identity')
    if any(v['variant_token']==token for v in items(w).values()):raise ValueError('This variant already exists; open it to edit.')
    relative=f'ftt_variants/{token}/model.nif';model=model_path(relative)
    if model in w.variant_assets:raise ValueError('Variant resource already exists')
    if variant.row.source == 'FTT imported model':
        from records import valid_name
        from core import sub,z
        from world_records import MIN_ID
        from hashlib import sha256
        valid_name(edid)
        origin='imported-model:'+token
        base=MIN_ID+int.from_bytes(sha256(origin.encode()).digest()[:4],'little')%0x700000
        if any(str(base) in a.custom_records for a in worlds(w).values()):raise ValueError('Custom object ID collision; retry import.')
        item=dict(type='STAT',origin=origin,masters=['falloutnv.esm'],flags=0,version=15,raw=(sub('EDID',z(edid))+sub('MODL',z(relative.replace('/','\\')))).hex())
    else:
        patch=Patch();edit=patch.stage(variant.index,variant.row,{'EDID':edid,'MODL':relative.replace('/','\\')},True)
        # Allocate against all project definitions, not merely the active exterior.
        combined=copy(w);combined.custom_records={k:v for a in worlds(w).values() for k,v in a.custom_records.items()}
        base,item=import_object(combined,master,patch,variant.index,edit)
    item.update(variant_token=token,variant_source=[variant.row.source,variant.row.id],variant_colors=[])
    replacements={};resources=dict(w.variant_assets);materials=dict(w.pbr_materials);total=0;count=0
    for slot,source in variant.model.slots():
        if not source and slot not in variant.replacements:continue
        raw=variant.texture(slot)
        if not raw:raise ValueError(f'Missing source texture at {slot}')
        # Explicit NIF slots are copied too, including legacy normal/glow maps.
        # Unsupported formats fail before any project change.
        validate_dds(raw)
        dest=f'textures/ftt_variants/{token}/{slot[0]}_'+('0_n' if slot[1]==1 else str(slot[1]))+'.dds'
        replacements[slot]=dest;total+=len(raw)
        if total>256*1024*1024:raise ValueError('Variant texture budget exceeded (256 MiB).')
        if slot[1]==0:
            entry=blank(dest)
            if source and variant.library is not None:
                try:prior=w.pbr_materials.get(stem(target(source)))
                except ValueError:prior=None
                if prior:
                    entry=deepcopy(prior);entry['diffuse']=dest;entry.pop('asset_source',None)
                    if 'paint_layers' in entry:entry['paint_layers']['base']['diffuse']=dest
            if slot in variant.replacements or 'albedo' not in entry:entry['albedo']=encoded(raw)
            validate_entry(stem(dest),entry);materials[stem(dest)]=entry;item["variant_colors"].append(dest);count+=1
        else:resources[dest]=encoded(raw)
    if not count:raise ValueError('No supported Base Color texture slot found.')
    resources[model]=encoded(variant.model.build(replacements))
    result=copy(w);result.custom_records={**w.custom_records,str(base):item};result.other_worlds={k:{**a,'custom_records':{**a.get('custom_records',{}),str(base):item}} for k,a in w.other_worlds.items()};result.variant_assets=resources;result.pbr_materials=materials
    result.validate()
    from world_records import attach
    attach(result,master) # reject Editor ID collisions with game records
    return result,base

def validate(w):
    if not isinstance(w.variant_assets,dict):raise ValueError('Invalid variant resource collection')
    variants=items(w);tokens=set()
    for k,item in variants.items():
        token=item['variant_token'];source=item.get('variant_source')
        if not isinstance(token,str) or not re.fullmatch('[0-9a-f]{16}',token) or token in tokens or not isinstance(source,list) or len(source)!=2 or not isinstance(source[0],str) or type(source[1]) is not int:raise ValueError('Invalid variant record identity')
        tokens.add(token);_,_,fields=decode(k,item);path=model_path(string(fields['MODL']))
        if path!=f'meshes/ftt_variants/{token}/model.nif' or path not in w.variant_assets:raise ValueError('Missing project variant model: '+path)
        colors=item.get('variant_colors')
        if not isinstance(colors,list) or not colors or len(set(colors))!=len(colors):raise ValueError('Invalid variant Base Color list')
        for key in colors:
            if not isinstance(key,str) or not TEXTURE_RE.fullmatch(key) or key.split('/')[2]!=token:raise ValueError('Invalid variant Base Color path')
            e=w.pbr_materials.get(stem(key),{})
            if e.get('diffuse')!=key or not e.get('albedo'):raise ValueError('Missing variant Base Color: '+key)
        if any(a.custom_records.get(k)!=item for a in worlds(w).values()):raise ValueError('Variant must be available in every project exterior')
    for path,value in w.variant_assets.items():
        match=MODEL_RE.fullmatch(path) or TEXTURE_RE.fullmatch(path)
        if not match or match[1] not in tokens or not isinstance(value,str) or len(value)>((MAX_TEXTURE_BYTES+2)//3)*4:raise ValueError('Invalid project variant resource: '+str(path))

def merge_assets(w,assets):
    validate(w)
    for path,value in w.variant_assets.items():
        raw=decoded(value)
        if path.endswith('.nif'):
            model=ModelCopy(raw)
            for slot,src in model.slots():
                if not src:continue
                key=normalize(src)
                if not TEXTURE_RE.fullmatch(key) or key.split('/')[2]!=path.split('/')[2]:raise ValueError('Variant contains an unowned texture path: '+key)
                if slot[1]==0:
                    e=w.pbr_materials.get(stem(key),{})
                    if e.get('diffuse')!=key or not e.get('albedo'):raise ValueError('Missing variant Base Color: '+key)
                elif key not in w.variant_assets:raise ValueError('Missing variant texture: '+key)
        else:validate_dds(raw)
        if any(p.casefold()==path and (p!=path or assets[p]!=raw) for p in assets):raise ValueError('Variant asset conflict: '+path)
        assets[path]=raw


def remove(w,base):
    """Remove an unused variant and its owned assets atomically."""
    from world_records import entries_used
    key=str(base);item=items(w).get(key)
    if item is None:raise ValueError('Unknown project variant')
    if any(base in entries_used(a) for a in worlds(w).values()):raise ValueError('This variant is still placed in a project location. Remove its instances first.')
    def contains(v):
        if type(v) is int:return v==base
        if isinstance(v,dict):return any(contains(x) for x in v.values())
        if isinstance(v,list):return any(contains(x) for x in v)
        return False
    if contains(w.original_areas) or contains(w.narrative):raise ValueError('This variant is still referenced by project content.')
    token=item['variant_token'];result=copy(w)
    result.custom_records={k:v for k,v in w.custom_records.items() if k!=key}
    result.other_worlds={k:{**a,'custom_records':{i:v for i,v in a.get('custom_records',{}).items() if i!=key}} for k,a in w.other_worlds.items()}
    result.variant_assets={p:v for p,v in w.variant_assets.items() if p.split('/')[2]!=token}
    result.pbr_materials={k:v for k,v in w.pbr_materials.items() if not k.startswith(f'textures/pbr/ftt_variants/{token}/')}
    result.validate();return result
