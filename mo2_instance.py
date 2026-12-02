"""Resolve MO2's actual named instance and safely enable an owned development build offline."""
from branding import PLUGIN_AUTHORS
from pathlib import Path
import configparser, os, subprocess, csv, tempfile, time, hashlib, re
from urllib.parse import unquote
from dataclasses import replace
from core import HEADER, fields, string


def discover(connection, local=None):
    exe=Path(connection.executable)
    name=connection.instance.strip()
    if not name or name.casefold()=='portable':
        root=exe.parent
    else:
        if name in ('.','..') or any(c in name for c in '/\\:'):raise ValueError('Invalid instance name.')
        local=local or os.environ.get('LOCALAPPDATA')
        if not local:raise ValueError('LOCALAPPDATA is unavailable.')
        root=Path(local)/'ModOrganizer'/name
    ini=root/'ModOrganizer.ini'
    if not ini.is_file():raise ValueError(f'Instance configuration not found: {ini}. Check the instance name; do not use installation-folder defaults for a global instance.')
    cfg=configparser.ConfigParser(interpolation=None,strict=False);cfg.read(ini,encoding='utf-8-sig')
    def get(section,key,default=''):
        val=cfg.get(section,key,fallback=default).strip().strip('"')
        if val.startswith('@ByteArray(') and val.endswith(')'):val=val[11:-1]
        return val.replace('\\\\','\\').replace('\\','/')
    def path(raw,base):
        raw=raw.replace('%BASE_DIR%',str(base));p=Path(raw)
        return (p if p.is_absolute() else base/p).resolve()
    game=get('General','gameName').casefold()
    if game and 'new vegas' not in game and 'newvegas' not in game and game not in ('falloutnv','fnv'):
        raise ValueError('This MO2 instance does not appear to manage Fallout: New Vegas.')
    base=path(get('Settings','base_directory') or str(root),root)
    mods=path(get('Settings','mod_directory') or 'mods',base)
    profiles=path(get('Settings','profiles_directory') or 'profiles',base)
    selected=get('General','selected_profile') or 'Default'
    if selected in ('.','..') or any(c in selected for c in '/\\:'):raise ValueError('Unsupported selected profile value: '+selected)
    profile=profiles/selected
    resolved=replace(connection,mods=str(mods),profile=str(profile),instance='' if name.casefold()=='portable' else name)
    resolved.validate();return resolved,ini



def configured_executables(ini):
    """Read the QSettings customExecutables array without changing MO2's INI."""
    cfg=configparser.ConfigParser(interpolation=None,strict=False)
    with Path(ini).open(encoding='utf-8-sig') as f:cfg.read_file(f)
    section=next((s for s in cfg.sections() if s.casefold()=='customexecutables'),None)
    if not section:return []
    def value(raw):
        raw=raw.strip().strip('"')
        if raw.startswith('@ByteArray(') and raw.endswith(')'):raw=raw[11:-1]
        return raw
    entries={}
    for key,raw in cfg.items(section):
        match=re.fullmatch(r'(\d+)[\\/](title|binary|workingdirectory|arguments)',unquote(key),re.I)
        if match:entries.setdefault(int(match[1]),{})[match[2].lower()]=value(raw)
    size=cfg.getint(section,'size',fallback=max(entries,default=0))
    return [entries[i] for i in sorted(entries) if 1<=i<=size and entries[i].get('title') and not entries[i]['title'].startswith('-')]


def select_executable(entries, preferred):
    """Preserve a valid selection; otherwise only choose an unambiguous NVForever match."""
    matches=[e for e in entries if e['title'].casefold()==preferred.casefold()]
    if len(matches)==1:return matches[0]['title']
    def normalized(s):return re.sub(r'[^a-z0-9]','',s.casefold())
    binary=[e for e in entries if normalized(e.get('binary','').replace('\\','/').rsplit('/',1)[-1])=='nvforeverexe']
    if len(binary)==1:return binary[0]['title']
    if len(binary)>1:return ''
    named=[e for e in entries if 'nvforever' in normalized(e['title'])]
    return named[0]['title'] if len(named)==1 else ''


def validate_executable(entries,title):
    matches=[e for e in entries if e['title']==title]
    if len(matches)!=1:raise ValueError('Select the NVForever launcher from the MO2 executable dropdown. No unique registered executable is selected.')
    return matches[0]

