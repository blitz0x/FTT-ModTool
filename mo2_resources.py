"""Ownership-checked resource publication. Never replace unowned files."""
import hashlib
import json
import os
import re
import stat
import tempfile
import shutil
from pathlib import Path, PurePosixPath


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def asset_name(name):
    if not isinstance(name,str) or name!=name.lower():raise ValueError('Invalid resource path')
    p=PurePosixPath(name)
    mesh_ok=len(p.parts)>=2 and p.parts[0] in ('meshes','textures') and p.suffix in ('.dds','.nif','.tri','.egm','.egt')
    pbr_ok=len(p.parts)>=3 and p.parts[:2]==('textures','pbr') and p.suffix=='.toml'
    voice_ok=len(p.parts)==5 and p.parts[:2]==('sound','voice') and (p.parts[2].endswith('.esp') or (p.parts[2]=='falloutnv.esm' and re.fullmatch(r'fttvoice_[0-9a-f]{32}',p.parts[3]))) and p.suffix in ('.wav','.lip')
    if str(p)!=name or not (mesh_ok or voice_ok or pbr_ok):
        raise ValueError('Invalid resource path: '+name)
    for part in p.parts:
        if part in ('.','..') or part[-1] in ' .' or re.search(r'[<>:"\\|?*\x00-\x1f]',part) or re.fullmatch(r'(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])',part.split('.')[0],re.I):
            raise ValueError('Unsafe resource path: '+name)
    return p


def checked_path(folder,name):
    """Reject symlinks, junctions, reparse points and ambiguous case aliases."""
    p=folder
    for part in (name.split('/') if isinstance(name,str) else name.parts):
        if p.is_dir():
            matches=[x.name for x in p.iterdir() if x.name.casefold()==part.casefold()]
            if matches and (len(matches)!=1 or matches[0]!=part):raise ValueError('Conflicting filename casing: '+str(p/part))
        p=p/part
        try:info=p.lstat()
        except FileNotFoundError:continue
        if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400:raise ValueError('Unsafe mod file path: '+str(p))
        if p.name!=part:raise ValueError('Unsafe path')
    return p


def owned_assets(owner):
    assets=owner.get('assets',{})
    if not isinstance(assets,dict):raise ValueError('Invalid resource ownership manifest')
    for p,h in assets.items():
        asset_name(p)
        if not isinstance(h,str) or not re.fullmatch('[0-9a-f]{64}',h):raise ValueError('Invalid resource ownership manifest')
    return assets


def verify_assets(folder,owner,allow_missing=False):
    verified=set()
    for name,expected in owned_assets(owner).items():
        p=checked_path(folder,name)
        if not p.exists() and allow_missing:continue
        if not p.is_file() or digest(p)!=expected:raise ValueError('Published resource missing or changed externally: '+name)
        verified.add(name)
    return verified


