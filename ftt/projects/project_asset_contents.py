"""Metadata-only view of the actual mod payload, not the personal library."""
from pathlib import PurePosixPath
from ftt.materials.pbr_materials import stem
from asset_variants import items
from world_records import decode
from core import string


def rows(world):
    owned={}
    result=[]
    for key,item in sorted(items(world).items()):
        paths=item['variant_colors']
        owned.update({stem(path):key for path in paths})
        result.append(('variant:'+key,string(decode(key,item)[2]['EDID']),'Asset variant',f'{len(paths)} texture slot(s) · Project-owned'))
    for key,entry in sorted(world.pbr_materials.items()):
        path=entry['diffuse'];channels=(['Base Color'] if 'albedo' in entry else [])+[{'orm':'ORM','normal':'Normal','height':'Height'}[role] for role in sorted(entry['maps'])]
        kind='Variant texture' if key in owned else 'Modified texture' if 'albedo' in entry else 'PBR material'
        title=PurePosixPath(path.replace('\\','/')).name
        detail=' + '.join(channels)+' · '+path
        if entry.get('paint_layers'):detail+=f" · {len(entry['paint_layers']['layers'])} editable layer(s)"
        result.append(('material:'+key,title,kind,detail))
    for path in sorted(world.global_textures):
        result.append(('global:'+path,PurePosixPath(path).name,'Global texture',path+' · Shared replacement'))
    return tuple(result),owned
