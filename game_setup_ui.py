"""One application-wide setup for game data and the native NVForever tools."""
from pathlib import Path
import os
import tempfile
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog, messagebox
from preferences import read_settings, update_settings
from ftt.projects.project_start import default_folder
from startup_paths import game_data_folder, detected_game_folders
from setup_checklist import game_step
from window_policy import EditorWindow

TOOLS = (
    ('nvforever_launcher', 'NVForever launcher', 'nvforever-launcher', 'Publish and open the native mod launcher.'),
    ('nvforever_engine', 'NVForever game executable', 'nvforever', 'Start the game directly and inspect rendering diagnostics.'),
    ('nvforever_cli', 'fnvtool (optional)', 'fnvtool', 'Native script/material inspection and validation.'),
)


def configured_paths(path):
    prefs = read_settings(path)
    return {key: str(prefs.get(key) or '') for key, *_ in TOOLS}


def find_related_tools(values):
    """Suggest only existing sibling binaries, never replace a supplied path."""
    suffix = '.exe' if os.name == 'nt' else ''
    directories = []
    for key, *_ in TOOLS:
        value = values.get(key)
        if value:
            try:
                p = Path(value)
                if p.is_file():directories.append(p.parent)
            except (OSError, ValueError):pass
    result = dict(values)
    for key, _, filename, _ in TOOLS:
        if not result.get(key):
            for folder in directories:
                candidate = folder / (filename + suffix)
                if candidate.is_file():
                    result[key] = str(candidate.resolve());break
    return result


def tool_exists(value):
    try:return bool(value and Path(value).is_file())
    except (OSError, ValueError, TypeError):return False


def validate_paths(values, game):
    result = {}
    seen = set()
    for key, label, _, _ in TOOLS:
        value = values.get(key, '').strip()
        if not value:
            result[key] = '';continue
        if not tool_exists(value):raise ValueError(label + ': select an existing executable file.')
        p = Path(value).resolve()
        if game and key != 'nvforever_cli' and p.is_relative_to(game.parent):
            raise ValueError(label + ' must be outside the original game installation for isolated playtesting.')
        if p in seen:raise ValueError('Select distinct executables for the launcher, game and diagnostics.')
        seen.add(p);result[key] = str(p)
    return result


def validate_project_folder(value, game=None):
    """Verify the selected folder can actually accept project files on Apply."""
    if not value.strip():raise ValueError('Choose a default project saves folder.')
    folder=Path(value).expanduser().resolve()
    if game and folder.is_relative_to(Path(game).resolve()):
        raise ValueError('Choose a project saves folder outside the original game Data folder.')
    try:
        folder.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix='.ftt-write-check-',dir=folder) as probe:
            probe.write(b'FTT');probe.flush();os.fsync(probe.fileno())
    except OSError as exc:
        raise ValueError(f'Cannot write to project saves folder {folder}: {exc}') from exc
    return folder


def setup_busy(app):
    console = getattr(app, 'nvforever_console', None)
    return bool(app.master_loading or getattr(app, '_publish_busy', False) or (console and console.future is not None))


