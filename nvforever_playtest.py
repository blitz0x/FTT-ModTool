"""Native NVForever test home: owned full-project build, no MO2 or Data writes.
Contract: upstream README Mods and docs/design/install-layout.md (2026-11-30).
"""
from pathlib import Path
import hashlib, json, os, subprocess, tempfile, csv, stat, re, uuid
from core import build_mod_files, HEADER, fields, string
from dlc import OFFICIAL
import texture_packs as packs
from multiworld import project_edid, project_has_gates
from mo2_resources import checked_path, digest, install, verify_assets, apply_operations
from ftt.characters.character_exclusion import check_untracked, selection_stamp, audit
from ftt.characters.character_restore import restore_build, restoration_notices
from runtime_verification import fingerprint as project_revision
from nvforever_backend import fingerprint as executable_fingerprint


def test_home(settings, project):
    key=hashlib.sha256(os.path.normcase(str(Path(project).resolve())).encode('utf-8')).hexdigest()[:24]
    return Path(settings).resolve().parent/'NVForever-playtests'/key


def launch_identity(log):
    """Read the bounded ModTool launch header, not arbitrary engine output."""
    with Path(log).open('rb') as f:
        header=f.read(16384).split(b'\n\n',1)[0].decode('utf-8',errors='replace')
    rows=dict(line.split(': ',1) for line in header.splitlines() if ': ' in line)
    for key in ('Executable SHA-256','Plugin SHA-256','Built project revision','Current project revision'):
        if not re.fullmatch(r'[0-9a-f]{64}',rows.get(key,'')):raise ValueError('Launch has no complete build identity. Publish and launch again.')
    return rows


