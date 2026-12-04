"""Project-wide ordinary DDS replacements, independent of PBR shader maps."""
import base64
from pathlib import PurePosixPath
from mo2_resources import asset_name
from ftt.materials.texture_import import validate_dds, MAX_TEXTURE_BYTES

TITLE='textures/interface/main/main_title.dds'
BACKGROUND='textures/interface/main/main_background.dds'
GROUPS=('Pip-Boy textures','Title screen logo','Main menu artwork','Loading screens','HUD & interface artwork','Other shared textures')

def target(path):
    asset_name(path)
    if not path.startswith('textures/') or not path.endswith('.dds') or path.startswith(('textures/pbr/','textures/ftt_variants/')):
        raise ValueError('Choose an existing ordinary game DDS texture.')
    return path

def category(path):
    if path.startswith('textures/pipboy3000/') or '/pipboy' in path:return GROUPS[0]
    if path==TITLE:return GROUPS[1]
    if path.startswith('textures/interface/main/') and 'load' not in path:return GROUPS[2]
    if 'loadscreen' in path or 'loading' in path or path.startswith('textures/interface/loading'):return GROUPS[3]
    if path.startswith('textures/interface/'):return GROUPS[4]
    return GROUPS[5]

def decode(value):
    if not isinstance(value,str) or len(value)>((MAX_TEXTURE_BYTES+2)//3)*4:raise ValueError('Invalid global texture payload')
    return validate_dds(base64.b64decode(value,validate=True))

def check_pbr_conflict(globals_,materials):
    for entry in materials.values():
        if 'albedo' in entry and entry.get('diffuse','').replace('\\','/').lower() in globals_:
            raise ValueError('This texture already has a replacement in Globals. Remove that replacement before saving a PBR Base Color.')

def validate(w):
    if not isinstance(w.global_textures,dict):raise ValueError('Invalid global texture collection')
    for path,value in w.global_textures.items():target(path);decode(value)
    check_pbr_conflict(w.global_textures,w.pbr_materials)

def merge_assets(w,assets):
    used={p.lower():p for p in assets}
    for path,value in w.global_textures.items():
        target(path);raw=decode(value)
        if path in used and assets[used[path]]!=raw:raise ValueError('Global texture conflicts with another project resource: '+path)
        if path not in used:assets[path]=raw

def catalog(library,group,modified=(),control=None):
    """Discover actual archive and loose DDS names, never invent replacement targets."""
    paths=set(modified)
    if library:
        paths.update(getattr(library,'texture_sources',{}))
        if library.archives is None:library.index()
        for a in library.archives:
            if control:control.stage('Reading texture index: '+a.path.name)
            paths.update(k for k in a.entries if k.startswith('textures/') and k.endswith('.dds'))
        root=next((p for p in library.root.iterdir() if p.name.lower()=='textures' and p.is_dir()),None) if library.root.is_dir() else None
        if root:
            for p in root.rglob('*'):
                if p.is_file() and p.suffix.lower()=='.dds':paths.add(p.relative_to(library.root).as_posix().lower())
    out=[]
    for path in paths:
        try:target(path)
        except ValueError:continue
        if category(path)==group:out.append(path)
    return sorted(out,key=lambda p:(p!=TITLE,p!=BACKGROUND,not PurePosixPath(p).name.startswith('pipboyarm01.'),p))

def commit(app,path,raw,expected):
    target(path)
    if app.world.global_textures is not expected:raise ValueError('Global textures changed or the project was replaced. Reopen the editor.')
    if getattr(app,'_publish_busy',False):raise ValueError('Finish the current publishing operation first.')
    new=dict(expected)
    if raw is None:new.pop(path,None)
    else:new[path]=base64.b64encode(validate_dds(raw)).decode('ascii')
    if new==expected:return expected
    # Reject competing PBR replacements before saving, not only during export.
    if raw is not None and any(e.get('diffuse','').replace('\\','/').lower()==path and 'albedo' in e for e in app.world.pbr_materials.values()):raise ValueError('This path already has a PBR Base Color replacement. Edit or remove it in Asset Studio first.')
    app.snapshot_fields('Edit global texture',shared=('global_textures',));app.world.global_textures=new;app.finish_edit();app.ensure_mesh_library();app.request_redraw();app.workflows.refresh()
    return new
