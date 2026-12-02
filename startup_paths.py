"""Explicit, read-only game discovery and recent-project preferences."""
import os
from pathlib import Path
import re
import sys
from preferences import read_settings, update_settings


def game_data_folder(path):
    """Accept either the Data folder or its game root; never guess between installs."""
    if not path:
        return None
    try:
        root = Path(path)
        if root.is_file():
            root = root.parent
        for folder in (root, root / 'Data'):
            if folder.is_dir() and any(p.name.casefold() == 'falloutnv.esm' and p.is_file() for p in folder.iterdir()):
                return folder.resolve()
    except (OSError, ValueError, TypeError):
        pass
    return None


def windows_candidates():
    roots=[]; games=[]
    try:
        import winreg
        for hive, key, value, target in (
            (winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath', roots),
            (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Valve\Steam', 'InstallPath', roots),
            (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Bethesda Softworks\FalloutNV', 'Installed Path', games),
            (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\GOG.com\Games\1454587428', 'path', games),
        ):
            for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
                try:
                    with winreg.OpenKey(hive,key,0,winreg.KEY_READ|view) as k:
                        p,_=winreg.QueryValueEx(k,value)
                        if isinstance(p,str) and p:target.append(Path(p))
                except OSError:pass
    except ImportError:pass
    for key in ('ProgramFiles(x86)','ProgramFiles'):
        if os.environ.get(key):roots.append(Path(os.environ[key])/'Steam')
    libraries=list(roots)
    for root in roots:
        try:text=(root/'steamapps/libraryfolders.vdf').read_text(encoding='utf-8',errors='replace')
        except OSError:continue
        for match in re.finditer(r'"path"\s*"((?:[^"\\]|\\.)*)"',text):
            p=Path(match.group(1).replace('\\\\','\\').replace('\\"','"'))
            if p.is_absolute():libraries.append(p)
    games.extend(root/'steamapps/common/Fallout New Vegas' for root in libraries)
    return games


def detected_game_folders():
    if sys.platform.startswith('linux'):
        from linux_support import steam_data_candidates
        candidates=steam_data_candidates()
    elif sys.platform=='win32':candidates=windows_candidates()
    else:candidates=()
    seen=set()
    for path in candidates:
        p=game_data_folder(path)
        if p is not None and p not in seen:
            seen.add(p);yield p


def recent_projects(settings):
    raw=read_settings(settings).get('recent_projects',[])
    if not isinstance(raw,list):return []
    result=[];seen=set()
    for p in raw:
        if not isinstance(p,str) or not p or '\x00' in p:continue
        key=os.path.normcase(p)
        if key not in seen:
            seen.add(key);result.append(Path(p))
        if len(result)>=8:break
    return result


def remember_project(settings,path):
    p=Path(path).resolve()
    old=recent_projects(settings)
    update_settings(settings,recent_projects=[str(p)]+[str(x) for x in old if os.path.normcase(str(x))!=os.path.normcase(str(p))][:7])
