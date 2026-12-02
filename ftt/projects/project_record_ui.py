"""Shared project record selector, location assignments, and usage navigation."""
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from window_policy import EditorWindow
from ftt.records.record_usage import labels,key_for_edit
from location_environment import EXTERIOR,INTERIOR,ORIGINAL_EXTERIOR


def open_record(app,key):
    win=app.open_records()
    if win is None:return
    def open_when_ready():
        if not win.winfo_exists():return
        if win.busy:win.after(80,open_when_ready);return
        if win.index is None:win.status.set('Load game sources to open this record.');return
        win.open_identity(key)
    open_when_ready();return win

class ProjectPicker(ttk.Frame):
    """Filter saved project records by accepted signatures; stable IDs, not names."""
    def __init__(self,parent,options,selected=None):
        super().__init__(parent);self.options=sorted(options,key=lambda r:(r[0][0]!='project',r[1].casefold(),str(r[0])));self.value=selected;self.query=tk.StringVar(self);self.query.trace_add('write',lambda *_:self.refresh())
        self.hint=tk.StringVar(self);ttk.Label(self,textvariable=self.hint,style='Hint.TLabel',wraplength=330).pack(side='bottom',fill='x',pady=(4,0))
        ttk.Label(self,text='Search compatible records',style='Hint.TLabel').pack(anchor='w')
        ttk.Entry(self,textvariable=self.query).pack(fill='x',pady=(0,4));self.tree=ttk.Treeview(self,columns=('type','source'),show='tree headings',selectmode='browse',height=8);self.tree.heading('#0',text='Record');self.tree.heading('type',text='Type');self.tree.heading('source',text='Source');self.tree.column('type',width=65,stretch=False);self.tree.column('source',width=85,stretch=False);scroll=ttk.Scrollbar(self,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.tree.pack(side='left',fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',self.select);self.refresh()
    @staticmethod
    def source(key):return 'Project' if key[0]=='project' else 'Game' if key[0]=='game' else 'Override'
    def refresh(self):
        self.tree.delete(*self.tree.get_children());words=self.query.get().casefold().split()
        self.tree.insert('','end',iid='none',text='Default / unassigned')
        for key,name,typ,kind in self.options:
            source=self.source(key)
            if all(q in f'{name} {typ} {source}'.casefold() for q in words):self.tree.insert('','end',iid=str(key[1]),text=name,values=(typ,source))
        iid=str(self.value) if self.value is not None else 'none'
        if self.tree.exists(iid):self.tree.selection_set(iid);self.tree.see(iid)
        self.update_hint()
    def update_hint(self):
        name=next((name for key,name,_,_ in self.options if key[1]==self.value),'Default / unassigned' if self.value is None else 'Missing record')
        hidden=self.value is not None and not self.tree.exists(str(self.value))
        self.hint.set('Selected: '+name+(' (hidden by search; clear search to see it)' if hidden else ''))
    def select(self,event=None):
        sel=self.tree.selection()
        if sel:self.value=None if sel[0]=='none' else sel[0] if sel[0].startswith('game:') else int(sel[0]);self.update_hint()

class EnvironmentDialog(EditorWindow):
    def __init__(self,app,cell,original=False):
        super().__init__(app);self.app=app;self.slot=app.world.world_slot;self.cell=cell;self.is_original=original;self.world_token=id(app.world);self.game_source=app.game_master;self.title('Environment records');self.geometry('650x540');self.minsize(520,400)
        w=app.world;target=w.original_areas[str(cell)] if original else vars(w) if cell is None else next(c for c in w.interiors if c['slot']==cell);self.target=target;self.original=dict(target.get('environment',{}));self.values=dict(self.original);self.registry=w.record_registry;self.schema=(INTERIOR if target.get('grid') is None else ORIGINAL_EXTERIOR) if original else EXTERIOR if cell is None else INTERIOR;self.options=[];self.current=None
        frame=ttk.Frame(self,padding=12);frame.pack(fill='both',expand=True);ttk.Label(frame,text=target['name']+' — Environment',style='Section.TLabel').pack(anchor='w');ttk.Label(frame,text='Assign project or official game definitions. Unassigned retains the original/default value. Changes are exported in-game; viewport preview is unchanged.',wraplength=580,style='Hint.TLabel').pack(anchor='w',pady=5)
        self.status=tk.StringVar(self,value='Loading compatible project records…');ttk.Label(frame,textvariable=self.status,wraplength=570).pack(anchor='w');self.field=tk.StringVar(self);self.combo=ttk.Combobox(frame,textvariable=self.field,state='disabled',values=[v[0] for v in self.schema.values()]);self.combo.pack(fill='x',pady=4);self.combo.bind('<<ComboboxSelected>>',self.change_field);self.panel=ttk.Frame(frame);self.panel.pack(fill='both',expand=True);self.picker=None
        bar=ttk.Frame(frame);bar.pack(fill='x',pady=6);self.create_btn=ttk.Button(bar,text='+ Create definition…',command=self.create_definition,state='disabled');self.create_btn.pack(side='left');ttk.Button(bar,text='Edit selected definition',command=self.edit).pack(side='left',padx=4);ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');self.apply_btn=ttk.Button(bar,text='Apply',command=self.commit,state='disabled');self.apply_btn.pack(side='right',padx=5)
        from ftt.projects.project_records import official_paths
        paths=list(official_paths(app.game_master).values());self.future=app.record_index_service.request(paths);self.poll()
    def poll(self):
        if not self.future.done():self.after(60,self.poll);return
        try:self.index=self.future.result();self.options=labels(self.registry,self.index)
        except Exception as e:self.status.set('Unable to index project records: '+str(e));return
        from location_environment import game_token
        types={v[1] for v in self.schema.values()}
        from dlc import NAMES
        self.options.extend((('game',game_token(n)),f'{e.edid or e.name} · {NAMES[n>>24]}',e.typ,'game') for n,e in sorted(self.app.game_master.entries.items(),key=lambda v:(v[1].edid.casefold(),v[0])) if e.typ in types and n>>24 in NAMES)
        self.combo.configure(state='readonly');self.combo.current(0);self.change_field();self.apply_btn.configure(state='normal');self.create_btn.configure(state='normal')
    def stash(self):
        if self.current is not None and self.picker is not None:
            if self.picker.value is None:self.values.pop(self.current,None)
            else:self.values[self.current]=self.picker.value
    def change_field(self,event=None):
        self.stash();self.current=next(k for k,v in self.schema.items() if v[0]==self.field.get());typ=self.schema[self.current][1]
        if self.picker:self.picker.destroy()
        self.picker=ProjectPicker(self.panel,[r for r in self.options if r[0][0] in ('project','game') and r[2]==typ],self.values.get(self.current));self.picker.pack(fill='both',expand=True);names={k[1]:n for k,n,t,_ in self.options if k[0] in ('project','game')};summary=' · '.join(f'{self.schema[k][0]}: {names.get(n,str(n))}' for k,n in self.values.items());self.status.set(summary or 'No environment assignments. Select an existing record or create one in Record Studio.')
    def create_definition(self):
        if self.current is None:return
        from contextual_creation import ContextCreation
        field=self.current;typ=self.schema[field][1]
        if self.app.world.record_registry!=self.registry:
            messagebox.showerror('Environment','Project records changed. Reopen this dialog.',parent=self);return
        def selected(local):
            self.registry=self.app.world.record_registry;self.game_source=self.app.game_master
            self.options=[r for r in self.options if r[0][0]=='game']+labels(self.registry,self.index)
            self.picker.value=local;self.change_field()
        return ContextCreation(self,self.app,{typ},selected)
    def edit(self):
        if self.picker and self.picker.value is not None:
            from location_environment import game_id
            from dlc import NAMES
            n=game_id(self.picker.value)
            open_record(self.app,(NAMES[n>>24].lower(),n&0xffffff) if n is not None else ('project',self.picker.value))
    def commit(self):
        self.stash();a=self.app;w=a.world
        if id(w)!=self.world_token or a.game_master is not self.game_source or w.world_slot!=self.slot or w.record_registry!=self.registry or getattr(a,'_publish_busy',False):messagebox.showerror('Environment','Project changed. Reopen this dialog before applying.',parent=self);return
        target=w.original_areas.get(str(self.cell)) if self.is_original else vars(w) if self.cell is None else next((c for c in w.interiors if c['slot']==self.cell),None)
        if target is not self.target or target.get('environment',{})!=self.original:messagebox.showerror('Environment','Location changed. Reopen this dialog.',parent=self);return
        if self.values!=self.original and self.is_original:
            from original_scenery import commit_area
            try:commit_area(a,self.cell,'Assign original environment records',environment=dict(self.values))
            except ValueError as e:messagebox.showerror('Environment',str(e),parent=self);return
            a.status.set('Environment assignments saved to project.');self.destroy();return
        if self.values!=self.original:
            from location_environment import validate
            a.snapshot_fields('Assign environment records',() if self.is_original else ('environment',) if self.cell is None else ('interiors',),('original_areas',) if self.is_original else ());target['environment']=dict(self.values)
            try:validate(w,{k[1]:t for k,n,t,_ in self.options if k[0]=='project'})
            except ValueError as e:target['environment']=self.original;a.history_pending=None;messagebox.showerror('Environment',str(e),parent=self);return
            a.finish_edit();a.status.set('Environment assignments saved to project.')
        self.destroy()

def open_environment(app,cell=None,original=False):
    if not app.require_master():return
    win=getattr(app,'environment_window',None)
    if win and win.winfo_exists():win.lift();return win
    if original:
        from original_locations import checked
        try:checked(app.game_master,cell)
        except ValueError as e:messagebox.showerror('Environment',str(e),parent=app);return
        if str(cell) not in app.world.original_areas:return
    elif cell is not None and not any(c['slot']==cell for c in app.world.interiors):return
    app.environment_window=EnvironmentDialog(app,cell,original);return app.environment_window
