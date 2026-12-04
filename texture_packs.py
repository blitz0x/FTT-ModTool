"""Immutable local texture sources and ordered native deployments.
Project stores only pack IDs, never unedited third-party texture bytes.
"""
import json, os, re, shutil, stat, tempfile, uuid, zipfile
from pathlib import Path, PurePosixPath
from mo2_resources import checked_path, asset_name, digest
from ftt.materials.texture_import import MAX_TEXTURE_BYTES

PREFIX='FTT Texture Pack - '
MARKER='.ftt-texture-pack.json'
MAX_TOTAL=64*1024**3


def validate_ids(ids):
    if not isinstance(ids,list) or any(not isinstance(n,str) or not re.fullmatch(r'FTT Texture Pack - [a-zA-Z0-9 _-]{1,70} - [0-9a-f]{12}',n) for n in ids) or len(set(ids))!=len(ids):
        raise ValueError('Invalid project texture pack list.')
    return ids


def library_root():
    from nvforever_install import normal_home
    home=normal_home();return checked_path(home,'ftt-texture-packs')


def safe(p):
    s=p.lstat()
    if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:raise ValueError('Linked texture pack path: '+str(p))
    return p


def texture_path(name):
    # A single wrapper / Data folder is accepted; never extract arbitrary files.
    name=name.replace('\\','/')
    parts=name.split('/')
    if any(p in ('','..','.') or ':' in p for p in parts):raise ValueError('Unsafe archive entry: '+name)
    lowered=[p.lower() for p in parts]
    if 'textures' not in lowered:return None,None
    i=lowered.index('textures');key='/'.join(lowered[i:]);suffix=PurePosixPath(key).suffix
    if suffix!='.dds' and not (key.startswith('textures/pbr/') and suffix=='.toml'):return None,None
    asset_name(key)
    if key.startswith('textures/ftt_variants/'):raise ValueError('Reserved project texture path: '+key)
    return '/'.join(parts[:i]),key


def import_pack(source,root=None,control=None):
    source=Path(source);root=Path(root) if root is not None else library_root()
    if not source.exists():raise ValueError('Texture pack not found.')
    safe(source)
    if source.is_dir() and (root.resolve().is_relative_to(source.resolve()) or source.resolve().is_relative_to(root.resolve())):raise ValueError("Choose a pack outside the ModTool library; use Add selected for existing packs.")
    for p in (root,*root.parents):
        if p.exists():safe(p)
    root.mkdir(parents=True,exist_ok=True)
    label=re.sub(r'[^a-zA-Z0-9 _-]','_',source.stem if source.is_file() else source.name).strip(' _-')[:70] or 'Textures'
    name=PREFIX+label+' - '+uuid.uuid4().hex[:12]
    with tempfile.TemporaryDirectory(prefix='.import-',dir=root) as tmp:
        stage=Path(tmp)/'pack';stage.mkdir();files={};prefixes=set();total=0
        def add(path,size,reader):
            nonlocal total
            prefix,key=texture_path(path)
            if key is None:return
            if key in files:raise ValueError('Duplicate texture path (choose one extracted variant): '+key)
            prefixes.add(prefix)
            if len(prefixes)>1:raise ValueError('Multiple texture roots found. Extract the archive and choose one texture variant folder.')
            limit=MAX_TEXTURE_BYTES if key.endswith('.dds') else 1024*1024
            total+=size
            if not 0<size<=limit or total>MAX_TOTAL:raise ValueError('Texture pack size limit exceeded: '+key)
            if control:control.stage('Importing '+key)
            dest=stage/key;dest.parent.mkdir(parents=True,exist_ok=True)
            with reader() as f, dest.open('wb') as out:
                header=f.read(128)
                if key.endswith('.dds') and (len(header)<128 or header[:4]!=b'DDS '):raise ValueError('Invalid DDS header: '+key)
                out.write(header);remaining=size-len(header)
                while remaining>0:
                    chunk=f.read(min(1024*1024,remaining))
                    if not chunk:raise ValueError('Truncated texture: '+key)
                    out.write(chunk);remaining-=len(chunk)
                if f.read(1):raise ValueError('Texture size changed: '+key)
            files[key]=digest(dest)
        if source.is_dir():
            # Selecting the textures directory itself is supported.
            for folder,dirs,names in os.walk(source,followlinks=False):
                for d in dirs:safe(Path(folder)/d)
                for n in names:
                    p=safe(Path(folder)/n);rel=p.relative_to(source).as_posix()
                    if source.name.lower()=='textures':rel='textures/'+rel
                    add(rel,p.stat().st_size,lambda p=p:p.open('rb'))
        elif source.suffix.lower()=='.zip':
            with zipfile.ZipFile(source) as z:
                for info in z.infolist():
                    if info.is_dir():continue
                    if stat.S_ISLNK(info.external_attr>>16):raise ValueError('Linked archive entry: '+info.filename)
                    add(info.filename,info.file_size,lambda info=info:z.open(info))
        else:raise ValueError('Choose a ZIP or an extracted texture pack folder.')
        if not any(p.endswith('.dds') for p in files):raise ValueError('No loose DDS textures found. Extract archives or select the installed texture folder.')
        (stage/MARKER).write_text(json.dumps({'name':name,'files':files,'label':label},indent=2),encoding='utf8')
        if control:control.stage('Saving texture pack library entry…',commit=True)
        os.rename(stage,root/name)
    return name


