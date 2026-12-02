"""Detached ordinary Workshop saves. Workers never call Tk or mutate project data."""
from copy import copy, deepcopy
from concurrent.futures import Future
from threading import Thread

_MAPS = ('replacements','private_replacements','shared_replacements')
_MESHES = ('private_meshes','shared_meshes')
_SETTINGS = ('shape_values','shape_regions','shape_masks','sculpt_strokes','outfit_corrections',
             'face_paint_layers','native_facegen','hair_choice','hair_color','individual_body',
             'texture_only','remove_eyebrows')


def state(c, shared=False):
    """Compare draft settings and raw immutable asset bytes, without base64 encoding."""
    if shared:
        from ftt.characters.shared_bodies import settings
        return settings(c)
    result = {k: deepcopy(getattr(c,k,None)) for k in _SETTINGS}
    result['shape_values']={k:v for k,v in result['shape_values'].items() if v}
    result.update({k: dict(getattr(c,k)) for k in _MAPS})
    result.update({k: {r: raw for r,(raw,_) in getattr(c,k).items()} for k in _MESHES})
    return result


def matches_state(c, saved, shared=False):
    """Compare the live draft with its snapshot without copying large sculpt/paint settings."""
    if shared:
        return state(c,shared)==saved
    for k in _SETTINGS:
        value=getattr(c,k,None)
        if k=='shape_values':value={name:v for name,v in value.items() if v}
        if value!=saved.get(k):return False
    for k in _MAPS:
        if getattr(c,k)!=saved.get(k):return False
    for k in _MESHES:
        if {r:raw for r,(raw,_) in getattr(c,k).items()}!=saved.get(k):return False
    return True


def detach(c):
    from meshes import MeshLibrary
    d = copy(c)
    # Resource/record identities are immutable; raw payloads are bytes. Mesh
    # wrapper copies isolate the lazily cached preview parse, not the geometry.
    for k in _MAPS: setattr(d,k,dict(getattr(c,k)))
    for k in _MESHES: setattr(d,k,{r:(raw,copy(mesh)) for r,(raw,mesh) in getattr(c,k).items()})
    for k in _SETTINGS: setattr(d,k,deepcopy(getattr(c,k,None)))
    for k in ('resources','parts','notes','fitted_outfits','unfitted_dlc_body_items','project_design','hair_preview_fits'):
        if hasattr(c,k): setattr(d,k,deepcopy(getattr(c,k)))
    d.library=MeshLibrary(c.library.root)
    return d


def build(c, shared, baseline):
    if shared:
        from ftt.characters.shared_bodies import capture, retain_outfits
        from ftt.characters.character_preview import load_pieces
        pieces,_=load_pieces(c,facegen=False,library=c.library,load_textures=False,labels={'Head','Upper body','Left hand','Right hand'})
        return retain_outfits(capture(c,pieces),baseline)
    from ftt.projects.project_characters import capture
    return capture(c)


def start(c, shared, baseline):
    f=Future()
    def run():
        if not f.set_running_or_notify_cancel():return
        try:f.set_result(build(c,shared,baseline))
        except BaseException as e:f.set_exception(e)
    Thread(target=run,name='WorkshopSave',daemon=True).start()
    return f


def entry_for(saved, shared):
    if shared:return saved if any(saved[k] for k in ('sliders','regions','masks')) else None
    return saved if any(saved.get(k) for k in ('individual_body','remove_eyebrows','texture_only','hair','native_facegen','rows','sliders','regions','masks','sculpt','outfit_corrections','face_paint_layers')) else None


def commit(app, world, master, index, collection, key, baseline, saved):
    if app.world is not world or app.game_master is not master or getattr(world,collection).get(key) is not baseline:
        raise ValueError('Project, game data or saved appearance changed during generation. No changes applied; save again.')
    if getattr(app,'master_loading',False):raise ValueError('Game data is being reloaded; save again after loading.')
    for source in index.sources.values():
        stat=source.path.stat()
        if (stat.st_mtime_ns,stat.st_size)!=source.stamp:raise ValueError('Game source changed during generation: '+source.name)
    if collection=='project_characters':
        from ftt.projects.project_npc_characters import is_project,verify
        if is_project(key):saved['name']=verify(world,key,saved)['name']
        from ftt.projects.project_characters import validate
    else:
        from ftt.characters.shared_bodies import validate
    entry=entry_for(saved,collection=='shared_bodies')
    candidate=copy(world);entries=dict(getattr(world,collection))
    if entry is None:entries.pop(key,None)
    else:entries[key]=entry
    setattr(candidate,collection,entries);validate(candidate)
    return app.commit_character_entry(collection,key,entry,'Save '+(key+' shared body' if collection=='shared_bodies' else 'character appearance'))
