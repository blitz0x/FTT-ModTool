"""Explicit, scoped reproduction archive. No saves, logs or whole game archives."""
from pathlib import Path
from datetime import datetime,timezone
from uuid import uuid4
import hashlib
import zipfile
import os

from debug_dump import character_geometry,write_json
from meshes import normalize,model_path
from ftt.projects.project_characters import draft,enc
from neck_diagnostics import report


def project_fragment(world,meta):
    key=meta['key'];sex='female' if meta['female'] else 'male'
    paths={normalize(r[1]) for r in meta['resources'] if r[1]}
    if meta.get('outfit_path'):paths.add(normalize(meta['outfit_path']))
    global_entry=world.get('shared_bodies',{}).get(sex)
    selected={}
    if global_entry:
        selected={k:v for k,v in global_entry.items() if k not in ('outfit_assets','outfit_report')}
        selected['outfit_assets']={p:v for p,v in global_entry.get('outfit_assets',{}).items() if normalize(p) in paths}
    return {'project_characters':{key:world['project_characters'][key]} if key in world.get('project_characters',{}) else {},'shared_bodies':{sex:selected} if selected else {}}


def write_repro(folder,world,snapshot,metadata,control):
    meta,_,c,outfit=snapshot
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    target=folder/f'FTT-Neck-Repro-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{uuid4().hex[:8]}.zip'
    tmp=target.with_suffix('.partial')
    try:
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as z:
            control.stage('Capturing selected character and global fit settings…')
            write_json(z,'manifest.json',dict(metadata,character=meta['key'],outfit=meta['outfit'],note='Selected-character reproduction fragment, not a standalone playable project. Full project can be shared separately.'))
            write_json(z,'project-fragment.json',project_fragment(world,meta))
            write_json(z,'workshop-draft.json',draft(c))
            write_json(z,'npc-record-fields.json',[[tag,enc(raw)] for tag,raw in c.parts])
            geometry=character_geometry(snapshot,world,control)
            write_json(z,'character-geometry.json',geometry)
            write_json(z,'neck-boundary.json',report(geometry))
            paths=set();morphs=set()
            for r in list(c.resources)+list(getattr(c,'original_resources',())):
                if r.kind=='model' and r.label.split(' mesh')[0] in ('Head','Upper body','Left hand','Right hand'):
                    p=model_path(r.path);paths.add(p)
                    if r.label.startswith('Head') and p.endswith('.nif'):morphs.update((p[:-4]+'.tri',p[:-4]+'.egm'))
            if outfit:paths.add(model_path(outfit.path))
            rows=[];total=0
            for path in sorted(paths|morphs):
                control.stage('Collecting source mesh: '+Path(path).name+'…')
                row={'path':path}
                try:
                    raw=c.library.read_asset(path)
                    if total+len(raw)>128*1024*1024:raise ValueError('Source mesh collection exceeds 128 MiB budget')
                    z.writestr('source-assets/'+path,raw);total+=len(raw)
                    row.update(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
                except (ValueError,OSError) as exc:row['error']=str(exc)
                rows.append(row)
            write_json(z,'source-assets.json',rows)
            z.writestr('README.txt','FTT selected character neck reproduction. Includes saved character data, selected global outfit, unsaved Workshop draft, NPC fields, available source meshes and head morph inputs, and diagnostic geometry. Missing source files and geometry errors are reported. No full game files, logs, saves or other NPCs are collected. Review before sharing: source assets may be subject to third-party licenses. This is not an installable mod or complete project.\n')
        control.stage('Finishing neck reproduction archive…',commit=True);os.replace(tmp,target)
        return target
    finally:tmp.unlink(missing_ok=True)