def organizer_pids():
    if os.name!='nt':return []
    r=subprocess.run(['tasklist','/FO','CSV','/NH'],capture_output=True,text=True,errors='replace',check=True,timeout=10,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return [int(row[1]) for row in csv.reader(r.stdout.splitlines()) if len(row)>1 and row[0].casefold()=='modorganizer.exe']


def require_closed():
    if organizer_pids():raise ValueError('MO2 is still running. Close it before changing its profile; no profile files were modified.')


def close_organizer():
    """Request normal window closure, never terminate a process."""
    pids=organizer_pids()
    if not pids:return
    if len(pids)!=1:raise ValueError('More than one MO2 process is running. Close them normally first.')
    import ctypes
    from ctypes import wintypes
    u=ctypes.WinDLL('user32',use_last_error=True)
    cbtype=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    u.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    u.IsWindowVisible.argtypes=[wintypes.HWND];u.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    u.PostMessageW.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
    u.EnumWindows.argtypes=[cbtype,wintypes.LPARAM]
    windows=[]
    @cbtype
    def visit(hwnd,_):
        pid=wintypes.DWORD();u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid));buf=ctypes.create_unicode_buffer(1024)
        if pid.value in pids and u.IsWindowVisible(hwnd):
            u.GetWindowTextW(hwnd,buf,len(buf))
            if 'mod organizer' in buf.value.casefold():windows.append(hwnd)
        return True
    u.EnumWindows(visit,0)
    if len(windows)!=1 or not u.PostMessageW(windows[0],0x0010,0,0):raise ValueError('Could not safely close MO2. Close its main window normally.')
    deadline=time.monotonic()+12
    while time.monotonic()<deadline:
        if not organizer_pids():return
        time.sleep(.5)
    raise ValueError('MO2 did not close normally. Resolve any open dialog and retry. It has not been force-terminated.')


def atomic_bytes(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.nvfmt-',delete=False) as f:
        tmp=Path(f.name)
        try:f.write(data);f.flush();os.fsync(f.fileno())
        except Exception:tmp.unlink(missing_ok=True);raise
    try:os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)


def owned_legacy(path,world):
    try:
        with path.open('rb') as f:
            raw=f.read(HEADER.size);typ,n,*_=HEADER.unpack(raw)
            if typ!=b'TES4' or n>1024*1024:return False
            d=dict(fields(f.read(n)))
        return string(d.get('CNAM',b'')) in PLUGIN_AUTHORS and string(d.get('SNAM',b''))=='Experimental new world: '+world
    except Exception:return False


def encode_update(raw, kind, name):
    enc='utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf-8'
    try:s=raw.decode(enc)
    except UnicodeDecodeError:enc='cp1252';s=raw.decode(enc)
    nl='\r\n' if '\r\n' in s else '\n'
    lines=s.splitlines();key=name.casefold()
    def match(line):
        if kind=='mod':return line[:1] in ('+','-') and line[1:].casefold()==key
        return not line.lstrip().startswith('#') and line.strip().lstrip('*').casefold()==key
    indices=[i for i,line in enumerate(lines) if match(line)]
    prefix='+' if kind=='mod' else ('*' if kind=='plugin' and any(l.strip().startswith('*') for l in lines) else '')
    if len(indices)==1 and lines[indices[0]]==prefix+name:return raw
    if indices:
        lines[indices[0]]=prefix+name
        for i in reversed(indices[1:]):del lines[i]
    elif kind=='mod':
        # MO2 writes mods in reverse priority order. New dev mod wins conflicts.
        i=next((i for i,l in enumerate(lines) if l and not l.startswith('#')),len(lines));lines.insert(i,prefix+name)
    elif name.lower().endswith('.esm'):
        i=next((i for i,l in enumerate(lines) if not l.lstrip().startswith('#') and l.strip().lower().endswith('.esp')),len(lines));lines.insert(i,prefix+name)
    else:lines.append(prefix+name)
    return (nl.join(lines)+nl).encode(enc)


def activate(connection,folder,plugin):
    require_closed();profile=Path(connection.profile);connection.validate()
    if folder.parent.resolve()!=Path(connection.mods).resolve() or not (folder/plugin).is_file():raise ValueError('Development mod is missing.')
    import json
    owner=json.loads((folder/'.nvfmt-owner.json').read_text(encoding='utf8'))
    if owner.get('plugin')!=plugin or owner.get('sha256')!=hashlib.sha256((folder/plugin).read_bytes()).hexdigest():raise ValueError('Development plugin ownership check failed.')
    from mo2_resources import verify_assets
    verify_assets(folder,owner)
    files=[(profile/'modlist.txt','mod',folder.name),(profile/'plugins.txt','plugin',plugin)]
    if (profile/'loadorder.txt').is_file():files.append((profile/'loadorder.txt','order',plugin))
    originals={p:p.read_bytes() for p,_,_ in files}
    updates={p:encode_update(originals[p],k,n) for p,k,n in files}
    changed=[p for p in originals if originals[p]!=updates[p]]
    if not changed:return None
    backup=Path(tempfile.mkdtemp(prefix='profile-',dir=_backup_root(profile)))
    for p,raw in originals.items():(backup/p.name).write_bytes(raw)
    require_closed()
    if any(p.read_bytes()!=raw for p,raw in originals.items()):raise ValueError('Profile changed while preparing activation. Retry.')
    written=[]
    try:
        for p in changed:atomic_bytes(p,updates[p]);written.append(p)
    except Exception:
        for p in written:atomic_bytes(p,originals[p])
        raise
    return backup


def _backup_root(profile):
    p=profile/'.nvfmt-backups'
    if p.is_symlink():raise ValueError('Unsafe backup directory.')
    p.mkdir(exist_ok=True);return p
