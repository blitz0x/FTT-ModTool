"""Reflection brushes, native scalar settings and selected-pack material sources."""
import math
import tomllib
from copy import deepcopy
from PIL import Image
from ftt.materials.pbr_materials import ROLES, SCALARS, NEW_SCALARS, stem, inspect_dds, encode, validate_entry
import asset_materials as am

# Authoring starting points, not measurements or borrowed dataset textures.
PRESETS = {
    'Polished metal': (.12, 1., ('Roughness','Metallic')),
    'Brushed steel': (.38, 1., ('Roughness','Metallic')),
    'Rusted metal': (.88, 0., ('Roughness','Metallic')),
    'Glossy paint': (.22, 0., ('Roughness','Metallic')),
    'Weathered paint': (.70, 0., ('Roughness','Metallic')),
    'Rubber': (.92, 0., ('Roughness','Metallic')),
    'Polish only': (.16, 0., ('Roughness',)),
    'Dull only': (.86, 0., ('Roughness',)),
    'Expose metal': (.4, 1., ('Metallic',)),
    'Suppress metallic': (.7, 0., ('Metallic',)),
}
ENVIRONMENTS={'Studio':0,'Mojave daylight':1,'Interior':2,'Neutral':3,'Sunset':4,'Night':5}
VIEWS={'Final material':0,'Environment reflection':1,'Material reflection':2,'Roughness':3,'Metallic':4,'Occlusion':5,'Normal':6,'PBR coverage':7,'Before active pass':0,'UV checker':8,'Vertex normals':9,'Tangent direction':10,'Uniform chrome':11}

def preset(name):
    r,m,_=PRESETS[name]
    path='textures/ftt_reflection_brushes/'+name.lower().replace(' ','_')+'.dds'
    return {'diffuse':path,'maps':{'orm':am.encoded(encode(Image.new('RGB',(4,4),(255,round(r*255),round(m*255))),'orm'))},'scalars':{}}

def scalar_values(entry):
    return {k:entry.get('scalars',{}).get(k,default if entry.get('maps') else NEW_SCALARS[k]) for k,(_,_,default) in SCALARS.items()}

def check_scalars(values):
    for k,v in values.items():
        lo,hi,_=SCALARS[k]
        if not math.isfinite(v) or not lo<=v<=hi:raise ValueError(f'{k} must be between {lo} and {hi}.')
    return dict(values)

def apply_scalars(entry,values):
    result=dict(entry)
    if not result.get('maps'):raise ValueError('Paint a material map before saving reflection settings.')
    result['scalars']=check_scalars(values)
    validate_entry(stem(result['diffuse']),result)
    return result

def pack_entry(library,path,project=None):
    """Read only selected pack members, with the same per-file priority as the VFS.
    Keep the project's own baked maps and history authoritative. Never write to a pack.
    """
    if project and project.get('paint_layers'):return project
    key=stem(path);sources=getattr(library,'texture_sources',{})
    if not sources:return project
    members={};scalars={}
    for role,suffix in ROLES.items():
        name=key+suffix
        if name in sources:
            raw=library.read_asset(name);inspect_dds(raw,role);members[role]=am.encoded(raw)
    if not ({'orm','height'}&members.keys()) and not (project and project.get('maps')):return project
    scalar_path=key+'.toml'
    if scalar_path in sources:
        raw=library.read_asset(scalar_path)
        if len(raw)>1024*1024:raise ValueError('Pack material TOML exceeds 1 MiB.')
        try:values=tomllib.loads(raw.decode('utf-8-sig'))
        except (UnicodeError,tomllib.TOMLDecodeError):values={}
        for k,(lo,hi,_) in SCALARS.items():
            v=values.get(k)
            if type(v) in (int,float) and math.isfinite(v):scalars[k]=max(lo,min(hi,v))
    result=deepcopy(project) if project else am.blank(path)
    result['maps']={**members,**result['maps']}
    # A TOML is a whole-file override, not a per-key merge.
    result['scalars']=dict(result['scalars'] or scalars)
    validate_entry(key,result)
    return result

def pack_diffuses(sources):
    return {p.removeprefix('textures/pbr/').removesuffix(suffix) for p in sources if p.startswith('textures/pbr/') for suffix in ('_orm.dds','_p.dds') if p.endswith(suffix)}

def preview_entries(mesh,library,project):
    """Only inspect material sets actually used by the open model."""
    entries=dict(project);seen=set()
    for _,_,p in mesh.parts:
        if not p:continue
        try:path=am.target(p);key=stem(path)
        except ValueError:continue
        if key in seen:continue
        seen.add(key)
        try:entry=pack_entry(library,path,entries.get(key))
        except (ValueError,OSError) as exc:
            mesh.preview_notes.append('Pack material unavailable: '+str(exc));continue
        if entry:entries[key]=entry
    return entries
