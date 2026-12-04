"""Gameplay authoring workspace; standalone scripts use internal quest records for execution."""
from copy import copy,deepcopy
import re
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog,messagebox
from design_ui import BG,FG,PANEL,ACC
from window_policy import EditorWindow
from narrative import state,allocate,validate,is_background_script
from ftt.narrative.persistent_quests import variables,update_script,compile_script
from ftt.narrative.quest_actions import compile_topic
from ftt.gameplay.gameplay_catalog import builtin,load_reference

PAGES={
 'Scripts':('Working','Author quest-owned GameMode scripts; selected NVForever source functions are experimental.'),
 'Events & actions':('Working subset','Connect trigger, condition and action nodes. Timers and state checks supported. NPC callbacks are under Script attachments.'),
 'Variables':('Working subset','Inspect persistent numeric, string and array variables in project quests; edit declarations in Scripts.'),
 'Quests & dialogue':('Existing tools','Quest stages, objectives, dialogue graphs, conditions and result scripts.'),
 'Game records':('Existing tools','Browse and edit supported game records; broader record coverage is planned.'),
 'Script attachments':('Partial / planned','Manage native event graphs on independent project NPCs and custom activators.'),
 'Function library':('Working subset','Search compiler-supported commands and import versioned engine function reference data.'),
 'Diagnostics & playtest':('Existing tools / planned','Draft compiler checks, graph walkthrough and native console; live engine tracing is planned.'),
}

def candidate_script(baseline,key,name,edid,start,decl,body):
    s=deepcopy(baseline)
    if key is None:
        key=allocate(s);s['quests'][key]=dict(name=name.strip(),edid=edid.strip(),priority=50,start=bool(start),stages=[],objectives=[],topics={},background_script=True)
    else:
        if key not in s['quests']:raise ValueError('Quest no longer exists')
        # Existing quest metadata belongs to the quest editor. Preserve runtime identities.
        if is_background_script(s['quests'][key]):s['quests'][key]['background_script']=True
    from ftt.gameplay.alternate_start import LEGACY_NAME
    if name.strip()==LEGACY_NAME and not start and is_background_script(s['quests'][key]):s['quests'][key]['new_game_start']=True
    update_script(s,key,decl,body)
    return s,key


def remove_background_script(app,key,parent,*,from_studio=False):
    """One validated, undoable removal path for both project and script editors."""
    if not app.character_save_ready():return False
    world=app.world;baseline=deepcopy(state(world));q=baseline['quests'].get(key)
    if not q or not is_background_script(q):return False
    studio=getattr(app,'gameplay_studio',None)
    if not from_studio and studio is not None and studio.winfo_exists() and studio.dirty():
        studio.status.set('Save or discard your draft before removing a background script.');studio.lift()
        messagebox.showinfo('Unsaved script edits','Save or discard the open script draft before removing a script.',parent=parent);return False
    try:
        s=deepcopy(baseline);del s['quests'][key]
        candidate=copy(world);candidate.narrative=s;validate(candidate)
        if not messagebox.askyesno('Remove background script?',f"Remove {q['name']} from this project? Existing game saves may depend on it. Republish to update the installed mod. Undo is available.",parent=parent):return False
        if app.world is not world or state(world)!=baseline or not app.character_save_ready():
            raise ValueError('Project changed; select the script again before removing it.')
        exclusions=[k for k in world.export_exclusions if k!='quests:'+key and not k.startswith('topics:'+key+':')]
        app.commit_narrative(s,world.project_characters,'Remove background script',exclusions=exclusions)
        if studio is not None and studio.winfo_exists():
            if studio.key==key:studio.key=None
            studio.reload(force=True);studio.status.set('Background script removed from project.')
        app.workflows.refresh();return True
    except (ValueError,KeyError,TypeError) as e:
        if from_studio:parent.status.set(str(e))
        else:messagebox.showerror('Cannot remove script',str(e),parent=parent)
        return False


def open_studio(app,quest_key=None):
    w=getattr(app,'gameplay_studio',None)
    if w is None or not w.winfo_exists():w=app.gameplay_studio=GameplayStudio(app)
    w.deiconify();w.lift()
    if quest_key is not None:w.open_quest(quest_key)
    return w