class GameSetupPanel(ttk.LabelFrame):
    """Compact status summary, not a project checklist."""
    def __init__(self, parent, app):
        super().__init__(parent, text='Game & NVForever setup', padding=(9,6))
        self.app = app; self.signature = None; self.expanded = None; self.ready = False
        row = ttk.Frame(self);row.pack(fill='x')
        self.summary = ttk.Label(row, style='Section.TLabel');self.summary.pack(side='left',fill='x',expand=True)
        self.button = ttk.Button(row,text='Configure…',command=lambda:open_setup(app));self.button.pack(side='right')
        self.details_button=ttk.Button(row,text='Details',style='Compact.TButton',command=self.toggle_details);self.details_button.pack(side='right',padx=(0,4))
        self.detail = ttk.Label(self, style='Hint.TLabel',justify='left',wraplength=350);self.detail.pack(fill='x',pady=(4,0))
        self.bind('<Configure>',lambda e:self.detail.configure(wraplength=max(120,e.width-22)),add='+')
        self.refresh()
    def toggle_details(self):
        self.expanded=not bool(self.detail.winfo_manager());self.update_details()
    def update_details(self):
        visible=(not self.ready) or self.expanded is True
        if visible:
            if not self.detail.winfo_manager():self.detail.pack(fill='x',pady=(4,0))
        elif self.detail.winfo_manager():self.detail.pack_forget()
        self.details_button.configure(text='Hide details' if visible and self.ready else 'Details')
        if self.ready:
            if not self.details_button.winfo_manager():self.details_button.pack(side='right',padx=(0,4))
        else:self.details_button.pack_forget()
    def set_compact(self, compact):
        self.configure(padding=(7,4) if compact else (9,8))
    def refresh(self, force=False):
        game=game_step(self.app);values=configured_paths(self.app.preferences_path)
        found={k:tool_exists(v) for k,v in values.items()};busy=setup_busy(self.app)
        folder=default_folder(self.app.preferences_path)
        signature=(game,tuple(found.items()),busy,str(folder))
        if not force and signature==self.signature:return
        self.signature=signature
        connected=game.state in ('Ready','Review')
        self.summary.configure(text='Setup in progress' if busy else 'Launcher configured' if connected and found['nvforever_launcher'] else 'Direct game configured' if connected and found['nvforever_engine'] else 'Setup needed')
        label={'Ready':'Connected','Review':'Connected (DLC review)','Needed':'Not connected','Loading':'Indexing…'}
        self.detail.configure(text=(game.detail+'\n' if game.state=='Review' else '')+'Game data: '+label.get(game.state,game.state)+'\nLauncher: '+('Found' if found['nvforever_launcher'] else 'Not set / missing')+'   •   Engine: '+('Found' if found['nvforever_engine'] else 'Not set / missing')+'\nDiagnostics (optional): '+('Found' if found['nvforever_cli'] else 'Not set')+'\nProject saves: '+str(folder))
        self.ready=not busy and game.state=='Ready' and (found['nvforever_launcher'] or found['nvforever_engine'])
        self.update_details()
        self.button.state(['disabled'] if busy else ['!disabled'])