def manifest(folder,verify=False):
    folder=safe(Path(folder));validate_ids([folder.name])
    p=checked_path(folder,MARKER)
    if not p.is_file():raise ValueError('Not a ModTool texture pack: '+folder.name)
    obj=json.loads(p.read_text(encoding='utf8'))
    if obj.get('name')!=folder.name or not isinstance(obj.get('files'),dict) or not obj['files']:raise ValueError('Invalid texture pack manifest: '+folder.name)
    for path,h in obj['files'].items():
        _,key=texture_path(path)
        if key!=path or not re.fullmatch('[a-f0-9]{64}',h):raise ValueError('Invalid texture pack manifest path.')
        if verify:
            f=checked_path(folder,path)
            if not f.is_file() or digest(f)!=h:raise ValueError('Texture pack file missing or modified: '+path)
    if verify:
        actual=set()
        for d,dirs,files in os.walk(folder,followlinks=False):
            for n in dirs:safe(Path(d)/n)
            for n in files:actual.add(safe(Path(d)/n).relative_to(folder).as_posix())
        if actual!=set(obj['files'])|{MARKER}:raise ValueError('Unexpected files in texture pack: '+folder.name)
    return obj


def roots(ids,root=None):
    validate_ids(ids)
    if not ids:return []
    root=Path(root) if root is not None else library_root()
    result=[]
    for n in ids:
        folder=checked_path(root,n)
        if not folder.is_dir():raise ValueError('Missing texture pack: '+n+' — restore it in the Texture Packs library.')
        result.append(folder)
    return result


def catalog(ids,root=None):
    result={}
    for folder in roots(ids,root):
        for path in manifest(folder)['files']:
            result[path]=folder
    return result


def is_managed(folder):
    if not folder.name.startswith(PREFIX) or not (folder/MARKER).is_file():return False
    manifest(folder);return True


def prepare_deploy(ids,mods,stage,control=None,root=None):
    """Stage complete pack copies for the same rollback journal as the plugin."""
    operations=[]
    for src in roots(ids,root):
        meta=manifest(src,verify=True);dest=checked_path(mods,src.name)
        if dest.exists():
            if manifest(dest,verify=True)!=meta:raise ValueError('Installed texture pack differs: '+dest.name)
            continue
        pending=stage/'texture-packs'/src.name;pending.mkdir(parents=True)
        for name in meta['files']:
            if control:control.stage('Installing texture pack: '+name)
            p=pending/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(checked_path(src,name),p)
        shutil.copyfile(src/MARKER,pending/MARKER);manifest(pending,verify=True)
        operations.extend((checked_path(dest,name),pending/name) for name in [*meta['files'],MARKER])
    return operations


def rows_for_home(home):
    """NVForever live launcher list is mod-order.txt (highest priority first).
    Fall back to ModTool's old modlist.txt only when no live file exists.
    """
    path=checked_path(home,'mod-order.txt');old=checked_path(home,'modlist.txt')
    path=path if path.is_file() else old
    if not path.is_file():return []
    rows=path.read_text(encoding='utf-8-sig').splitlines()
    if any(r.strip() and r.strip()[0] not in '+-#;' for r in rows):
        # Earlier launcher format: low priority first, '*' on, bare off.
        converted=[]
        for r in reversed(rows):
            t=r.strip()
            if not t or t.startswith(('#',';','%')):continue
            if t.startswith('='):raise ValueError('Open the launcher and Apply its mod order to upgrade the old lock format first.')
            converted.append(('+' if t.startswith('*') else '-')+t.lstrip('*'))
        return converted
    return rows


def ordered_rows(rows,project,packs,enabled=True,isolated=False,stale=()):
    validate_ids(packs)
    def key(row):return row.strip()[1:].strip().casefold() if row.strip().startswith(('+','-')) else None
    if isolated:
        return [('+' if enabled else '-')+project]+['+'+n for n in reversed(packs)]+['-'+n for n in stale if n not in packs]
    if enabled and packs:
        names={n.casefold() for n in [project,*packs]}
        # Put the project and its selected base packs at highest priority.
        return ['+'+project]+['+'+n for n in reversed(packs)]+[r for r in rows if key(r) not in names]
    from nvforever_install import update_rows
    return update_rows(rows,{project.casefold()},project,'+' if enabled else '-',prefixes='+-')


SKIP_DIRS=set('meshes textures sound music video menus interface scripts facegen shaders lodsettings trees materials distantlod lsdata fomod meta optional docs source __macosx target'.split())

def mod_folders(mods):
    return {p.name.casefold():p for p in sorted(mods.iterdir(),key=lambda p:p.name.casefold()) if p.is_dir() and not p.name.startswith('.') and p.name.casefold() not in SKIP_DIRS}

def include_unlisted(rows,mods):
    named={r.strip()[1:].strip().casefold() for r in rows if r.strip().startswith(('+','-'))}
    return ['+'+p.name for k,p in reversed(list(mod_folders(mods).items())) if k not in named]+list(rows)

def engine_layer_args(home):
    mods=checked_path(home,'mods')
    if not mods.is_dir():return []
    rows=rows_for_home(home)
    folders=mod_folders(mods)
    if not rows and not (home/'mod-order.txt').is_file() and not (home/'modlist.txt').is_file():
        return []  # engine's default, when no profile has been configured
    args=[];seen=set()
    for row in reversed(include_unlisted(rows,mods)):
        if not row.strip().startswith('+'):continue
        name=row.strip()[1:].strip();p=folders.get(name.casefold())
        if not p or name.casefold() in seen:continue
        seen.add(name.casefold());safe(p);content=p/'Data';p=safe(content) if content.is_dir() else p;args.extend(['--mod-layer',str(p.resolve())])
    if not args and folders:
        # Without any flag the engine loads *all* folders. Explicit empty layer.
        empty=checked_path(home,'ftt-empty-mod-layer');empty.mkdir(exist_ok=True)
        if any(empty.iterdir()):raise ValueError('Empty mod layer is not empty.')
        args=['--mod-layer',str(empty.resolve())]
    return args
