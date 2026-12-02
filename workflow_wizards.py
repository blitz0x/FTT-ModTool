"""Beginner-facing entry points. All tasks author the same shared project."""
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog, messagebox
from window_policy import EditorWindow, center_dialog
from ftt.projects.project_start import default_folder, project_path

@dataclass(frozen=True)
class Task:
    key: str
    title: str
    description: str
    steps: tuple
    needs_game: bool = True

TASKS = (
    Task('exterior','Build an outdoor area','Create a new outdoor location, from a small camp to a larger settlement.',('Name your outdoor area and choose a size.','Shape terrain, add buildings and objects, and connect doors.','Add actors or quests whenever you are ready.')),
    Task('interior','Build an indoor area','Create a house, shop, vault, or other enclosed space.',('Name the room or building.','Place floors, walls, doors, furniture and lighting.','Connect an entrance to an existing game location or your own area.')),
    Task('npc','Create an NPC','Create any non-player character: a resident, guard, enemy, or other person in your world. Merchant and companion roles are optional.',('Choose a starting character and give your NPC a name.','Customize appearance, equipment and behavior.','Place your NPC in a location when ready.')),
    Task('appearance','Change a character’s look','Customize an existing character without creating a new location.',('Choose a character from the game.','Change appearance, body, hair, or textures.','Save the changes to this project and playtest.')),
    Task('quest','Create a quest','Create an objective-driven adventure using guided tools.',('Name your quest and set objectives.','Add stages, dialogue and rewards.','Connect the quest to actors and locations as needed.'),False),
    Task('gameplay','Create gameplay logic','Use visual nodes to add rules, rewards or scripted interactions.',('Start a new visual graph or choose an example.','Connect events, conditions and actions.','Save, validate and test the behavior.'),False),
    Task('home','Create a player home','Choose a house, place it outdoors, and connect its front door to an indoor layout.',('Choose an outdoor area and house model.','Place the front door.','Choose and connect an indoor layout.')),
    Task('item','Create an item or object','Create equipment, usable objects, or other game records.',('Choose a type and starting template.','Customize its name, properties and appearance.','Save it for use in your mod.')),
    Task('merchant','Create a merchant','Create a shopkeeper with custom stock and trading dialogue.',('Create a new NPC.','Set up the shop and stock.','Place and test your merchant.')),
    Task('companion','Create a companion','Build a recruitable follower with guided choices.',('Choose a starting character and identity.','Set equipment, recruitment and follower behavior.','Place and test your companion in the game.')),
)
BY_KEY={t.key:t for t in TASKS}

class NewProjectDialog(EditorWindow):
    @classmethod
    def open(cls,app,task=None,tutorial=False):
        old=getattr(app,'new_project_window',None)
        if old and old.winfo_exists():old.lift();old.focus_set();return old
        return cls(app,task,tutorial)
    def __init__(self,app,task=None,tutorial=False):
        super().__init__(app);self.app=app;self.tutorial=tutorial;app.new_project_window=self
        self.title('Create a new project');self.transient(app);self.resizable(False,False)
        self.name=tk.StringVar(self);self.folder=tk.StringVar(self,value=str(default_folder(app.preferences_path)))
        self.options={'Start with an empty project':None,**{t.title:t.key for t in TASKS}}
        self.task=tk.StringVar(self,value=BY_KEY[task].title if task else next(iter(self.options)))
        p=ttk.Frame(self,padding=18);p.pack(fill='both',expand=True)
        ttk.Label(p,text='Create a new project',style='Title.TLabel').pack(anchor='w')
        ttk.Label(p,text='One project can contain any combination of locations, characters, quests and gameplay. Nothing is required except a name.',style='Hint.TLabel',wraplength=480,justify='left').pack(fill='x',pady=(4,12))
        ttk.Label(p,text='Project name').pack(anchor='w');entry=ttk.Entry(p,textvariable=self.name,width=62);entry.pack(fill='x',pady=(2,10))
        ttk.Label(p,text='Save project in').pack(anchor='w');row=ttk.Frame(p);row.pack(fill='x',pady=(2,10));ttk.Entry(row,textvariable=self.folder).pack(side='left',fill='x',expand=True);ttk.Button(row,text='Browse…',command=self.browse).pack(side='left',padx=(6,0))
        ttk.Label(p,text='What would you like to do first?').pack(anchor='w');choice=ttk.Combobox(p,textvariable=self.task,values=list(self.options),state='readonly');choice.pack(fill='x',pady=(2,6))
        self.hint=ttk.Label(p,style='Hint.TLabel',wraplength=480,justify='left');self.hint.pack(fill='x',pady=(0,10))
        self.preview=ttk.Label(p,style='Hint.TLabel',wraplength=480,justify='left');self.preview.pack(fill='x')
        self.error=tk.StringVar(self);ttk.Label(p,textvariable=self.error,foreground='#e5a3a3',wraplength=480).pack(fill='x',pady=4)
        bar=ttk.Frame(p);bar.pack(fill='x',pady=(8,0));ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');self.create=ttk.Button(bar,text='Create project',style='Accent.TButton',command=self.submit);self.create.pack(side='right',padx=6)
        for v in (self.name,self.folder,self.task):v.trace_add('write',self.refresh)
        self.refresh();self.bind('<Escape>',lambda e:self.destroy());self.bind('<Return>',lambda e:self.submit());center_dialog(self,app);self.grab_set();entry.focus_set()
    def browse(self):
        p=Path(self.folder.get()).expanduser();chosen=filedialog.askdirectory(parent=self,title='Choose project saves folder',initialdir=str(p if p.is_dir() else Path.home()))
        if chosen:self.folder.set(chosen)
    def refresh(self,*_):
        k=self.options.get(self.task.get());self.hint.configure(text=BY_KEY[k].description if k else 'Start with nothing. Choose any workflow from Home later.')
        try:
            p=project_path(self.name.get(),self.folder.get());self.preview.configure(text='Project file: '+str(p));self.create.state(['disabled'] if p.exists() else ['!disabled']);self.error.set('A project with this name already exists.' if p.exists() else '')
        except (ValueError,OSError):self.preview.configure(text='Enter a name to see the project file path.');self.create.state(['disabled']);self.error.set('')
    def submit(self):
        if self.create.instate(['disabled']):return
        name=self.name.get();folder=self.folder.get();task=self.options.get(self.task.get());self.create.state(['disabled'])
        self.grab_release()
        if self.app.new_named_project(name,folder):
            self.destroy()
            if task:open_task(self.app,task,tutorial=self.tutorial)
        else:
            if self.winfo_exists():self.grab_set();self.refresh()