def idle():
    names={'nvforever.exe','nvforever-launcher.exe','nvforever','nvforever-launcher','falloutnv.exe','geck.exe','fnv4gb.exe','nvse_loader.exe'}
    if os.name=='nt':
        r=subprocess.run(['tasklist','/FO','CSV','/NH'],capture_output=True,text=True,errors='replace',check=True,timeout=10,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        found=[row[0] for row in csv.reader(r.stdout.splitlines()) if row and row[0].lower() in names]
    else:
        found=[]
        for p in Path('/proc').glob('[0-9]*/exe'):
            try:name=Path(os.readlink(p)).name
            except OSError:continue
            if name.lower() in names:found.append(name)
    if found:raise ValueError('Close the game or NVForever launcher before updating the test home: '+', '.join(sorted(set(found))))


def atomic_text(p,text):
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',newline='\n',dir=p.parent,delete=False) as f:
            tmp=Path(f.name);f.write(text)
        os.replace(tmp,p)
    finally:
        if tmp:tmp.unlink(missing_ok=True)


def required_masters(path):
    with path.open('rb') as f:
        raw=f.read(HEADER.size)
        if len(raw)!=HEADER.size:raise ValueError('Invalid plugin header')
        typ,n,*_=HEADER.unpack(raw)
        if typ!=b'TES4' or n>1024*1024:raise ValueError('Invalid plugin header')
        data=f.read(n)
        if len(data)!=n:raise ValueError('Truncated plugin header')
        return [string(v) for k,v in fields(data) if k=='MAST']


class DirectPlaytest:
    def __init__(self,home,data,launcher,engine):
        self.home=Path(home);self.data=Path(data).resolve();self.launcher=launcher;self.engine=engine

    def prepare(self):
        # Reject redirected test roots and never use the real game as an output root.
        home=self.home.absolute()
        for p in (home,*home.parents):
            try:s=p.lstat()
            except FileNotFoundError:continue
            if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:raise ValueError('Unsafe redirected test home: '+str(p))
        if home.resolve().is_relative_to(self.data.parent) or self.data.is_relative_to(home.resolve()):raise ValueError('Test home must be separate from the game installation.')
        if not self.data.is_dir():raise ValueError('Game Data folder not found.')
        data={p.name.casefold():p for p in self.data.iterdir() if p.is_file()}
        if 'falloutnv.esm' not in data:raise ValueError('Game Data must contain FalloutNV.esm.')
        if self.data.name.casefold()!='data':raise ValueError('Select the game installation’s actual Data folder for native playtesting.')
        home.mkdir(parents=True,exist_ok=True)
        marker=checked_path(home,'.ftt-playtest-home.json')
        if not marker.exists():
            if any(home.iterdir()):raise ValueError('Existing nonempty test home is not owned by ModTool.')
            atomic_text(marker,json.dumps({'schema':1,'data':str(self.data)}))
        elif json.loads(marker.read_text(encoding='utf-8'))!={'schema':1,'data':str(self.data)}:raise ValueError('Test home belongs to a different game installation. Use a different project or move the existing test home aside.')
        pending=list(home.glob('nvfmt-rollback-*'))
        if pending:raise ValueError('Unresolved deployment recovery files. Do not launch. Review or move the test home aside: '+str(pending[0]))
        mods=checked_path(home,'mods');mods.mkdir(exist_ok=True)
        return data,mods

    def target(self,w,mods):
        edid=project_edid(w)
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,47}',edid):raise ValueError('Invalid project Editor ID.')
        plugin=edid+('.esp' if w.other_worlds or project_has_gates(w) or w.project_characters or w.record_registry or __import__('location_environment').has_assignments(w) or __import__('narrative').populated(w) or __import__('original_scenery').edits(w) else '.esm')
        if plugin.casefold() in {n.casefold() for n in OFFICIAL}:raise ValueError('Reserved plugin name.')
        folder=checked_path(mods,'FTT Dev - '+edid)
        # Once a test project uses ESP, retain its identity even if NPCs are removed.
        marker=checked_path(folder,'.nvfmt-owner.json')
        if plugin.endswith('.esm') and marker.is_file():
            current=json.loads(marker.read_text(encoding='utf-8'))
            if current.get('world')==edid and current.get('plugin')==edid+'.esp':plugin=edid+'.esp'
        return folder,plugin

    def owner(self,folder,plugin,w,allow_transition=False):
        marker=checked_path(folder,'.nvfmt-owner.json');dest=checked_path(folder,plugin)
        if not folder.exists():return {}
        if not marker.is_file():raise ValueError('Existing mod folder is not owned by ModTool.')
        owner=json.loads(marker.read_text(encoding='utf-8'))
        edid=project_edid(w);old=owner.get('plugin')
        if owner.get('world')!=edid or old not in (edid+'.esm',edid+'.esp'):raise ValueError('Published plugin identity does not match this project. Existing files were left untouched.')
        if old!=plugin:
            if not allow_transition or old!=edid+'.esm' or plugin!=edid+'.esp':raise ValueError('Project now requires a different plugin type. Publish the current project to update the isolated build.')
            if dest.exists():raise ValueError('A second plugin already exists in the test mod. Refusing to overwrite it.')
            dest=checked_path(folder,old)
        if not dest.is_file() or digest(dest)!=owner.get('sha256'):raise ValueError('Published plugin missing or changed externally.')
        verify_assets(folder,owner);check_untracked(w,folder,owner)
        return owner

    def transition_info(self,w):
        _,mods=self.prepare();folder,plugin=self.target(w,mods)
        marker=checked_path(folder,'.nvfmt-owner.json')
        if not marker.is_file():return None
        if json.loads(marker.read_text(encoding='utf-8')).get('plugin')==plugin:return None
        owner=self.owner(folder,plugin,w,allow_transition=True)
        return (owner['plugin'],plugin) if owner and owner['plugin']!=plugin else None

    def plan(self,path,data,m,folder,plugin,mods):
        if plugin.casefold() in data:raise ValueError('Generated plugin name collides with a file in game Data.')
        # A clean project test home deliberately does not import unrelated profiles.
        for p in mods.iterdir():
            if p!=folder and p.is_dir() and not packs.is_managed(p):raise ValueError('Additional mod folder in isolated test home: '+p.name+'. Use a separate test project or move it aside.')
        needed=required_masters(path)
        allowed={n.casefold() for n in OFFICIAL}
        missing=[n for n in needed if n.casefold() not in data or n.casefold() not in allowed]
        if missing:raise ValueError('Required masters unavailable in standalone game Data (MO2-only masters are not imported): '+', '.join(missing))
        sources={Path(p).name.casefold():Path(p).resolve() for p in getattr(m,'sources',{0:m.path}).values()}
        for n in needed:
            if n.casefold() in sources and sources[n.casefold()]!=data[n.casefold()].resolve():raise ValueError('Project uses a different source for '+n+'. Re-index the standalone game Data before publishing.')
        # Include installed official DLC in canonical dependency order, then project.
        ordered=[data[n.casefold()].name for n in OFFICIAL if n.casefold() in data]
        return ordered+[plugin]

    def activation_files(self,folder,plugins,enabled=True):
        # Set only isolated home files. Preserve existing engine settings other than [Game] Path.
        ini=checked_path(self.home,'NVForever.ini');modlist=checked_path(self.home,'modlist.txt');plist=checked_path(self.home,'plugins.txt');order=checked_path(self.home,'loadorder.txt')
        if ini.exists():
            lines=ini.read_text(encoding='utf-8-sig').splitlines();out=[];game=False;seen=False;path_set=False
            for line in lines:
                if line.strip().startswith('[') and line.strip().endswith(']'):
                    if game and not path_set:out.append('Path='+str(self.data.parent));path_set=True
                    game=line.strip().casefold()=='[game]';seen|=game
                if game and '=' in line and line.split('=',1)[0].strip().casefold()=='path':
                    if not path_set:out.append('Path='+str(self.data.parent));path_set=True
                else:out.append(line)
            if not seen:out+=['','[Game]','Path='+str(self.data.parent)]
            elif game and not path_set:out.append('Path='+str(self.data.parent))
        else:out=['[Game]','Path='+str(self.data.parent)]
        pack_ids=getattr(self,'_pack_ids',[])
        stale=[p.name for p in folder.parent.iterdir() if p.is_dir() and p!=folder and packs.is_managed(p)]
        rows=packs.ordered_rows([],folder.name,pack_ids,enabled,isolated=True,stale=stale)
        text='\n'.join(rows)+'\n'
        return {ini:'\n'.join(out)+'\n',modlist:text,checked_path(self.home,'mod-order.txt'):text,plist:''.join('*'+n+'\n' for n in plugins),order:'\n'.join(plugins)+'\n'}

    def startup_files(self,folder,files,desired,owner=None):
        from ftt.gameplay.alternate_start import activation
        # Legacy switch existed only in isolated homes. Recognize the actual old
        # plugin's non-auto-starting quest before clearing its untracked keys.
        legacy=None
        if owner and 'startup_quest' not in owner and (self.home/'.ftt-playtest-home.json').is_file():
            from ftt.gameplay.alternate_start import ini_values
            from core import walk
            ini=self.home/'NVForever.ini'
            if ini.is_file():
                value=ini_values(ini.read_text(encoding='utf-8-sig')).get('schargenquest')
                if value and any(r.typ=='QUST' and string(r.fields().get('EDID',b'')).casefold()==value.casefold() and r.fields().get('DATA') and not r.fields()['DATA'][0]&1 for r in walk((folder/owner['plugin']).read_bytes())):legacy=value
        return activation(self.home,folder,files,desired,legacy)

    def activate(self,folder,plugins,enabled=True,owner=None):
        self._pack_ids=list(owner.get('texture_packs',[])) if owner else []
        if enabled:
            for n in self._pack_ids:packs.manifest(checked_path(folder.parent,n),verify=True)
        files=self.activation_files(folder,plugins,enabled)
        files=self.startup_files(folder,files,owner.get('startup_quest') if enabled and owner else None,owner)
        with tempfile.TemporaryDirectory(prefix='ftt-activation-',dir=self.home) as tmp:
            stage=Path(tmp);operations=[]
            for i,(target,text) in enumerate(files.items()):
                source=stage/str(i);source.write_text(text,encoding='utf-8',newline='\n');operations.append((target,source))
            apply_operations(operations,self.home,self.home)

    def publish(self,w,m,control=None):
        idle();data,mods=self.prepare();folder,plugin=self.target(w,mods);owner=self.owner(folder,plugin,w,allow_transition=True)
        self._pack_ids=list(w.texture_packs)
        old_plugin=owner.get('plugin');archive=None
        if old_plugin and old_plugin!=plugin:
            archive=checked_path(self.home,'ftt-previous-builds/'+uuid.uuid4().hex)
        from ftt.gameplay.alternate_start import startup_quest
        desired=startup_quest(w)
        revision=project_revision(w)
        if control:control.stage('Building full project for native NVForever…')
        with tempfile.TemporaryDirectory(prefix='ftt-native-',dir=self.home) as temp:
            stage=Path(temp);staged=stage/plugin
            report,assets=build_mod_files(w,m,staged)
            blob,epochs,recovery=restore_build(w,m,staged.read_bytes(),assets,(folder/old_plugin).read_bytes() if owner else None,owner,plugin,None)
            if recovery:
                staged.write_bytes(blob);audit(w,blob,assets);report['character_restoration_notices']=restoration_notices(recovery,owner)
            plugins=self.plan(staged,data,m,folder,plugin,mods)
            if desired:
                from core import walk
                records=[r for r in walk(staged.read_bytes()) if r.typ=='QUST' and string(r.fields().get('EDID',b''))==desired]
                if len(records)!=1 or not records[0].fields().get('DATA') or records[0].fields()['DATA'][0]&1:raise ValueError('The project New Game quest was not included in the compiled mod.')
            pack_operations=packs.prepare_deploy(self._pack_ids,mods,stage,control)
            activation=self.startup_files(folder,self.activation_files(folder,plugins),desired,owner)
            idle()
            if control:control.stage('Installing owned mod and activating native load order…',commit=True)
            count,removed=install(folder,plugin,staged,assets,owner,stage,project_edid(w),export_selection=selection_stamp(w),scope='full',restoration_epochs=epochs,character_restorations=recovery,project_revision=revision,activation_files=activation,transition_archive=archive,startup_quest=desired,track_startup=True,texture_packs=self._pack_ids,pack_operations=pack_operations)
        from native_quest_source import warnings as native_script_warnings
        report.update(published_resources=count,removed_resources=removed,plugins=plugins,script_warnings=native_script_warnings(w),project_revision=revision,plugin_sha256=digest(folder/plugin))
        if archive is not None:report.update(previous_plugin=old_plugin,previous_build_archive=str(archive))
        return report,folder,plugin

    def build_status(self,w,m):
        data,mods=self.prepare();folder,plugin=self.target(w,mods);owner=self.owner(folder,plugin,w)
        if not owner:raise ValueError('No published test build yet. Publish the project first.')
        self.plan(folder/plugin,data,m,folder,plugin,mods)
        return dict(plugin=plugin,built=owner.get('project_revision'),current=project_revision(w),sha256=owner['sha256'])

    def disable(self,w,m,control=None):
        """Disable only this verified isolated deployment; preserve resources and saves."""
        idle();data,mods=self.prepare();folder,plugin=self.target(w,mods);owner=self.owner(folder,plugin,w)
        if not owner:raise ValueError('No published test build to disable.')
        plugins=self.plan(folder/plugin,data,m,folder,plugin,mods)
        idle()
        if control:control.stage('Disabling isolated project mod…',commit=True)
        self.activate(folder,[n for n in plugins if n!=plugin],enabled=False,owner=owner)
        return plugin

    def executable(self,mode):
        raw=self.launcher if mode=='launcher' else self.engine
        if not raw or not Path(raw).is_file():raise ValueError('Select your compiled NVForever '+mode+' executable first.')
        p=Path(raw).resolve()
        if p.is_relative_to(self.data.parent):raise ValueError('NVForever executable must live outside the game installation.')
        return p

    def launch(self,w,m,mode='launcher',control=None,pbr_view=None,stored_tangents=None):
        if pbr_view not in (None,'authored','roughness','metallic','occlusion','normal','height','reflection') or (pbr_view and mode!='engine'):
            raise ValueError('PBR diagnostic views require direct engine launch and a supported view.')
        exe=self.executable(mode);idle();data,mods=self.prepare();folder,plugin=self.target(w,mods);owner=self.owner(folder,plugin,w)
        if not owner or owner.get('scope')!='full' or owner.get('export_selection')!=selection_stamp(w):raise ValueError('Publish the current full project first (export selection must match).')
        plugins=self.plan(folder/plugin,data,m,folder,plugin,mods)
        exe_path,exe_hash=executable_fingerprint(exe)
        revision=project_revision(w);built=owner.get('project_revision','Unknown (older build)')
        idle()
        if control:control.stage('Starting native NVForever '+mode+'…',commit=True)
        if 'startup_quest' not in owner:
            from ftt.gameplay.alternate_start import startup_quest
            if startup_quest(w):raise ValueError('Rebuild this older custom New Game mod once to install the corrected startup script.')
        self.activate(folder,plugins,owner=owner)
        env=os.environ.copy();env['NVFOREVER_HOME']=str(self.home.resolve());env.pop('NVFOREVER_DATA',None);env.pop('NVF_PBR_VIEW',None);env.pop('NVF_PLAY_SCRIPT_TRACE',None);env.pop('NVF_PLAY_TEST_GAME_START',None)
        if pbr_view:env['NVF_PBR_VIEW']=pbr_view
        if stored_tangents is not None:env['NVF_STORED_TANGENTS']='1' if stored_tangents else '0'
        logs=checked_path(self.home,'ftt-launch-logs');logs.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix='launch-',suffix='.log',dir=logs,delete=False) as out:
            logfile=Path(out.name)
            if owner.get('startup_quest'):
                trace=logfile.with_suffix('.script.jsonl')
                env['NVF_PLAY_SCRIPT_TRACE']=str(trace)
                out.write(f'Alternate start script trace: {trace}\n'.encode('utf-8'))
                from ftt.gameplay.alternate_start import ini_values
                out.write(f'Startup settings: {ini_values((self.home/"NVForever.ini").read_text(encoding="utf-8-sig"))}\n'.encode('utf-8'))
            out.write((f'Executable: {exe_path}\nLaunch mode: {mode}\nExecutable SHA-256: {exe_hash}\nPlugin SHA-256: {owner["sha256"]}\nBuilt project revision: {built}\nCurrent project revision: {revision}\nRevision matches: {built==revision}\nRuntime verification: not performed\nNVFOREVER_HOME: {self.home}\nPlugins: {plugins}\nPBR view: {pbr_view or "normal rendering"}\n\n').encode('utf-8'));out.flush()
            args=[str(exe)]+(packs.engine_layer_args(self.home) if mode=='engine' else [])
            if stored_tangents is not None:out.write(('Stored NIF tangents: '+str(stored_tangents)+'\n').encode('utf-8'))
            out.write(('Resource layers: '+str(args[1:])+'\n').encode('utf-8'));out.flush()
            process=subprocess.Popen(args,cwd=str(exe.parent),env=env,shell=False,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT)
        return process,logfile,plugins
