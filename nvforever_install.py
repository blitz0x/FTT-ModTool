"""Install into the regular NVForever home, never original game Data.
Reuse the transactional publisher, preserving other mods and player settings.
"""
import os, stat, subprocess
from pathlib import Path
from nvforever_playtest import DirectPlaytest, required_masters, idle
from mo2_resources import checked_path
from dlc import OFFICIAL
import texture_packs as packs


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


def startup_status(home):
    """Read-only evidence of the regular profile, not the isolated project plan."""
    import json
    from mo2_resources import digest
    from ftt.gameplay.alternate_start import ini_values
    home=Path(home)
    marker=checked_path(home,'.ftt-new-game.json')
    if not marker.is_file():return None
    data=json.loads(marker.read_text(encoding='utf-8-sig'))
    if not data:return None
    folder=checked_path(checked_path(home,'mods'),data['folder'])
    owner=json.loads(checked_path(folder,'.nvfmt-owner.json').read_text(encoding='utf-8-sig'))
    plugin=owner['plugin'];path=checked_path(folder,plugin)
    actual=digest(path) if path.is_file() else None
    ini=checked_path(home,'NVForever.ini')
    text=ini.read_text(encoding='utf-8-sig') if ini.is_file() else ''
    current=ini_values(text)
    plugins=[r.strip()[1:].strip() for r in lines(checked_path(home,'plugins.txt')) if r.strip().startswith('*')]
    mods=[r.strip()[1:].strip() for r in packs.rows_for_home(home) if r.strip().startswith('+')]
    errors=[]
    if current!={'schargenquest':data['quest'],'sintromovie':''}:errors.append('The regular profile no longer selects the installed custom New Game quest.')
    if owner.get('startup_quest')!=data['quest']:errors.append('The installed plugin and startup settings disagree.')
    if actual!=owner.get('sha256'):errors.append('The installed plugin is missing or has changed externally.')
    if plugin.casefold() not in {n.casefold() for n in plugins}:errors.append('The installed plugin is disabled in the regular load order.')
    if folder.name.casefold() not in {n.casefold() for n in mods}:errors.append('The installed mod folder is disabled in the regular mod list.')
    # The launcher can select a different executable than ModTool's engine field.
    section='';launcher_exe=''
    for row in text.splitlines():
        row=row.strip()
        if row.startswith('[') and row.endswith(']'):section=row[1:-1].casefold()
        elif section=='launcher' and '=' in row and row.split('=',1)[0].strip().casefold()=='exe':launcher_exe=row.split('=',1)[1].strip().strip('"')
    return dict(quest=data['quest'],plugin=plugin,plugin_sha256=actual,expected_sha256=owner.get('sha256'),built_revision=owner.get('project_revision'),ini_startup=current,enabled_plugins=plugins,enabled_mod_folders=mods,launcher_exe=launcher_exe,errors=errors)


def launch_regular(launcher, home=None, control=None, *, direct=False, configured_engine=None):
    """Open normal play without rebuilding or changing the user's mod list."""
    import json,tempfile
    from nvforever_backend import fingerprint
    if not launcher or not Path(launcher).is_file():
        raise ValueError('NVForever '+('engine' if direct else 'launcher')+' not configured. Use Game & NVForever setup first.')
    exe=Path(launcher).resolve()
    home=Path(home if home is not None else normal_home()).expanduser().resolve()
    if any(p.name.casefold()=='nvforever-playtests' for p in (home,*home.parents)) or (home/'.ftt-playtest-home.json').exists():
        raise ValueError('The configured regular NVForever home is an isolated test home. Check NVFOREVER_HOME before launching.')
    idle()
    env=os.environ.copy();env['NVFOREVER_HOME']=str(home)
    for key in ('NVFOREVER_DATA','NVF_PBR_VIEW','NVF_PLAY_SCRIPT_TRACE','NVF_PLAY_TEST_GAME_START'):env.pop(key,None)
    status=startup_status(home)
    if status and direct and status['errors']:
        raise ValueError('Installed New Game is not ready. '+ ' '.join(status['errors'])+' Reinstall the project or disable it using ModTool.')
    if control:control.stage('Opening regular NVForever '+('game' if direct else 'launcher')+'…',commit=True)
    args=[str(exe)]+(packs.engine_layer_args(home) if direct else [])
    if not status:return subprocess.Popen(args,cwd=str(exe.parent),env=env,shell=False,stdin=subprocess.DEVNULL)
    logs=checked_path(home,'ftt-launch-logs');logs.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix='normal-',suffix='.log',dir=logs,delete=False) as out:
        logfile=Path(out.name);trace=logfile.with_suffix('.script.jsonl');env['NVF_PLAY_SCRIPT_TRACE']=str(trace)
        status.update(home=str(home),mode='engine' if direct else 'launcher',launched_executable=str(exe),launched_sha256=fingerprint(exe)[1],configured_engine=str(configured_engine or ''),trace=str(trace))
        if configured_engine and Path(configured_engine).is_file():status['configured_engine_sha256']=fingerprint(configured_engine)[1]
        actual_engine=exe if direct else Path(status['launcher_exe'] or exe.with_name('nvforever.exe' if os.name=='nt' else 'nvforever'))
        if actual_engine.is_file():status.update(expected_launcher_engine=str(actual_engine.resolve()),expected_launcher_engine_sha256=fingerprint(actual_engine)[1])
        out.write(('Normal profile startup check:\n'+json.dumps(status,indent=2)+'\n\n').encode('utf-8'));out.flush()
        proc=subprocess.Popen(args,cwd=str(exe.parent),env=env,shell=False,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT)
    # Preserve the process API; the dialog can display where its evidence is saved.
    proc.ftt_startup_log=logfile
    proc.ftt_startup_warnings=status['errors']
    return proc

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
        p_rows=lines(plist);o_rows=lines(order);m_rows=packs.rows_for_home(self.home)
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
        if not modlist.exists() and not (self.home/'mod-order.txt').exists() and any(p.is_dir() and p!=folder and p.name not in getattr(self,'_pack_ids',[]) for p in folder.parent.iterdir()):
            raise ValueError('Open the regular launcher Mods page and Apply its current mod list before installing, so other mods keep their settings.')
        if getattr(self,'_pack_ids',[]) and enabled:m_rows=packs.include_unlisted(m_rows,folder.parent)
        m_rows=packs.ordered_rows(m_rows,folder.name,getattr(self,'_pack_ids',[]),enabled)
        text='\n'.join(m_rows)+'\n'
        return {modlist:text,checked_path(self.home,'mod-order.txt'):text,plist:'\n'.join(p_rows)+'\n',order:'\n'.join(o_rows)+'\n'}
