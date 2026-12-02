"""Read-only hints for common Linux Steam install locations; no auto loading."""
from pathlib import Path
import re

def steam_data_candidates(home=None):
    home=Path(home) if home is not None else Path.home()
    roots=[home/'.steam/steam',home/'.local/share/Steam',home/'.var/app/com.valvesoftware.Steam/data/Steam',home/'.steam/root']
    libraries=list(roots)
    for root in roots:
        try:
            text=(root/'steamapps/libraryfolders.vdf').read_text(encoding='utf-8',errors='replace')
        except OSError:continue
        for match in re.finditer(r'"path"\s*"((?:[^"\\]|\\.)*)"',text):
            path=Path(match.group(1).replace('\\\\','\\').replace('\\"','"'))
            if path.is_absolute():libraries.append(path)
    seen=set()
    for root in libraries:
        common=root/'steamapps/common'
        try:games=list(common.iterdir())
        except OSError:continue
        for game in games:
            if game.name.casefold()!='fallout new vegas':continue
            try:
                for data in game.iterdir():
                    if data.name.casefold()!='data' or not data.is_dir():continue
                    resolved=data.resolve()
                    if resolved not in seen and any(p.name.casefold()=='falloutnv.esm' and p.is_file() for p in data.iterdir()):
                        seen.add(resolved);yield resolved
            except OSError:continue