class GameplayStudio(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.title('Gameplay Studio');self.geometry('1450x850');self.minsize(1040,680)
        self.world=None;self.baseline=None;self.key=None;self.loaded=None;self.catalog=builtin();self.reference=[];self.loading=False
        self.protocol('WM_DELETE_WINDOW',self.close)
        main=ttk.Frame(self,padding=10);main.pack(fill='both',expand=True)
        ttk.Label(main,text='Gameplay Studio',style='Title.TLabel').pack(anchor='w')
        self.project=tk.StringVar();ttk.Label(main,textvariable=self.project,style='Hint.TLabel').pack(anchor='w',pady=(2,8))
        self.panes=ttk.Panedwindow(main,orient='horizontal');self.panes.pack(fill='both',expand=True)
        nav=ttk.Frame(self.panes,padding=(0,0,8,0));self.panes.add(nav,weight=0)
        ttk.Label(nav,text='Author gameplay',style='Section.TLabel').pack(anchor='w')
        self.nav_buttons={}
        for page,(status,_) in PAGES.items():
            b=ttk.Button(nav,text=page,command=lambda p=page:self.show(p));b.pack(fill='x',pady=(5,0));self.nav_buttons[page]=b
            ttk.Label(nav,text=status,style='Hint.TLabel').pack(anchor='w',padx=8)
        ttk.Separator(nav).pack(fill='x',pady=10);ttk.Button(nav,text='Save reusable script…',command=self.share_script).pack(fill='x',pady=2);ttk.Button(nav,text='Import reusable content…',command=self.import_content).pack(fill='x',pady=2);ttk.Label(nav,text='One project • one mod',style='Hint.TLabel').pack(anchor='w')
        self.center=ttk.Frame(self.panes,padding=(6,0));self.panes.add(self.center,weight=4)
        right=self.right=ttk.Frame(self.panes,padding=(8,0,0,0));self.panes.add(right,weight=1);self.graph_library=False
        ttk.Label(right,text='Function library',style='Section.TLabel').pack(anchor='w')
        ttk.Label(right,text='Search commands or descriptions.',style='Hint.TLabel').pack(anchor='w')
        self.search=tk.StringVar();ttk.Entry(right,textvariable=self.search).pack(fill='x',pady=4);self.search.trace_add('write',lambda *_:self.filter())
        library_rows=ttk.Frame(right);library_rows.pack(fill='both',expand=True);library_rows.rowconfigure(0,weight=1);library_rows.columnconfigure(0,weight=1);self.function_tree=ttk.Treeview(library_rows,columns=('support',),show='tree headings',height=10,selectmode='browse');self.function_tree.heading('#0',text='Function');self.function_tree.heading('support',text='Authoring');self.function_tree.column('#0',width=170,minwidth=110);self.function_tree.column('support',width=105,minwidth=90,stretch=False);self.function_tree.grid(row=0,column=0,sticky='nsew');fs=ttk.Scrollbar(library_rows,orient='vertical',command=self.function_tree.yview);fs.grid(row=0,column=1,sticky='ns');self.function_tree.configure(yscrollcommand=fs.set);self.function_tree.bind('<<TreeviewSelect>>',self.function_detail)
        self.details=tk.Text(right,height=6,width=29,bg=PANEL,fg=FG,wrap='word',state='disabled');self.details.pack(fill='x',pady=5)
        self.insert_button=ttk.Button(right,text='Insert example into script',command=self.insert_function);self.insert_button.pack(fill='x');self.insert_button.state(['disabled'])
        ttk.Button(right,text='Import function reference…',command=self.import_reference).pack(fill='x',pady=4)
        # Runtime evidence is displayed with each function; avoid redundant footer text.
        self.pages={};self.script_page();self.other_pages();self.status=tk.StringVar();foot=ttk.Frame(main);foot.pack(side='bottom',fill='x',pady=(7,0),before=self.panes);ttk.Label(foot,textvariable=self.status,style='Hint.TLabel',wraplength=850).pack(side='left',fill='x',expand=True);ttk.Button(foot,text='Close',command=self.close).pack(side='right')
        self.filter();self.reload();self.show('Events & actions');self.bind('<FocusIn>',self.on_focus,add='+')
        self.bind('<Control-s>',lambda e:(self.save(),'break')[1],add='+')
    def script_page(self):
        f=self.pages['Scripts']=ttk.Frame(self.center)
        ttk.Label(f,text='Scripts',style='Section.TLabel').pack(anchor='w')
        ttk.Label(f,text='Create a background script or select an existing quest to edit its script. GameMode runs repeatedly while active.',style='Hint.TLabel',wraplength=590).pack(anchor='w',fill='x')
        bar=ttk.Frame(f);bar.pack(fill='x',pady=5)
        self.choice=tk.StringVar();self.quests=ttk.Combobox(bar,textvariable=self.choice,state='readonly',width=28);self.quests.pack(side='left',fill='x',expand=True);self.quests.bind('<<ComboboxSelected>>',self.select_quest)
        ttk.Button(bar,text='+ New script',command=self.new).pack(side='left',padx=4);ttk.Button(bar,text='Reload',command=self.reload).pack(side='left');self.remove_button=ttk.Button(bar,text='Remove script…',command=self.remove);self.remove_button.pack(side='left',padx=(4,0))
        meta=ttk.Frame(f);meta.pack(fill='x',pady=(0,5));self.name=tk.StringVar();self.edid=tk.StringVar();self.start=tk.BooleanVar(value=True)
        ttk.Label(meta,text='Name').grid(row=0,column=0,sticky='w');self.name_entry=ttk.Entry(meta,textvariable=self.name);self.name_entry.grid(row=0,column=1,sticky='ew',padx=4);ttk.Label(meta,text='Editor ID').grid(row=1,column=0,sticky='w');self.id_entry=ttk.Entry(meta,textvariable=self.edid);self.id_entry.grid(row=1,column=1,sticky='ew',padx=4);meta.columnconfigure(1,weight=1)
        self.start_check=ttk.Checkbutton(meta,text='Start automatically when game loads',variable=self.start);self.start_check.grid(row=2,column=1,sticky='w')
        ttk.Label(f,text='Persistent variables',style='Section.TLabel').pack(anchor='w');ttk.Label(f,text='One short, long, float, string_var or array_var per line. Existing slots cannot change.',style='Hint.TLabel',wraplength=590).pack(anchor='w')
        self.decl=self.text(f,3);self.decl.pack(fill='x',pady=(2,5));ttk.Label(f,text='GameMode script body',style='Section.TLabel').pack(anchor='w')
        editor=ttk.Frame(f);editor.pack(fill='both',expand=True,pady=(2,4));editor.rowconfigure(0,weight=1);editor.columnconfigure(0,weight=1);self.body=self.text(editor,5);self.body.grid(row=0,column=0,sticky='nsew');sy=ttk.Scrollbar(editor,orient='vertical',command=self.body.yview);sy.grid(row=0,column=1,sticky='ns');sx=ttk.Scrollbar(editor,orient='horizontal',command=self.body.xview);sx.grid(row=1,column=0,sticky='ew');self.body.configure(yscrollcommand=sy.set,xscrollcommand=sx.set);self.body.bind('<KeyRelease>',self.highlight,add='+')
        note=ttk.Label(f,text='Standard scripts compile locally. String/array scripts compile in NVForever (experimental); source is normalized.',style='Hint.TLabel',wraplength=590);note.pack(side='bottom',anchor='w',before=editor)
        bar=ttk.Frame(f);bar.pack(side='bottom',fill='x',pady=(5,0),before=note);ttk.Button(bar,text='Templates…',command=self.open_examples).pack(side='left');ttk.Button(bar,text='Test probes…',command=self.choose_native_example).pack(side='left',padx=3);ttk.Button(bar,text='Choose item…',command=self.pick_item).pack(side='left',padx=3);ttk.Button(bar,text='Save to project',command=self.save,style='Accent.TButton').pack(side='right');ttk.Button(bar,text='Validate',command=self.check).pack(side='right',padx=3)
    def text(self,parent,height):
        t=tk.Text(parent,height=height,width=30,bg=PANEL,fg=FG,insertbackground=FG,undo=True,wrap='none',font=('TkFixedFont',10));t.tag_configure('keyword',foreground=ACC);t.tag_configure('comment',foreground='#86a58c');return t
    def other_pages(self):
        for page,(status,desc) in PAGES.items():
            if page=='Scripts':continue
            f=self.pages[page]=ttk.Frame(self.center);ttk.Label(f,text=page,style='Title.TLabel').pack(anchor='w');ttk.Label(f,text=status+' • '+desc,style='Hint.TLabel',wraplength=850 if page=='Events & actions' else 570).pack(anchor='w',fill='x',pady=(4,12))
            if page=='Variables':
                self.var_tree=ttk.Treeview(f,columns=('name','type'),show='headings');self.var_tree.heading('name',text='Quest / variable');self.var_tree.heading('type',text='Type');self.var_tree.pack(fill='both',expand=True);ttk.Button(f,text='Edit in Scripts',command=lambda:self.show('Scripts')).pack(anchor='w',pady=5)
            elif page=='Quests & dialogue':self.link(f,'Open NPCs & Quests',lambda:self.app.select_workflow('NPCs & Quests'));self.link(f,'Open script editor',lambda:self.show('Scripts'))
            elif page=='Game records':self.link(f,'Open game records',self.app.open_records);self.link(f,'Open Assets & records',lambda:self.app.select_workflow('Assets & records'))
            elif page=='Diagnostics & playtest':self.link(f,'Debug current gameplay draft…',lambda:(self.show('Events & actions'),self.visual.open_debugger()));self.link(f,'Open NVForever console',lambda:__import__('nvforever_console').open_console(self.app));self.link(f,'Playtest full project',self.app.playtest_dialog);self.plan(f,['Draft compiler validation and graph findings','Manual branch walkthrough of one eligible execution pass','Live variables, runtime traces and breakpoints require an engine interface and are not implemented'])
            elif page=='Script attachments':
                self.link(f,'Quest / background scripts',lambda:self.show('Scripts'))
                ttk.Label(f,text='NPC event attachments',style='Section.TLabel').pack(anchor='w',pady=(12,4))
                ttk.Label(f,text='Select an independent project NPC. Attach actions to load, hit, death, combat start/end or loaded gameplay. These use native NPC event blocks and the same node canvas.',style='Hint.TLabel',wraplength=550).pack(anchor='w',fill='x')
                self.actor_tree=ttk.Treeview(f,columns=('name','events','placement'),show='headings',height=7,selectmode='browse')
                for col,title,width in [('name','NPC',210),('events','Events',75),('placement','Placement',105)]:self.actor_tree.heading(col,text=title);self.actor_tree.column(col,width=width,minwidth=65,stretch=col=='name')
                self.actor_tree.configure(height=4);self.actor_tree.pack(fill='both',expand=True,pady=4);self.actor_tree.bind('<Double-1>',lambda e:self.open_actor_events());self.actor_tree.bind('<<TreeviewSelect>>',lambda e:self.actor_actions())
                self.actor_edit=ttk.Button(f,text='Edit NPC events…',command=self.open_actor_events,style='Accent.TButton');self.actor_edit.pack(anchor='w',fill='x');self.actor_edit.state(['disabled'])
                self.actor_hint=tk.StringVar(self);ttk.Label(f,textvariable=self.actor_hint,style='Hint.TLabel',wraplength=550).pack(anchor='w',pady=5)
                ttk.Label(f,text='Object event attachments',style='Section.TLabel').pack(anchor='w',pady=(5,2))
                ttk.Label(f,text='Use a script-free custom Activator from Game records. All placed copies share its event script.',style='Hint.TLabel',wraplength=550).pack(anchor='w',fill='x')
                self.object_tree=ttk.Treeview(f,columns=('name','events'),show='headings',height=4,selectmode='browse')
                for col,title,width in [('name','Custom activator',240),('events','Events',75)]:self.object_tree.heading(col,text=title);self.object_tree.column(col,width=width,minwidth=65,stretch=col=='name')
                self.object_tree.pack(fill='both',expand=True,pady=4);self.object_tree.bind('<Double-1>',lambda e:self.open_object_events());self.object_tree.bind('<<TreeviewSelect>>',lambda e:self.object_actions())
                buttons=ttk.Frame(f);buttons.pack(fill='x');self.object_edit=ttk.Button(buttons,text='Edit object events…',command=self.open_object_events,style='Accent.TButton');self.object_edit.pack(side='left',fill='x',expand=True);ttk.Button(buttons,text='Game records…',command=self.app.open_records).pack(side='right',padx=4)
                self.object_hint=tk.StringVar(self);ttk.Label(f,textvariable=self.object_hint,style='Hint.TLabel',wraplength=550).pack(anchor='w',pady=3)
            elif page=='Events & actions':self.event_concept(f)
            elif page=='Function library':self.plan(f,['Search the catalogue in the right panel','Compiler-supported entries can insert examples','Engine source entries are experimental; imported entries are reference-only','Future: registry extraction, broader source syntax and runtime compatibility checks'])
    def event_concept(self,f):
        from ftt.gameplay.visual_gameplay import VisualEditor
        self.visual=VisualEditor(self,f)
    def link(self,f,label,cmd):ttk.Button(f,text=label,command=cmd).pack(anchor='w',fill='x',pady=4)
    def plan(self,f,rows):
        for row in rows:ttk.Label(f,text=row,wraplength=550).pack(anchor='w',fill='x',pady=5)
    def update_library(self):
        show=self.page!='Events & actions' or self.graph_library
        visible=str(self.right) in self.panes.panes()
        if show and not visible:self.panes.add(self.right,weight=1)
        elif not show and visible:self.panes.forget(self.right)
        if hasattr(self,'visual'):self.visual.library_btn.configure(text='Hide library' if self.graph_library else 'Function library')
    def toggle_graph_library(self):
        self.graph_library=not self.graph_library;self.update_library()
    def show(self,page):
        if hasattr(self,'visual') and not self.visual.graph.commit_inline():return
        for k,f in self.pages.items():f.pack_forget();self.nav_buttons[k].configure(style='Accent.TButton' if k==page else 'TButton')
        self.page=page;self.pages[page].pack(fill='both',expand=True);self.update_library();self.function_detail()
        if page=='Variables':self.refresh_variables()
        if page=='Script attachments':self.refresh_actors()
        if page=='Events & actions':self.visual.refresh()
    def refresh_actors(self):
        if not hasattr(self,'actor_tree'):return
        sel=self.actor_tree.selection();self.actor_tree.delete(*self.actor_tree.get_children())
        for key,d in state(self.app.world)['npcs'].items():
            if d.get('clone'):self.actor_tree.insert('','end',iid=key,values=(d['name'],len(d.get('events',{})), 'Placed' if d.get('placement') else 'Not placed'))
        if sel and self.actor_tree.exists(sel[0]):self.actor_tree.selection_set(sel[0])
        self.actor_actions();self.refresh_objects()
    def refresh_objects(self):
        if not hasattr(self,'object_tree'):return
        from object_events import objects,label
        sel=self.object_tree.selection();self.object_tree.delete(*self.object_tree.get_children());s=state(self.app.world)
        for key,item in objects(self.app.world).items():self.object_tree.insert('','end',iid=key,values=(label(item),len(s.get('object_events',{}).get(key,{}).get('events',{}))))
        if sel and self.object_tree.exists(sel[0]):self.object_tree.selection_set(sel[0])
        self.object_actions()
    def object_actions(self):
        self.object_edit.state(['!disabled'] if self.object_tree.selection() else ['disabled']);self.object_hint.set('Select a custom activator to author activation or load events.' if self.object_tree.get_children() else 'No eligible activators. Duplicate a script-free Activator in Game records, then Add to world.')
    def open_object_events(self):
        sel=self.object_tree.selection()
        if not sel:return
        if self.dirty():messagebox.showinfo('Unsaved script draft','Save or discard the background script draft before editing attachments.',parent=self);return
        if not self.app.character_save_ready():return
        win=getattr(self,'actor_window',None)
        if win is not None and win.winfo_exists():win.lift();return win
        from object_events import objects
        if sel[0] not in objects(self.app.world):self.refresh_objects();return
        from ftt.actors.npc_events_ui import EventEditor
        self.actor_window=EventEditor(self,sel[0],object_mode=True);return self.actor_window
    def actor_actions(self):
        sel=self.actor_tree.selection();self.actor_edit.state(['!disabled'] if sel else ['disabled']);self.actor_hint.set('Choose an NPC to edit its event script.' if self.actor_tree.get_children() else 'Create an independent NPC in NPCs & Quests first. Original NPC scripts are protected.')
    def open_actor_events(self):
        sel=self.actor_tree.selection()
        if not sel:return
        if self.dirty():
            messagebox.showinfo('Unsaved script draft','Save or discard your current background script draft before editing an NPC attachment.',parent=self);return
        if not self.app.character_save_ready():return
        key=sel[0];d=state(self.app.world)['npcs'].get(key)
        if not d or not d.get('clone'):self.refresh_actors();return
        win=getattr(self,'actor_window',None)
        if win is not None and win.winfo_exists():win.lift();return win
        from ftt.actors.npc_events_ui import EventEditor
        self.actor_window=EventEditor(self,key);return self.actor_window
    def commit(self,s,label,world):
        # Event editor changes only the NPC's event fields and script items.
        if world is not self.app.world or self.dirty() or not self.app.character_save_ready():raise ValueError('Finish the active draft or publishing before saving NPC events.')
        candidate=copy(world);candidate.narrative=s;validate(candidate)
        self.app.commit_narrative(s,world.project_characters,label);self.reload(force=True);self.refresh_actors();self.app.workflows.refresh();self.status.set('Event script saved to project.')
    def text_value(self,t):return t.get('1.0','end-1c')
    def draft(self):return (self.name.get(),self.edid.get(),self.start.get(),self.text_value(self.decl),self.text_value(self.body))
    def dirty(self):return self.loaded is not None and (self.draft()!=self.loaded or bool(getattr(self,'registered',{})) or bool(getattr(self,'registered_cells',{})) or (hasattr(self,'visual') and (self.visual.graph.layout_dirty or self.visual.graph.pending_inline())))
    def discard(self):return not self.dirty() or messagebox.askyesno('Discard script draft?','Unsaved script changes will be lost. Continue?',parent=self)
    def attachment_pending(self):
        w=getattr(self,'actor_window',None)
        return bool(w is not None and w.winfo_exists() and w.dirty())
    def close(self):
        w=getattr(self,'actor_window',None)
        if w is not None and w.winfo_exists():
            w.close()
            if w.winfo_exists():return
        if self.discard():self.destroy()
    def on_focus(self,event=None):
        if self.world is not self.app.world or self.baseline!=state(self.app.world):
            if self.dirty():self.status.set('Project changed. Draft retained; reload before saving (discard confirmation).')
            else:self.reload(force=True)
    def reload(self,force=False):
        if not force and not self.discard():return
        old=self.key if self.world is self.app.world else None;self.world=self.app.world;self.baseline=deepcopy(state(self.world));self.project.set('Project: '+self.world.name+'  •  Scripts publish with the full project');self.mapping={f'{q["name"]} [{q["edid"]}] — '+('Background script' if is_background_script(q) else 'Quest'):k for k,q in self.baseline['quests'].items()};self.quests.configure(values=list(self.mapping));self.load(old if old in self.baseline['quests'] else next((k for k,q in self.baseline['quests'].items() if is_background_script(q)),None));self.status.set('Loaded current project.');self.refresh_variables();self.refresh_actors()
    def load(self,key):
        if hasattr(self,'visual'):self.visual.graph.cancel_inline()
        self.key=key;self.registered={};self.registered_cells={};q=self.baseline['quests'].get(key) if key else None
        for w in (self.name_entry,self.id_entry,self.start_check):w.state(['!disabled'])
        self.name.set(q['name'] if q else 'New gameplay script');self.edid.set(q['edid'] if q else 'FTT_Gameplay_'+str(self.baseline['next']));self.start.set(q['start'] if q else True)
        self.choice.set(next((label for label,k in self.mapping.items() if k==key),'New script draft'))
        self.decl.delete('1.0','end');self.body.delete('1.0','end')
        if q:
            self.decl.insert('1.0','\n'.join(r['type']+' '+r['name'] for r in variables(q)));self.body.insert('1.0',compile_topic(q.get('script',{}),self.baseline,scope=key)[0]);self.name_entry.state(['disabled']);self.id_entry.state(['disabled']);self.start_check.state(['disabled'])
        self.remove_button.state(['!disabled'] if q and is_background_script(q) else ['disabled'])
        self.loaded=self.draft();self.highlight()
        if hasattr(self,'visual'):
            self.visual.pending_repeat=False;self.visual.refresh();self.visual.graph.restore_layout(q.get('graph_layout') if q else None,self.text_value(self.body))
    def new(self):
        if self.discard():
            if self.world is not self.app.world or self.baseline!=state(self.app.world):self.reload(force=True)
            self.load(None);self.status.set('New background script draft; no project changes until saved.')
    def open_quest(self,key):
        stale=self.world is not self.app.world or self.baseline!=state(self.app.world)
        if not stale and self.key==key:
            self.show('Events & actions' if is_background_script(self.baseline['quests'].get(key,{})) else 'Scripts');return True
        if not self.discard():return False
        if stale:self.reload(force=True)
        if key not in self.baseline['quests']:
            self.status.set('Quest no longer exists.');return False
        self.load(key);self.show('Events & actions' if is_background_script(self.baseline['quests'][key]) else 'Scripts');self.status.set('Loaded saved project script.');return True
    def select_quest(self,event=None):
        key=self.mapping.get(self.choice.get())
        if key is None:return
        if not self.discard():self.choice.set(next((label for label,k in self.mapping.items() if k==self.key),'New script draft'));return
        if self.world is not self.app.world or self.baseline!=state(self.app.world):self.reload(force=True);return
        self.load(key)
    def check(self):
        if hasattr(self,'visual') and not self.visual.graph.commit_inline():return None
        try:
            if self.world is not self.app.world or self.baseline!=state(self.world):raise ValueError('Project changed; reload before saving.')
            base=deepcopy(self.baseline)
            if self.registered:base.setdefault('script_items',{}).update(self.registered)
            if self.registered_cells:base.setdefault('visit_cells',{}).update(self.registered_cells)
            s,key=candidate_script(base,self.key,*self.draft());candidate=copy(self.world);candidate.narrative=s;validate(candidate);__import__('ftt.gameplay.script_references', fromlist=["*"]).validate_interactions(candidate,s,self.app.game_master);parts=dict(compile_script(key,s));self.status.set(__import__("native_quest_source").status(s["quests"][key],len(parts["SCDA"])));return s,key
        except (ValueError,KeyError,TypeError,UnicodeError) as e:self.status.set(str(e));return None
    def save(self):
        if not self.app.character_save_ready():self.status.set('Finish the active publishing or character save before committing scripts.');return
        result=self.check()
        if result:
            s,key=result
            from ftt.gameplay.gameplay_graph import source_digest
            canonical=compile_topic(s['quests'][key].get('script',{}),s,scope=key)[0]
            q=s['quests'][key];old=q.get('graph_layout');graph=self.visual.graph
            if graph.layout_dirty:
                layout=graph.saved_layout(canonical,self.text_value(self.body))
                if layout is not None:q['graph_layout']=layout
                else:q.pop('graph_layout',None)
            elif old and old.get('source')!=source_digest(canonical):q.pop('graph_layout',None)
            self.app.commit_narrative(s,self.world.project_characters,'Save gameplay script');self.key=key;self.reload(force=True);self.app.workflows.refresh();self.status.set('Saved to project. '+__import__('native_quest_source').status(s['quests'][key],len(dict(compile_script(key,s))['SCDA'])))
    def remove(self):
        if not self.app.character_save_ready():return
        if self.world is not self.app.world or self.baseline!=state(self.world):self.status.set('Project changed; reload before removing.');return
        q=self.baseline['quests'].get(self.key)
        if not q or not is_background_script(q) or not self.discard():return
        remove_background_script(self.app,self.key,self,from_studio=True)
    def refresh_variables(self):
        self.var_tree.delete(*self.var_tree.get_children())
        for q in state(self.app.world)['quests'].values():
            for v in variables(q):self.var_tree.insert('','end',values=(q['edid']+'.'+v['name'],v['type']))
    def share_script(self):
        try:
            if self.dirty() or self.world is not self.app.world or self.baseline!=state(self.app.world):raise ValueError('Save your script and reload the project before sharing.')
            if not self.key or not is_background_script(self.baseline['quests'][self.key]):raise ValueError('Select a saved background script. Use Project library for full quests and other content.')
            from ftt.projects.portable_content import prepare,write_new
            from ftt.projects.saved_projects import register
            candidate,review=prepare(self.world,[('quest',self.key)],self.app.game_master,self.name.get()+' template')
            if not messagebox.askyesno('Save reusable script',review+'\n\nOnly share resources you have permission to redistribute.',parent=self):return
            path=filedialog.asksaveasfilename(parent=self,defaultextension='.ftt',filetypes=[('Reusable FTT project','*.ftt')])
            if path:write_new(path,candidate);register(self.app.preferences_path,path,group='Reusable content');self.status.set('Reusable script saved. Import into another project to edit it independently.')
        except Exception as exc:messagebox.showerror('Cannot share script',str(exc),parent=self)
    def import_content(self):
        a=self.app
        if not a.project:self.status.set('Create or open a named project first.');return
        if not a.publish_ready() or not a.prepare_location_change():return
        path=filedialog.askopenfilename(parent=self,filetypes=[('Reusable FTT project','*.ftt')])
        if not path:return
        try:
            from pathlib import Path
            from session import stamp
            from ftt.projects.portable_content import read,import_review
            if Path(path).resolve()==Path(a.project).resolve():raise ValueError('Choose a different project.')
            a.end_stroke();a.finish_edit();a.settings();original=a.world;destination=a.project
            source,source_stamp=read(path);candidate,review=import_review(source,original,a.game_master)
            if not messagebox.askyesno('Import reusable content',review+'\n\nAdd independent copies to your open project? This is undoable.',parent=self):return
            if stamp(path)!=source_stamp or a.world is not original or a.project!=destination:raise ValueError('Source or destination changed; review again.')
            before=set(state(original)['quests']);a.snapshot('Import reusable content');a.activate_exterior(candidate);a.finish_edit();a.queue_project_autosave();a.workflows.refresh();self.reload(force=True)
            new=[k for k in self.baseline['quests'] if k not in before and is_background_script(self.baseline['quests'][k])]
            if new:self.load(new[0]);self.show('Events & actions')
            self.status.set('Reusable content imported. Save the project to retain the changes.')
        except Exception as exc:messagebox.showerror('Cannot import content',str(exc),parent=self)
    def open_examples(self):
        if not self.visual.graph.commit_inline():return
        from ftt.gameplay.gameplay_examples import open_library
        w=getattr(self,'examples_window',None)
        if w is not None and w.winfo_exists():w.lift();return w
        self.examples_window=open_library(self);return self.examples_window
    def load_example(self,example,actor=None):
        from ftt.gameplay.gameplay_examples import build
        from ftt.gameplay.script_references import validate_interactions
        if not self.visual.graph.commit_inline():return False
        if self.world is not self.app.world or self.baseline!=state(self.world):raise ValueError('Project changed; reload before loading an example.')
        decl,body=build(example,actor);edid='FTT_Gameplay_'+str(self.baseline['next'])
        updated,key=candidate_script(self.baseline,None,example.name,edid,example.start,decl,body)
        candidate=copy(self.world);candidate.narrative=updated;validate(candidate);validate_interactions(candidate,updated,self.app.game_master)
        if not self.discard():return False
        self.load(None);self.name.set(example.name);self.start.set(example.start);self.visual.apply(decl,body);self.show('Events & actions');self.status.set('Example loaded as a new draft. Review, edit and save to project when ready.' if example.start else 'New Game script: save it, build the project and select New Game. The project automatically configures startup; the player chooses SPECIAL in game.');return True
    def example(self):
        if self.text_value(self.body).strip() or self.text_value(self.decl).strip():
            self.status.set('Guarded example requires empty declarations and body.');return
        self.decl.insert('1.0','short Granted');self.body.insert('1.0','If Granted == 0\n    Player.AddItem Caps001 100\n    Set Granted to 1\nEndIf');self.highlight();self.status.set('Example grants caps once per saved quest state, not once per game launch.')
    def choose_native_example(self):
        menu=tk.Menu(self,tearoff=False)
        menu.add_command(label='Array / string probe (100 caps)',command=self.native_example)
        menu.add_command(label='Player stats probe (137 caps)',command=self.player_example)
        menu.add_command(label='Connected values probe (223 caps)',command=self.dataflow_example)
        menu.add_command(label='Delayed reward probe (241 caps)',command=self.timer_example)
        menu.add_command(label='Inventory threshold probe (257 caps)',command=self.event_example)
        menu.add_command(label='Combat state probe (269 caps)',command=self.combat_example)
        menu.tk_popup(self.winfo_pointerx(),self.winfo_pointery())
    def combat_example(self):
        from ftt.gameplay.gameplay_events import wrap,KINDS
        if self.text_value(self.body).strip() or self.text_value(self.decl).strip():
            self.status.set('Combat probe requires an empty draft.');return
        decl,body=wrap('','Player.AddItem Caps001 269',KINDS[3],'Player',1,False)
        self.visual.apply(decl,body);self.show('Events & actions');self.status.set('Combat probe: grant 269 caps once when enemies fight or actively hunt the player. Already in combat counts.')
    def event_example(self):
        from ftt.gameplay.gameplay_events import wrap,KINDS
        if self.text_value(self.body).strip() or self.text_value(self.decl).strip():
            self.status.set('Inventory probe requires an empty draft.');return
        decl,body=wrap('','Player.AddItem Caps001 257',KINDS[0],'Caps001',500,False)
        self.visual.apply(decl,body);self.show('Events & actions');self.status.set('Inventory probe: grant 257 caps once when the player has at least 500 caps. Already meeting the threshold counts.')
    def timer_example(self):
        from ftt.gameplay.gameplay_timers import wrap
        if self.text_value(self.body).strip() or self.text_value(self.decl).strip():
            self.status.set('Timer probe requires an empty draft.');return
        decl,body=wrap('','Player.AddItem Caps001 241',10,'delay');self.visual.apply(decl,body);self.show('Events & actions');self.status.set('Timer probe: grant 241 caps once after 10 active gameplay seconds. Save and publish to verify.')
    def dataflow_example(self):
        from ftt.gameplay.gameplay_dataflow import example
        if self.text_value(self.body).strip() or self.text_value(self.decl).strip():
            self.status.set('Connected values probe requires empty declarations and body.');return
        decl,body=example();self.visual.apply(decl,body);self.show('Events & actions');self.status.set('Connected values probe: reads the player level, passes it to a numeric local and grants 223 caps once if positive.')
    def player_example(self):
        from ftt.gameplay.native_gameplay_calls import EXAMPLE_DECL,EXAMPLE_BODY
        if self.text_value(self.body).strip() or self.text_value(self.decl).strip():
            self.status.set('Player probe requires empty declarations and body.');return
        self.decl.insert('1.0',EXAMPLE_DECL);self.body.insert('1.0',EXAMPLE_BODY);self.highlight();self.status.set('Experimental: grants 137 caps if all three player-stat queries succeed. No stat changes.')
    def native_example(self):
        from native_quest_source import EXAMPLE_DECL,EXAMPLE_BODY
        if self.text_value(self.body).strip() or self.text_value(self.decl).strip():
            self.status.set('NVF example requires empty declarations and body.');return
        self.decl.insert('1.0',EXAMPLE_DECL);self.body.insert('1.0',EXAMPLE_BODY);self.highlight();self.status.set('Experimental: grants 100 caps only if native array and string operations both succeed.')
    def pick_item(self):
        if not self.app.game_master:self.status.set('Connect game data before selecting items.');return
        from ftt.narrative.quest_item_picker import QuestItemPicker
        from ftt.gameplay.script_inventory import register,label,project_options
        def apply(n,count):
            if self.world is not self.app.world or self.baseline!=state(self.world):raise ValueError('Project changed; reload before choosing an item.')
            s=deepcopy(self.baseline);s.setdefault('script_items',{}).update(self.registered);register(s,n,self.app.game_master,self.world);self.registered=dict(s['script_items']);self.body.insert('insert',f'Player.AddItem {label(s,n)} {count}\n');self.highlight()
        return QuestItemPicker(self,self.app.game_master,apply,with_quantity=True,project=self.baseline,registry_items=project_options(self.world),app=self.app,registry_provider=project_options,creation_types=__import__('ftt.gameplay.script_inventory', fromlist=["*"]).TYPES)
    def highlight(self,event=None):
        t=self.body
        for tag in ('keyword','comment'):t.tag_remove(tag,'1.0','end')
        names={r.name.casefold() for r in self.catalog}|{'else','elseif','endif','to'}
        for i,line in enumerate(self.text_value(t).splitlines(),1):
            text,sep,_=line.partition(';')
            for m in re.finditer(r'[A-Za-z_][A-Za-z0-9_.]*',text):
                if m.group().casefold() in names:t.tag_add('keyword',f'{i}.{m.start()}',f'{i}.{m.end()}')
            if sep:t.tag_add('comment',f'{i}.{len(text)}',f'{i}.end')
    def filter(self):
        q=self.search.get().casefold();self.visible=[r for r in self.catalog+self.reference if q in ' '.join((r.name,r.category,r.description,r.origin,*r.aliases)).casefold()];self.function_tree.delete(*self.function_tree.get_children())
        for i,r in enumerate(self.visible):self.function_tree.insert('','end',iid=str(i),text=r.name,values=('Attached event' if r.attachment_only else 'Engine source' if r.source_backend else 'Local compiler' if r.compiler else 'Reference',))
        self.function_detail()
    def selected_function(self):
        selected=self.function_tree.selection();return self.visible[int(selected[0])] if selected else None
    def function_detail(self,event=None):
        r=self.selected_function();self.details.configure(state='normal');self.details.delete('1.0','end');self.insert_button.state(['disabled'])
        if r:
            self.details.insert('1.0',f'{r.name} • {r.origin}\n{r.signature or "Signature unknown"}\n{r.description}\nRuntime: {r.runtime}'+(' (imported claim)' if not r.compiler and not r.source_backend else ' (not tested on your build)')+f'\nEvidence: {r.evidence}'+(f'\nRevision: {r.revision}' if r.revision else '')+(f'\nBinary SHA-256: {r.binary_sha256}' if r.binary_sha256 else ''))
            if not r.attachment_only and (r.compiler or r.source_backend) and r.signature and getattr(self,'page',None)=='Scripts':self.insert_button.state(['!disabled'])
        else:self.details.insert('1.0','Select a function to view its syntax, purpose and compatibility evidence.')
        self.details.configure(state='disabled')
    def insert_function(self):
        r=self.selected_function()
        if r and not r.attachment_only and (r.compiler or r.source_backend) and r.signature and self.page=='Scripts':self.body.insert('insert',r.signature+'\n');self.highlight();self.status.set('Example inserted; replace placeholder arguments before validating.')
    def import_reference(self):
        path=filedialog.askopenfilename(parent=self,title='Import normalized function reference',filetypes=[('JSON','*.json')])
        if path:
            try:self.reference=load_reference(path);self.filter();self.status.set(f'Loaded {len(self.reference)} reference entries. No compiler or runtime support enabled.')
            except (OSError,ValueError,TypeError) as e:self.status.set(str(e))
