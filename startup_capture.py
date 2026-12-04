"""Explicit user-triggered export of startup evidence, never saves or game assets."""
from pathlib import Path
import zipfile
import json

def capture(homes,destination):
    """Retain recent launches, matching native traces and engine logs from each profile."""
    dest=Path(destination)
    files=[];report={}
    for label,home in homes.items():
        if label not in ('isolated','normal'):raise ValueError('Unknown profile type')
        home=Path(home)
        def recent(folder,pattern,count):
            return sorted((p for p in folder.glob(pattern) if p.is_file() and not p.is_symlink()),key=lambda p:(p.stat().st_mtime_ns,p.name),reverse=True)[:count]
        launches=recent(home/'ftt-launch-logs','*.log',3)
        engines=recent(home/'logs','*.log',3)
        status={'home':str(home),'launches':[],'engine_logs':[p.name for p in engines]}
        for log in launches:
            trace=log.with_suffix('.script.jsonl');present=trace.is_file() and not trace.is_symlink()
            status['launches'].append({'log':log.name,'trace':trace.name if present else None})
            files.append((log,f'{label}/launch/{log.name}'))
            if present:files.append((trace,f'{label}/launch/{trace.name}'))
        for log in engines:files.append((log,f'{label}/engine/{log.name}'))
        ini=home/'NVForever.ini'
        if ini.is_file():
            from ftt.gameplay.alternate_start import ini_values
            try:status['current_startup_settings']=ini_values(ini.read_text(encoding='utf-8-sig'))
            except (ValueError,OSError) as exc:status['startup_settings_error']=str(exc)
        report[label]=status
    if not files:raise ValueError('No launch or engine logs found. Run a test game first, then close it.')
    if any(not p.resolve().is_relative_to(Path(homes[name.split('/')[0]]).resolve()) for p,name in files):raise ValueError('A log is outside its profile folder.')
    if any(dest.resolve()==p.resolve() for p,_ in files):raise ValueError('Select a new ZIP file, not a log.')
    with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        z.writestr('capture.json',json.dumps(report,indent=2))
        for p,name in files:z.write(p,name)
    return dest,len(files)
