"""Collect evidence from the actual published mod, not from the preview alone."""
import hashlib, json, math, zipfile
from pathlib import Path
from core import walk, string
from ftt.projects.project_characters import dec
from mo2_resources import checked_path
from meshes import parse_nif


def geometry(raw):
    mesh=parse_nif(raw)
    vertices=mesh.vertices
    return {'sha256':hashlib.sha256(raw).hexdigest(), 'vertices':len(vertices),
            'triangles':len(mesh.faces), 'bounds':[[min(v[i] for v in vertices) for i in range(3)],
            [max(v[i] for v in vertices) for i in range(3)]] if vertices else None}


def compare(a,b):
    ma,mb=parse_nif(a),parse_nif(b)
    result={'same_bytes':a==b,'same_topology':len(ma.vertices)==len(mb.vertices) and ma.faces==mb.faces}
    if result['same_topology'] and ma.vertices:
        distances=[math.dist(x,y) for x,y in zip(ma.vertices,mb.vertices)]
        result.update(changed_vertices=sum(d>1e-4 for d in distances),max_displacement=max(distances),rms_displacement=math.sqrt(sum(d*d for d in distances)/len(distances)))
    return result


def collect(world,connection,identity,character=None):
    from outfit_playtest import inspect_published
    from ftt.characters.outfit_fit import inventory_body_rows,local_id
    from ftt.characters.character_preview import outfit_for
    from ftt.characters.body_studio import SLIDERS
    report=inspect_published(world,connection,identity)
    saved=world.project_characters[identity];folder=Path(report['folder'])
    plugin=checked_path(folder,report['plugin']).read_bytes()
    # Map original armor IDs to the generated stable local IDs via the draft EDID.
    published={r.id&0xffffff:r for r in walk(plugin) if r.typ=='ARMO'}
    originals={}
    if character is not None:
        for row in inventory_body_rows(character):
            outfit=outfit_for(character,row)
            if outfit: originals[f'{local_id(row):06X}']=(row,outfit)
    source_key=None
    if identity.startswith('project:'):
        source_key=f"falloutnv.esm:{saved['project_design']['base']:06X}"
    source=world.project_characters.get(source_key,{})
    sex='female' if character is not None and character.female else 'male' if character is not None else None
    shared=world.shared_bodies.get(sex,{})
    def settings(d):return {'sliders':{k:v for k,v in d.get('sliders',{}).items() if k in SLIDERS},'regions':d.get('regions',{}),'masks':d.get('masks',[]),'individual_body':d.get('individual_body',False)}
    data={'actor':report['name'],'identity':identity,'plugin':report['plugin'],'enabled':report['enabled'],'prefix':report['prefix'],'reference_local':report['reference_local'],'individual':settings(saved),'template':settings(source),'shared':settings(shared),'outfits':[],'private_body':[],'notes':['Published records and files verified on disk. Runtime equipped item and VFS resolution are not verified.','Geometry comparisons use unposed parsed NIF vertices.']}
    files={report['plugin']:plugin}
    for name,local,path in report['outfits']:
        raw=checked_path(folder,path).read_bytes();files[path]=raw
        eid=string(published[local].fields().get('EDID',b''));suffix=eid.rsplit('_',1)[-1]
        item={'name':name,'local_id':f'{local:06X}','editor_id':eid,'path':path,'geometry':geometry(raw),'comparisons':{}}
        if suffix in originals:
            row,outfit=originals[suffix];item['source_armor']={'owner':row.owner,'local_id':f'{row.object_id:06X}','path':outfit.path}
            candidates={}
            try:candidates['source_asset']=character.library.read_asset(outfit.path)
            except (OSError,ValueError) as e:item['source_asset_error']=str(e)
            if outfit.path in shared.get('outfit_assets',{}):candidates['shared_outfit']=dec(shared['outfit_assets'][outfit.path])
            template_path=next((p for p in source.get('assets',{}) if p.endswith('/outfit_'+suffix.lower()+'.nif')),None)
            if template_path:candidates['template_outfit']=dec(source['assets'][template_path])
            for label,other in candidates.items():
                try:item['comparisons'][label]=compare(raw,other)
                except (ValueError,OSError) as e:item['comparisons'][label]={'error':str(e)}
                if label!='source_asset':files[f'comparison/{label}/{suffix}.nif']=other
        data['outfits'].append(item)
    for path in report['body_paths']:
        raw=checked_path(folder,path).read_bytes();files[path]=raw;data['private_body'].append({'path':path,'geometry':geometry(raw)})
    return data,files


def write_bundle(path,data,files):
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('report.json',json.dumps(data,indent=2))
        for name,raw in files.items():z.writestr(name,raw)
