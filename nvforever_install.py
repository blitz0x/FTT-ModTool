"""Install into the regular NVForever home, never original game Data.
Reuse the transactional publisher, preserving other mods and player settings.
"""
import os, stat
from pathlib import Path
from nvforever_playtest import DirectPlaytest, required_masters
from mo2_resources import checked_path
from dlc import OFFICIAL


def normal_home():
    override=os.environ.get('NVFOREVER_HOME')
    if override:return Path(override).expanduser().resolve()
    if os.name=='nt':
        import ctypes
        buf=ctypes.create_unicode_buffer(32768)
        # CSIDL_PERSONAL: redirected Documents is respected.
        if ctypes.windll.shell32.SHGetFolderPathW(None,5,None,0,buf)!=0:
            raise ValueError('Could not find Windows Documents. Set NVFOREVER_HOME or choose the launcher home.')
        return Path(buf.value)/'My Games'/'NVForever'
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'nvforever'


def lines(path):
    return path.read_text(encoding='utf-8-sig').splitlines() if path.is_file() else []


def update_rows(rows, names, new=None, marker='', prefixes='*'):
    """Replace just owned rows; keep all unrelated lines in original order."""
    out=[];inserted=False
    for row in rows:
        value=row.strip()
        if value and value[0] not in '#;' and value.lstrip(prefixes).casefold() in names:
            if new is not None and not inserted:out.append(marker+new);inserted=True
        else:out.append(row)
    if new is not None and not inserted:out.append(marker+new)
    return out