from guided_workflows import GuideWindow

class TaskWizard(GuideWindow):
    pass

def open_task(app,key,*,tutorial=False):
    if not app.project:
        # Do not discard an existing unnamed session containing edits. The Save
        # dialog names that project; an untouched blank starts via New Project.
        from ftt.projects.project_start import is_pristine
        if is_pristine(app.world):return NewProjectDialog.open(app,key,tutorial=tutorial)
        if not app.save():return None
    if tutorial:
        old=getattr(app,'task_tutorial',None)
        if old is not None and old.winfo_exists():
            if old.task.key==key:old.refresh(force=True);old.lift();return old
            old.destroy()
        guide=app.task_tutorial=TaskWizard(app,BY_KEY[key])
        if guide.route is None:guide.create_new()
        return guide
    return launch_direct(app,key)

def launch_direct(app,key):
    old=getattr(app,'task_guide',None)
    if old is not None and old.winfo_exists() and getattr(old,'creation_task',None):
        child=getattr(old,'active_editor',None)
        visible=child if child is not None and child.winfo_exists() else old
        visible.lift();visible.focus_set();return old  # keep unfinished creation drafts
    if BY_KEY[key].needs_game and not app.game_master:
        from game_setup_ui import open_setup
        return open_setup(app)
    if key=='interior':
        from ftt.construction.housing_templates_ui import HousingDialog
        win=HousingDialog(app=app,task=key)
    else:win=launch_task(app,key)
    if isinstance(win,tk.Toplevel) and key not in ('gameplay','item','appearance'):
        win.creation_task=key;app.task_guide=win
    return win

def launch_task(a,key):
    if key=='home':
        from ftt.construction.player_home_ui import PlayerHomeWizard
        return PlayerHomeWizard(a)
    if key in ('exterior','interior'):
        return a.locations.new_location('Interior' if key=='home' else key.title(),guided=True,exterior_only=key=='exterior')
    if key=='appearance':
        if a.select_workflow('Characters'):return a.workflows.browse_characters()
    elif key in ('npc','companion','quest','merchant'):
        if a.select_workflow('NPCs & Quests'):
            panel=a.workflows.narrative_panel
            if key=='companion':return panel.new_companion()
            if key=='merchant':
                from ftt.actors.npc_creation_wizard import NPCCreationWizard
                return NPCCreationWizard(panel,role='merchant')
            return panel.new_quest() if key=='quest' else panel.edit('npcs')
    elif key=='gameplay':
        from ftt.gameplay.gameplay_studio import open_studio
        w=open_studio(a);w.new();return w
    elif key=='item':
        if a.select_workflow('Assets & records'):
            w=a.open_records()
            if w:
                # Studio indexes asynchronously. Its creation control is the
                # normal entry point once data is ready; no arbitrary draft.
                if w.index and not w.busy:w.create_record()
                else:w.guided_create_pending=True;w.status.set('Preparing item creation — the type picker opens when game records are ready.')
            return w
