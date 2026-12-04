"""MO2 profile inspection, owned development-mod publishing and safe offline activation."""
from pathlib import Path
import json, os, csv, subprocess, tempfile, hashlib
from dataclasses import dataclass
from core import build_mod_files, HEADER, fields, string
from dlc import OFFICIAL
from mo2_instance import owned_legacy, require_closed, activate, _backup_root
from mo2_resources import install, digest, checked_path, verify_assets

def read_lines(p):
    raw=p.read_bytes()
    try:return raw.decode('utf-8-sig').splitlines()
    except UnicodeDecodeError:return raw.decode('cp1252').splitlines()

def profile_lists(profile):
    profile=Path(profile);mods=[];plugins=[]
    for s in read_lines(profile/'modlist.txt'):
        if s and s[0] in '+-':mods.append((s[1:],s[0]=='+'))
    lines=[s.strip() for s in read_lines(profile/'plugins.txt') if s.strip() and not s.lstrip().startswith('#')]
    starred=any(s.startswith('*') for s in lines)
    for s in lines:plugins.append((s.lstrip('*'),s.startswith('*') or not starred))
    return mods,plugins

def active_game():
    if os.name!='nt':return []
    # Fail closed if the process list cannot be obtained. Include legacy FNV.
    r=subprocess.run(['tasklist','/FO','CSV','/NH'],capture_output=True,text=True,errors='replace',timeout=10,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),check=True)
    return [row[0] for row in csv.reader(r.stdout.splitlines()) if row and row[0].lower() in ('nvforever.exe','falloutnv.exe','fnv4gb.exe','nvse_loader.exe','nvngx_update.exe','geck.exe')]

