"""Project identity and safe new-project paths, independent of authoring workflows."""
import re
import uuid
from pathlib import Path
from preferences import read_settings


def default_folder(prefs):
    value=read_settings(prefs).get('project_saves_folder')
    return Path(value if isinstance(value,str) and value.strip() and '\x00' not in value else Path.home()/'Documents'/'FTT ModTool'/'Projects').expanduser()


def project_path(name, folder):
    name=name.strip()
    if not name or name in ('.','..') or name.endswith('.') or len(name)>100 or re.search(r'[<>:"/\\|?*\x00-\x1f]',name):
        raise ValueError('Enter a project name (1–100 characters, without file-name symbols).')
    if name.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}:
        raise ValueError('Choose a different project name; Windows reserves this name.')
    if not str(folder).strip():raise ValueError('Choose a project saves folder.')
    return Path(folder).expanduser().resolve()/(name+'.ftt')


def blank_world(name='Untitled project'):
    from core import World
    prefix=re.sub(r'[^A-Za-z0-9_]', '', name)[:30] or 'Project'
    return World(name=name,edid='FTT_'+prefix+'_'+uuid.uuid4().hex[:8],size=1,relief=0,
                 draft_anchor=True,export_exclusions=['location:0'])


def implicit_exclusions(world):
    return {f'location:{slot}' for slot,data in [(world.world_slot,vars(world)),*((int(k),v) for k,v in world.other_worlds.items())] if data.get('draft_anchor')}


def is_pristine(world):
    from narrative import populated
    return (world.draft_anchor and world.name=='Untitled project' and not world.other_worlds and not world.interiors and not world.objects
            and not populated(world) and not any(getattr(world,k) for k in ('project_characters','shared_bodies','original_areas','record_registry','custom_records','variant_assets','global_textures','texture_packs','pbr_materials')))