def open_setup(app):
    old=getattr(app,'game_setup_window',None)
    if old and old.winfo_exists():old.deiconify();old.lift();return old
    d=app.game_setup_window=EditorWindow(app);d.title('Game & NVForever setup');d.geometry('850x720');d.minsize(720,690)
    p=ttk.Frame(d,padding=14);p.pack(fill='both',expand=True);p.columnconfigure(0,weight=1)
    ttk.Label(p,text='Game & NVForever setup',style='Title.TLabel').pack(anchor='w')
    ttk.Label(p,text='Configure once for all projects. Original game files remain read-only; test mods and saves use separate project test homes.',style='Hint.TLabel',wraplength=620).pack(fill='x',pady=(3,8))
    prefs=read_settings(app.preferences_path)
    master=app.game_master
    current=getattr(master,'data_dir',None) or (Path(master.path).parent if master else None)
    data=tk.StringVar(d,value=str(current or prefs.get('data_dir') or prefs.get('master_path') or ''))
    variables={key:tk.StringVar(d,value=value) for key,value in configured_paths(app.preferences_path).items()}
    d.data_var=data;d.path_vars=variables
    saves=tk.StringVar(d,value=str(default_folder(app.preferences_path)));d.saves_var=saves
    status=tk.StringVar(d);d.status=status
    def choose_data():
        initial=game_data_folder(data.get()) or next(iter(detected_game_folders()),None)
        chosen=filedialog.askdirectory(parent=d,title='Select Fallout: New Vegas installation or Data folder',**({'initialdir':str(initial)} if initial else {}))
        if chosen:data.set(chosen)
    def detect():
        candidates=list(detected_game_folders())
        if not candidates:status.set('No game installation detected. Use Browse to select it.');return
        if len(candidates)==1:data.set(str(candidates[0]));return
        menu=tk.Menu(d,tearoff=False)
        for candidate in candidates:menu.add_command(label=str(candidate),command=lambda c=candidate:data.set(str(c)))
        try:menu.tk_popup(detect_button.winfo_rootx(),detect_button.winfo_rooty()+detect_button.winfo_height())
        finally:menu.grab_release()
    def choose_tool(var):
        chosen=filedialog.askopenfilename(parent=d,title='Select NVForever executable')
        if chosen:var.set(chosen)
    group=ttk.LabelFrame(p,text='Original game files',padding=8);group.pack(fill='x',pady=(0,7))
    ttk.Label(group,text='Fallout: New Vegas installation or Data folder').pack(anchor='w')
    row=ttk.Frame(group);row.pack(fill='x',pady=3)
    ttk.Entry(row,textvariable=data).pack(side='left',fill='x',expand=True)
    ttk.Button(row,text='Browse…',command=choose_data).pack(side='left',padx=4)
    detect_button=ttk.Button(row,text='Detect',command=detect);detect_button.pack(side='left')
    game_label=ttk.Label(group,style='Hint.TLabel',wraplength=590);game_label.pack(fill='x')
    group=ttk.LabelFrame(p,text='NVForever build',padding=8);group.pack(fill='x')
    labels={}
    for key,label,_,hint in TOOLS:
        row=ttk.Frame(group);row.pack(fill='x',pady=(2,0))
        ttk.Label(row,text=label,width=28).pack(side='left')
        ttk.Entry(row,textvariable=variables[key]).pack(side='left',fill='x',expand=True)
        ttk.Button(row,text='Browse…',command=lambda v=variables[key]:choose_tool(v)).pack(side='left',padx=(4,0))
        labels[key]=ttk.Label(group,style='Hint.TLabel');labels[key].pack(anchor='w',pady=(0,3))
    def siblings():
        values=find_related_tools({k:v.get() for k,v in variables.items()})
        for k,v in values.items():
            if v!=variables[k].get():variables[k].set(v)
        status.set('Existing sibling executables suggested; review paths before applying.')
    ttk.Button(group,text='Find related executables',command=siblings).pack(anchor='e',pady=(3,0))
    group=ttk.LabelFrame(p,text='Project storage',padding=8);group.pack(fill='x',pady=(7,0))
    ttk.Label(group,text='Default project saves folder').pack(anchor='w')
    row=ttk.Frame(group);row.pack(fill='x',pady=3);ttk.Entry(row,textvariable=saves).pack(side='left',fill='x',expand=True)
    def choose_saves():
        folder=Path(saves.get()).expanduser();chosen=filedialog.askdirectory(parent=d,title='Choose default project saves folder',initialdir=str(folder if folder.is_dir() else Path.home()))
        if chosen:saves.set(chosen)
    ttk.Button(row,text='Browse…',command=choose_saves).pack(side='left',padx=4)
    ttk.Label(group,text='For new FTT projects, not Fallout game saves. Existing projects stay where they are.',style='Hint.TLabel',wraplength=620).pack(anchor='w')
    ttk.Label(p,textvariable=status,style='Hint.TLabel',wraplength=620,justify='left').pack(fill='x',pady=6)
    def refresh(*_):
        game=game_data_folder(data.get())
        if game:
            game_label.configure(text='Data: '+str(game))
        else:game_label.configure(text='Not selected or FalloutNV.esm not found.')
        for key,_,_,hint in TOOLS:
            value=variables[key].get();labels[key].configure(text=('Found' if tool_exists(value) else 'Not set' if not value else 'File not found')+' — '+hint)
    data.trace_add('write',refresh)
    for v in variables.values():v.trace_add('write',refresh)
    def apply():
        if setup_busy(app):status.set('Finish the current indexing, publishing or console task before applying.');return False
        try:
            game=game_data_folder(data.get())
            if data.get().strip() and game is None:raise ValueError('Select the game installation or Data folder containing FalloutNV.esm.')
            if not data.get().strip() and (current or prefs.get('data_dir') or prefs.get('master_path')):raise ValueError('Choose a replacement game folder rather than clearing the existing connection.')
            values=validate_paths({k:v.get() for k,v in variables.items()},game)
            folder=validate_project_folder(saves.get(),game)
            values['project_saves_folder']=str(folder)
            # The existing loader retains the previous master on failure and remembers
            # the new game folder only after successful indexing.
            loaded=getattr(app.game_master,'data_dir',None) or (Path(app.game_master.path).parent if app.game_master else None)
            if game and (not loaded or game!=Path(loaded).resolve()):
                app.start_master_load(str(game))
                if not app.master_loading:status.set('Game folder change cancelled. No setup changes saved.');return False
            update_settings(app.preferences_path,**values)
            for name in ('native_playtest_window','native_pbr_window','nvforever_console'):
                window=getattr(app,name,None)
                if window and window.winfo_exists() and hasattr(window,'refresh_setup'):window.refresh_setup()
            if getattr(app.workflows,'setup',None):app.workflows.setup.refresh(force=True)
            d.destroy();return True
        except (ValueError,OSError) as exc:status.set(str(exc));return False
    d.apply=apply
    footer=ttk.Frame(p);footer.pack(side='bottom',fill='x',pady=(4,0),before=p.winfo_children()[0])
    ttk.Button(footer,text='Cancel',command=d.destroy).pack(side='right')
    d.apply_button=ttk.Button(footer,text='Apply setup',style='Accent.TButton',command=apply);d.apply_button.pack(side='right',padx=6)
    refresh();status.set(game_step(app).detail);return d
