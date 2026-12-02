"""Export saved appearance changes without generating a dummy worldspace."""
from pathlib import Path
import tempfile, zipfile, os
from core import walk, fields, record, P, z, string
from ftt.projects.project_characters import validate, dec, merge_into
from ftt.characters.shared_bodies import validate as validate_bodies, merge_assets


def build_character_files(world,paths,*,allow_empty=False):
    """Validate source stamps and construct game-only appearance files."""
    if world.export_exclusions:
        from copy import copy
        from export_selection import excluded
        original=world;world=copy(world)
        world.project_characters={k:d for k,d in original.project_characters.items() if not excluded(original,'npc:'+k)}
        world.shared_bodies={k:d for k,d in original.shared_bodies.items() if not excluded(original,'shared:'+k)}
    validate(world);validate_bodies(world)
    from ftt.projects.project_characters import active_drafts
    active=active_drafts(world)
    if len(active)!=len(world.project_characters):
        from copy import copy
        world=copy(world);world.project_characters=active
    from ftt.projects.project_npc_characters import is_project
    if any(is_project(k) for k in world.project_characters):raise ValueError('Project NPC and original-override appearances require Full project publishing.')
    if not world.project_characters and not world.shared_bodies:
        if allow_empty:
            return record('TES4',0,[('HEDR',P('<fII',1.34,0,0x800)),('CNAM',z('FTT ModTool')),('SNAM',z('All appearance changes excluded')),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))]),{},False
        raise ValueError('No saved appearance changes.')
    sources={Path(p).name.casefold():Path(p) for p in paths}
    contexts=[]
    for d in world.project_characters.values():
        if d.get('error'):raise ValueError(f"{d['name']}: {d['error']}")
        if not d.get('bundle'):continue
        head=next(walk(dec(d['bundle'])))
        if head.typ!='TES4':raise ValueError('Invalid saved appearance bundle.')
        ctx=tuple(string(b) for k,b in fields(head.data()) if k=='MAST');contexts.append(ctx)
        for n in ctx:
            p=sources.get(n.casefold());stamp=d.get('sources',{}).get(n.casefold())
            if not p or not p.is_file() or stamp!=[p.stat().st_mtime_ns,p.stat().st_size]:raise ValueError(f"{d['name']}: source {n} changed or is missing. Reload sources and re-save the appearance.")
    context=max(contexts,key=len,default=())
    if any(tuple(n.casefold() for n in c)!=tuple(n.casefold() for n in context[:len(c)]) for c in contexts):raise ValueError('Saved character master tables differ. Align source load order and re-save characters, or export separately.')
    parts=[('HEDR',P('<fII',1.34,0,0x800)),('CNAM',z('FTT ModTool')),('SNAM',z('Character appearances only'))]
    for n in context:parts.extend([('MAST',z(n)),('DATA',P('<Q',0))])
    plugin,assets=merge_into(record('TES4',0,parts),world);merge_assets(world,assets)
    if not contexts and not assets:raise ValueError('No exportable appearance changes.')
    return plugin,assets,bool(contexts)

def export_characters(world,paths,path):
    path=Path(path)
    if path.suffix.lower()!='.zip':raise ValueError('Choose a .zip archive.')
    plugin,assets,has_plugin=build_character_files(world,paths)
    files=dict(assets)
    if has_plugin:files['NVFMT_Characters.esp']=plugin
    with tempfile.TemporaryDirectory(prefix='.nvfmt-characters-',dir=path.parent) as stage:
        archive=Path(stage)/'characters.zip'
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as out:
            for name,raw in files.items():out.writestr(name,raw)
        with zipfile.ZipFile(archive) as check:
            if set(check.namelist())!=set(files) or check.testzip():raise ValueError('Archive verification failed.')
        os.replace(archive,path)
    return {'characters':len(world.project_characters),'assets':len(assets),'plugin':has_plugin}