def install(folder,plugin,staged,assets,owner,stage,edid,*,export_selection=None,scope=None,restoration_epochs=None,character_restorations=None,project_revision=None,activation_files=None,transition_archive=None,startup_quest=None,track_startup=False,texture_packs=None,pack_operations=()):
    """Stage all bytes first; roll back touched files on ordinary I/O failures.
    Preserve unknown files, including MO2 metadata. Remove only tracked stale assets.
    """
    checked_path(folder.parent,folder.name)
    checked_path(folder,plugin);checked_path(folder,'.nvfmt-owner.json')
    old=owned_assets(owner);verified=verify_assets(folder,owner,allow_missing=True)
    previous=folder/plugin
    if transition_archive is not None:
        old_plugin=owner.get('plugin')
        if old_plugin!=edid+'.esm' or plugin!=edid+'.esp' or owner.get('world')!=edid:
            raise ValueError('Unsupported plugin identity transition.')
        previous=checked_path(folder,old_plugin)
        if not previous.is_file() or digest(previous)!=owner.get('sha256'):
            raise ValueError('Previous plugin was changed externally.')
        if (folder/plugin).exists():raise ValueError('Unowned destination plugin already exists.')
        archive_root=folder.parent.parent
        if transition_archive.parent!=archive_root/'ftt-previous-builds' or transition_archive.exists():
            raise ValueError('Invalid previous build archive path.')
        checked_path(archive_root,'ftt-previous-builds/'+transition_archive.name)
    if previous.exists() and (not owner or digest(previous)!=owner.get('sha256')):raise ValueError('Published plugin was changed externally; refusing to overwrite it.')
    new={}
    for name,raw in assets.items():
        asset_name(name);dest=checked_path(folder,name)
        if dest.exists() and name not in old:raise ValueError('Unowned resource already exists: '+name)
        new[name]=hashlib.sha256(raw).hexdigest()
    marker=folder/'.nvfmt-owner.json';dest=folder/plugin
    manifest={'world':edid,'plugin':plugin,'sha256':digest(staged),'assets':new}
    if track_startup:manifest['startup_quest']=startup_quest
    if texture_packs is not None:manifest['texture_packs']=list(texture_packs)
    if export_selection is not None:manifest['export_selection']=export_selection
    if scope is not None:manifest['scope']=scope
    if project_revision is not None:manifest['project_revision']=project_revision
    if restoration_epochs is not None:manifest['restoration_epochs']=restoration_epochs
    if character_restorations is not None:manifest['character_restorations']=character_restorations
    prepared=stage/'prepared';prepared.mkdir()
    changed={name for name,h in new.items() if name not in verified or old.get(name)!=h}
    for name,raw in assets.items():
        if name not in changed:continue
        p=prepared/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
    marker_stage=stage/'owner.json';marker_stage.write_text(json.dumps(manifest,indent=2),encoding='utf8')
    operations=list(pack_operations)+[(checked_path(folder,name),prepared/name) for name in new if name in changed]
    operations.extend((checked_path(folder,name),None) for name in old if name not in new)
    operations.extend([(dest,staged),(marker,marker_stage)])
    if transition_archive is not None:
        # Archive the verified old plugin, resources and activation files in the
        # same journal as the replacement. Never alter or remove game saves.
        sources=[(previous.name,previous),('.nvfmt-owner.json',marker)]
        sources.extend((name,checked_path(folder,name)) for name in old)
        sources.extend(('activation/'+target.name,target) for target in (activation_files or {}) if target.is_file())
        for i,(name,source) in enumerate(sources):
            copy=stage/('previous-'+str(i));shutil.copy2(source,copy)
            operations.append((checked_path(transition_archive,name),copy))
        operations.append((previous,None))
    # Native playtest activation files participate in the same rollback journal.
    # The caller supplies checked paths inside the owned test home, not game Data.
    for i,(target,text) in enumerate((activation_files or {}).items()):
        if target.parent!=folder.parent.parent:raise ValueError('Activation file outside test home.')
        checked_path(target.parent,target.name)
        source=stage/('activation-'+str(i));source.write_text(text,encoding='utf-8',newline='\n')
        operations.append((target,source))
    apply_operations(operations,stage.parent,folder.parent)
    return len(new),len(set(old)-set(new))


def apply_operations(operations,backup_parent,boundary):
    """Rollback journal for staged replacements, including native activation files."""
    # Preflight parent directories and file types before touching the installation.
    for p,_ in operations:
        if p.exists() and not p.is_file():raise ValueError('Mod path is not a file: '+str(p))
        for parent in p.parents:
            if parent==boundary:break
            if parent.exists() and not parent.is_dir():raise ValueError('Mod path is not a directory: '+str(parent))
    backup=Path(tempfile.mkdtemp(prefix='nvfmt-rollback-',dir=backup_parent));changes=[];created=[]
    def mkdirs(p):
        missing=[]
        while not p.exists():missing.append(p);p=p.parent
        for d in reversed(missing):d.mkdir();created.append(d)
    try:
        # Leave a readable mapping for manual recovery if the process is interrupted.
        (backup/'journal.json').write_text(json.dumps([dict(target=str(p),backup=str(backup/str(i)),existed=p.exists(),replacement=src is not None) for i,(p,src) in enumerate(operations)],indent=2),encoding='utf-8')
        for i,(p,src) in enumerate(operations):
            if src is None and not p.exists():continue
            mkdirs(p.parent);saved=backup/str(i) if p.exists() else None
            if saved is not None:os.replace(p,saved)
            changes.append((p,saved))
            if src is not None:os.replace(src,p)
    except Exception as original:
        errors=[]
        for p,saved in reversed(changes):
            try:
                if saved is not None:os.replace(saved,p)
                else:p.unlink(missing_ok=True)
            except OSError as exc:errors.append((str(p),str(saved) if saved else None,str(exc)))
        for d in reversed(created):
            try:d.rmdir()
            except OSError:pass
        if errors:
            try:(backup/'recovery.json').write_text(json.dumps(errors,indent=2),encoding='utf8')
            except OSError:pass
            raise RuntimeError(f'Publish failed and rollback was incomplete. Do not launch. Recovery files: {backup}') from original
        shutil.rmtree(backup,ignore_errors=True)
        raise
    shutil.rmtree(backup,ignore_errors=True)