class NormalInstall(DirectPlaytest):
    def prepare(self):
        home=self.home.absolute()
        for p in (home,*home.parents):
            try:s=p.lstat()
            except FileNotFoundError:continue
            if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:raise ValueError('Unsafe redirected NVForever home: '+str(p))
        if home.resolve().is_relative_to(self.data.parent) or self.data.is_relative_to(home.resolve()):raise ValueError('NVForever home must be separate from the game installation.')
        if any(p.name.casefold() in ('falloutnv','nvforever-playtests') for p in (home,*home.parents)):raise ValueError('Choose the regular NVForever home, not an original-game or isolated test folder.')
        if self.data.name.casefold()!='data' or not self.data.is_dir():raise ValueError('Select the actual game Data folder.')
        data={p.name.casefold():p for p in self.data.iterdir() if p.is_file()}
        if 'falloutnv.esm' not in data:raise ValueError('FalloutNV.esm not found.')
        if not home.is_dir() or not (home/'NVForever.ini').is_file():raise ValueError('Open the regular NVForever launcher and complete game setup first. Expected home: '+str(home))
        if checked_path(home,'.ftt-playtest-home.json').exists():raise ValueError('This is an isolated test home, not your normal NVForever installation.')
        if list(home.glob('nvfmt-rollback-*')):raise ValueError('Unresolved deployment recovery files in '+str(home))
        ini=checked_path(home,'NVForever.ini');game=False;configured=None
        for row in lines(ini):
            t=row.strip()
            if t.startswith('[') and t.endswith(']'):game=t.casefold()=='[game]'
            elif game and '=' in t and t.split('=',1)[0].strip().casefold()=='path':configured=t.split('=',1)[1].strip().strip('"')
        if not configured or Path(configured).expanduser().resolve() not in (self.data,self.data.parent):raise ValueError('Regular NVForever is configured for a different game folder. Check Game setup in the launcher.')
        mods=checked_path(home,'mods');mods.mkdir(exist_ok=True)
        return data,mods

    def target(self,w,mods):
        folder,plugin=super().target(w,mods)
        # Same project identity as isolated test build, but separate normal mod folder.
        return folder,plugin

    def plan(self,path,data,m,folder,plugin,mods):
        names={plugin.casefold(),Path(plugin).stem.casefold()+'.esm',Path(plugin).stem.casefold()+'.esp'}
        if names.intersection(data):raise ValueError('Generated plugin name collides with a file in game Data.')
        for p in mods.iterdir():
            if p==folder:continue
            if p.is_dir():
                if any(q.is_file() and q.name.casefold() in names for q in p.iterdir()):raise ValueError('Another installed mod has this plugin name: '+p.name)
            elif p.name.casefold() in names:raise ValueError('Another installed plugin has this name: '+p.name)
        needed=required_masters(path);allowed={n.casefold() for n in OFFICIAL}
        missing=[n for n in needed if n.casefold() not in data or n.casefold() not in allowed]
        if missing:raise ValueError('Required game masters unavailable: '+', '.join(missing))
        sources={Path(p).name.casefold():Path(p).resolve() for p in getattr(m,'sources',{0:m.path}).values()}
        for n in needed:
            if n.casefold() in sources and sources[n.casefold()]!=data[n.casefold()].resolve():raise ValueError('Project uses a different source for '+n+'. Re-index standalone game Data.')
        self._required=needed
        return [data[n.casefold()].name for n in OFFICIAL if n.casefold() in data]+[plugin]

    def activation_files(self,folder,plugins,enabled=True):
        modlist=checked_path(self.home,'modlist.txt');plist=checked_path(self.home,'plugins.txt');order=checked_path(self.home,'loadorder.txt')
        marker=checked_path(folder,'.nvfmt-owner.json');old=None
        if marker.is_file():
            import json
            old=json.loads(marker.read_text(encoding='utf8')).get('plugin')
        plugin=plugins[-1] if enabled else old
        if not plugin:raise ValueError('No installed project to disable.')
        names={plugin.casefold()}
        if old:names.add(old.casefold())
        if old and (old!=plugin or not enabled):
            for root in (self.data, *[p for p in folder.parent.iterdir() if p.is_dir() and p!=folder]):
                for candidate in root.iterdir():
                    if candidate.is_file() and candidate.suffix.lower() in ('.esm','.esp'):
                        if old.casefold() in {n.casefold() for n in required_masters(candidate)}:
                            raise ValueError('Another installed plugin requires '+old+': '+candidate.name+'. Cannot change or disable it safely.')
        p_rows=lines(plist);o_rows=lines(order);m_rows=lines(modlist)
        # If launcher has not created lists yet, mirror its official-master defaults.
        if not plist.exists():p_rows=['*'+n for n in plugins if n.casefold() not in names]
        if not order.exists():o_rows=[r.lstrip('*') for r in p_rows if r.strip() and r.strip()[0] not in '#;']
        # Never silently enable/disable another installed plugin; required masters must be on.
        if enabled:
            for n in getattr(self,'_required',[]):
                matches=[r for r in p_rows if r.strip().lstrip('*').casefold()==n.casefold()]
                if matches and not any(r.strip().startswith('*') for r in matches) and n.casefold()!='falloutnv.esm':raise ValueError('Enable required master in the regular launcher first: '+n)
                if not matches:p_rows.insert(0,'*'+n);o_rows.insert(0,n)
        # Preserve existing plugin's position. Insert a new master before plugins.
        def place(rows,mark):
            present=any(r.strip().lstrip('*').casefold() in names for r in rows if r.strip() and r.strip()[0] not in '#;')
            if present and not (old and old.casefold().endswith('.esm') and plugin.casefold().endswith('.esp')):return update_rows(rows,names,plugin,mark)
            if present:rows=update_rows(rows,names)
            if plugin.casefold().endswith('.esm'):
                pos=next((i for i,r in enumerate(rows) if r.strip().casefold().endswith('.esp')),len(rows))
                return rows[:pos]+[mark+plugin]+rows[pos:]
            return rows+[mark+plugin]
        p_rows=place(p_rows,'*' if enabled else '');o_rows=place(o_rows,'')
        if not modlist.exists() and any(p.is_dir() and p!=folder for p in folder.parent.iterdir()):
            raise ValueError('Open the regular launcher Mods page and Apply its current mod list before installing, so other mods keep their settings.')
        m_rows=update_rows(m_rows,{folder.name.casefold()},folder.name,'+' if enabled else '-',prefixes='+-')
        return {modlist:'\n'.join(m_rows)+'\n',plist:'\n'.join(p_rows)+'\n',order:'\n'.join(o_rows)+'\n'}
