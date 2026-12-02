"""Per-user project library. Organization never moves or deletes project files."""
from pathlib import Path
import os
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
