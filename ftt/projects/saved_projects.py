"""Per-user project library and explicit, confirmed project deletion."""
from pathlib import Path
import os
import stat
import sqlite3
from preferences import read_settings, update_settings
from ftt.projects.project_start import default_folder
from startup_paths import recent_projects


def key(path):return os.path.normcase(str(Path(path).expanduser().resolve()))


def metadata(prefs):
    data=read_settings(prefs).get('saved_project_library',{})
    if not isinstance(data,dict):return {}
    return {k:v for k,v in data.items() if isinstance(k,str) and isinstance(v,dict)}


def register(prefs,path,**changes):
    data=metadata(prefs);p=key(path);new={**data.get(p,{}),**changes}
    if p in data and data[p]==new:return
    data[p]=new;update_settings(prefs,saved_project_library=data)


def discover(prefs,active=None):
    paths={};meta=metadata(prefs)
    def add(p):
        try:
            p=Path(p).expanduser().resolve()
            if p.name.lower().endswith(('.ftt','.nvfw.json')):paths[key(p)]=p
        except (OSError,ValueError,TypeError):pass
    for p in meta:add(p)
    for p in recent_projects(prefs):add(p)
    if active:add(active)
    # Bound recursive discovery, and do not follow symlinked directories.
    count=0
    for folder,dirs,files in os.walk(default_folder(prefs),followlinks=False):
        dirs[:]=sorted(d for d in dirs if not d.startswith('.'))
        count+=1
        for name in sorted(files):
            if not name.startswith('.') and name.lower().endswith(('.ftt','.nvfw.json')):add(Path(folder)/name)
            if len(paths)>=3000:break
        if count>=500 or len(paths)>=3000:break
    rows=[]
    for k,p in paths.items():
        info=meta.get(k,{})
        try:stat=p.stat();exists=p.is_file();mtime=stat.st_mtime;size=stat.st_size
        except OSError:exists=False;mtime=0;size=0
        rows.append(dict(path=p,group=str(info.get('group','')),favorite=bool(info.get('favorite',False)),exists=exists,mtime=mtime,size=size))
    return sorted(rows,key=lambda r:(not r['favorite'],r['group'].casefold(),-r['mtime'],r['path'].name.casefold()))


def deletion_stamp(path):
    """Identity of the exact save reviewed by the user, or None if missing."""
    try:s=Path(path).lstat()
    except FileNotFoundError:return None
    if not stat.S_ISREG(s.st_mode):raise ValueError('Only regular project files can be deleted.')
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def _same_file(a,b):
    if key(a)==key(b):return True
    try:return Path(a).samefile(b)
    except (OSError,ValueError):return False


def check_deletion(prefs,path,active=None,protected=()):
    p=Path(path).expanduser().absolute()
    if not p.name.lower().endswith(('.ftt','.nvfw.json')):raise ValueError('Choose an FTT project file.')
    if p.is_symlink():raise ValueError('Symbolic links cannot be deleted from Project Library.')
    if active and _same_file(p,active):raise ValueError('Open another project before deleting this one.')
    if any(q and _same_file(p,q) for q in protected):raise ValueError('Recovery and settings files cannot be deleted from Project Library.')
    if p.parent.resolve()==Path(prefs).parent.resolve() and p.name.casefold().startswith('session.'):
        raise ValueError('Session recovery files cannot be deleted from Project Library.')
    if any(Path(str(p)+suffix).exists() for suffix in ('-journal','-wal','-shm')):
        raise ValueError('This project has a database journal or is in use. Close other editors and reopen the project before deleting it.')
    return deletion_stamp(p)


def delete_project(prefs,path,*,expected,active=None,protected=()):
    """Delete one confirmed save or forget a missing entry; never remove folders."""
    p=Path(path).expanduser().absolute()
    if check_deletion(prefs,p,active,protected)!=expected:
        raise OSError('The selected project changed during confirmation. Refresh and try again.')
    if expected is not None:
        # Recovery containers can have the same .ftt extension as projects.
        from project_store import is_container, _check
        if is_container(p):
            db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)
            try:_check(db,'project')
            except (ValueError,sqlite3.Error) as exc:raise ValueError('Only recognized project containers can be deleted here, not recovery or other databases.') from exc
            finally:db.close()
        if check_deletion(prefs,p,active,protected)!=expected:
            raise OSError('The selected project changed during verification. Refresh and try again.')
        p.unlink()
    canonical=key(p);data=metadata(prefs)
    def matches(q):
        try:return key(q)==canonical
        except (OSError,ValueError,RuntimeError):return False
    data={k:v for k,v in data.items() if not matches(k)}
    recent=[str(q) for q in recent_projects(prefs) if not matches(q)]
    try:update_settings(prefs,saved_project_library=data,recent_projects=recent)
    except OSError as exc:
        if expected is not None:raise OSError('Project file deleted, but library settings could not be updated. Refresh and remove the missing entry.') from exc
        raise
    return expected is not None