@dataclass
class Connection:
    executable:str=''; mods:str=''; profile:str=''; instance:str=''; title:str='NVForever'
    def validate(self):
        if not Path(self.executable).is_file() or Path(self.executable).name.lower()!='modorganizer.exe':raise ValueError('Select ModOrganizer.exe.')
        if not self.mods or not Path(self.mods).is_dir():raise ValueError('Select the MO2 mods folder from MO2 Settings > Paths.')
        if not self.profile or not Path(self.profile).is_dir():raise ValueError('Select the actual MO2 profile folder.')
        return profile_lists(self.profile)
    def target(self,w,validate=True):
        from multiworld import project_has_gates,project_edid
        if validate and not w.export_exclusions:w.validate()
        edid=project_edid(w);name='NVFMT Dev - '+edid;plugin=edid+('.esp' if w.other_worlds or project_has_gates(w) or w.project_characters or w.record_registry or __import__("location_environment").has_assignments(w) or __import__("narrative").populated(w) or __import__("original_scenery").edits(w) else '.esm')
        root=Path(self.mods);standard=root/name
        if standard.exists():return standard,plugin
        # Reuse an already installed build of this exact world, never an unrelated plugin.
        matches=[p for p in root.iterdir() if p.is_dir() and not p.is_symlink() and (p/plugin).is_file() and owned_legacy(p/plugin,edid)]
        if len(matches)==1:return matches[0],plugin
        return standard,plugin
    def status(self,w):
        mods,plugins=self.validate();folder,plugin=self.target(w,validate=False)
        on=any(n.casefold()==folder.name.casefold() and enabled for n,enabled in mods)
        active=any(n.casefold()==plugin.casefold() and enabled for n,enabled in plugins)
        return on,active,folder,plugin
    def command(self):
        self.validate()
        if not self.title.strip() or self.title.startswith('-'):raise ValueError('Select a registered MO2 executable first.')
        # Explicit empty instance selects portable on modern MO2; named instances are exact.
        return [self.executable,'-i',self.instance,'-p',Path(self.profile).name,'run','-e',self.title]
    def publish(self,w,m,adopt=False,character_paths=None,control=None):
        if w.texture_packs:raise ValueError("Selected texture packs require native NVForever publishing. For MO2, export the project ZIP and install the base packs separately below the project in resource priority.")
        if control:control.stage("Checking ownership, dependencies and profile…")
        require_closed();self.validate();running=[n for n in active_game() if n.lower()!='nvngx_update.exe']
        if running:raise ValueError('Close game/editor/updater processes before publishing: '+', '.join(running))
        from multiworld import project_edid
        edid=project_edid(w);folder,plugin=self.target(w);root=Path(self.mods).resolve()
        if folder.is_symlink() or folder.resolve().parent!=root:raise ValueError('Unsafe mod folder path')
        if plugin.casefold() in {n.casefold() for n in OFFICIAL}:raise ValueError('Reserved name')
        # Ownership manifest is the only authority to replace a previously published file.
        marker=folder/'.nvfmt-owner.json';dest=folder/plugin;owner={}
        checked_path(root,folder.name);checked_path(folder,plugin);checked_path(folder,marker.name)
        if folder.exists():
            if marker.is_symlink() or dest.is_symlink():raise ValueError('Unsafe mod file path')
            try:owner=json.loads(marker.read_text(encoding='utf8'))
            except (ValueError,OSError):
                if marker.exists() or not adopt or not owned_legacy(dest,edid):raise ValueError('Existing mod folder is not owned by FTT ModTool. Choose another world ID or approve adoption of the old generated plugin.')
                backup=Path(tempfile.mkdtemp(prefix='legacy-',dir=_backup_root(Path(self.profile))))
                (backup/plugin).write_bytes(dest.read_bytes())
                owner={'world':edid,'plugin':plugin,'sha256':hashlib.sha256(dest.read_bytes()).hexdigest()}
            if not isinstance(owner,dict) or owner.get('world')!=edid or owner.get('plugin')!=plugin:raise ValueError('Plugin type or identity changed. Remove the old development mod in MO2, or use a new world ID.')
            if dest.exists() and digest(dest)!=owner.get('sha256'):raise ValueError('Published plugin was changed externally; refusing to overwrite it.')
        from ftt.characters.character_exclusion import check_untracked
        check_untracked(w,folder,owner)
        # Check for name collisions anywhere in the configured mods directory, even disabled mods.
        for p in root.iterdir():
            if not p.is_dir() or p.resolve()==folder.resolve():continue
            if any(x.is_file() and x.name.casefold()==plugin.casefold() for x in p.iterdir()):raise ValueError(f'Plugin name already exists in MO2 mod {p.name}. Remove the older copy or choose another world ID.')
        if any(x.is_file() and x.name.casefold()==plugin.casefold() for x in m.path.parent.iterdir()):raise ValueError('Plugin name already exists in game Data.')
        with tempfile.TemporaryDirectory(prefix='nvfmt-build-',dir=root.parent) as temp:
            stage=Path(temp);staged=stage/plugin
            if control:control.stage("Building and validating staged plugin and assets…")
            if character_paths is None:report,assets=build_mod_files(w,m,staged)
            else:
                from ftt.characters.character_package import build_character_files
                from core import walk, record, P, z
                blob,assets,has_plugin=build_character_files(w,character_paths,allow_empty=bool(owner and w.export_exclusions))
                # Shared-only projects still need an owned plugin for activation/launch.
                # Preserve the existing project target's extension and header flag.
                if plugin.lower().endswith('.esm'):
                    if has_plugin:raise ValueError('Character overrides require an ESP target.')
                    blob=record('TES4',0,[('HEDR',P('<fII',1.34,0,0x800)),('CNAM',z('FTT ModTool')),('SNAM',z('Shared body resources only')),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1)
                staged.write_bytes(blob);report={'characters':sum(not __import__('export_selection').excluded(w,'npc:'+k) for k in w.project_characters),'shared_bodies':sum(not __import__('export_selection').excluded(w,'shared:'+k) for k in w.shared_bodies),'arrival':None,'scope':'characters'}
            if control:control.stage("Checking game state and restoring character compatibility…")
            require_closed()
            if any(n.lower()!='nvngx_update.exe' for n in active_game()):raise ValueError('Close the game/editor before publishing.')
            from ftt.characters.character_exclusion import audit,selection_stamp
            if character_paths is not None:report['excluded_character_overrides']=audit(w,staged.read_bytes(),assets)
            from ftt.characters.character_restore import restore_build,restoration_notices
            restored,epochs,recovery=restore_build(w,m,staged.read_bytes(),assets,dest.read_bytes() if dest.is_file() else None,owner,plugin,character_paths)
            if recovery:
                staged.write_bytes(restored)
                audit(w,restored,assets)
                from core import walk,node_count
                from collections import Counter
                report.update(bytes=len(restored),records=dict(Counter(r.typ for r in walk(restored))),groups_and_records=node_count(restored)-1,character_restorations=recovery,character_restoration_notices=restoration_notices(recovery,owner))
            if control:control.stage("Installing verified files — cancellation disabled…",commit=True)
            require_closed()
            if any(n.lower()!='nvngx_update.exe' for n in active_game()):raise ValueError('Close the game/editor before installing.')
            count,removed=install(folder,plugin,staged,assets,owner,stage,edid,export_selection=selection_stamp(w),scope='full' if character_paths is None else 'characters',restoration_epochs=epochs,character_restorations=recovery)
            report.update(published_resources=count,removed_resources=removed)
        return report,folder,plugin
    def check_published_selection(self,w):
        from ftt.characters.character_exclusion import selection_stamp
        folder,plugin=self.target(w)
        checked_path(folder.parent,folder.name)
        marker=checked_path(folder,'.nvfmt-owner.json')
        if not marker.is_file():raise ValueError('No owned published build. Publish & enable first.')
        owner=json.loads(marker.read_text(encoding='utf8'))
        actual=owner.get('export_selection')
        expected=selection_stamp(w)
        if actual!=expected:
            raise ValueError('Export checkboxes changed since the last publish (or the build predates selection tracking). Use Publish & launch or Publish & enable first.')
        from ftt.characters.character_exclusion import check_untracked,direct_exclusions
        if any(not owner.get('restoration_epochs',{}).get(k,{}).get('excluded') for k in direct_exclusions(w)):
            raise ValueError('Published build predates character restoration. Republish to recover ongoing-save inventory.')
        check_untracked(w,folder,owner)
    def activate(self,w):
        folder,plugin=self.target(w);return activate(self,folder,plugin)
    def launch(self,w,m,control=None):
        if control:control.stage("Verifying installed plugin and resources…")
        require_closed();on,active,folder,plugin=self.status(w)
        if not on or not active or not (folder/plugin).is_file():raise ValueError('Refresh MO2 (F5), enable the development mod and its plugin in the selected profile, then refresh this connection.')
        if [n for n in active_game() if n.lower()!='nvngx_update.exe']:raise ValueError('A game/editor process is still running. Close it before launching again.')
        enabled={n.casefold() for n,b in self.validate()[1] if b}
        owner=json.loads((folder/'.nvfmt-owner.json').read_text(encoding='utf8'))
        if owner.get('plugin')!=plugin or digest(folder/plugin)!=owner.get('sha256'):raise ValueError('Development plugin ownership check failed.')
        verify_assets(folder,owner)
        self.check_published_selection(w)
        with (folder/plugin).open('rb') as f:
            typ,n,*_=HEADER.unpack(f.read(HEADER.size))
            if typ!=b'TES4' or n>1024*1024:raise ValueError('Invalid published plugin header')
            required=[string(b) for k,b in fields(f.read(n)) if k=='MAST']
        missing=sorted(n for n in required if n.casefold()!='falloutnv.esm' and n.casefold() not in enabled)
        if missing:raise ValueError('Enable required masters in this MO2 profile: '+', '.join(missing))
        command=self.command()
        require_closed()
        if [n for n in active_game() if n.lower()!='nvngx_update.exe']:raise ValueError('A game/editor process started during verification. Close it and retry.')
        if control:control.stage("Starting game through MO2…",commit=True)
        return subprocess.Popen(command,cwd=str(Path(self.executable).parent),shell=False)
