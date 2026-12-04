"""Manage named fast-travel destinations in the shared project."""
import math
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from dark_dialogs import messagebox
from window_policy import EditorWindow,center_dialog
from ftt.travel.map_markers import rows,put,ICONS,AVAILABILITY,heading_base
from multiworld import worlds
from guided_workflows import scope


def open_manager(app):
    win=getattr(app,'map_marker_manager',None)
    if win is not None and win.winfo_exists():win.lift();return win
    win=MarkerManager(app);app.map_marker_manager=win;return win


class MarkerManager(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.project_scope=scope(app);self.title('Map markers · Fast travel');self.geometry('780x520');self.minsize(580,380);self.transient(app)
        f=ttk.Frame(self,padding=14);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Fast travel destinations',style='Title.TLabel').pack(anchor='w')
        ttk.Label(f,text='Named locations on the Pip-Boy map. Choose how players discover them and where they arrive. These are separate from door connections.',style='Hint.TLabel',wraplength=680).pack(fill='x',pady=(4,12))
        self.tree=ttk.Treeview(f,columns=('location','availability'),show='tree headings',selectmode='browse');self.tree.heading('#0',text='Map name');self.tree.heading('location',text='Location');self.tree.heading('availability',text='Availability');self.tree.column('#0',width=220);self.tree.column('location',width=190);self.tree.column('availability',width=180);self.tree.pack(fill='both',expand=True)
        bar=ttk.Frame(f);bar.pack(fill='x',pady=8)
        for label,fn in [('New destination…',self.new),('Edit selected…',self.edit),('Remove',self.remove)]:ttk.Button(bar,text=label,command=fn).pack(side='left',padx=(0,5))
        ttk.Button(bar,text='Close',command=self.destroy).pack(side='right');self.note=tk.StringVar(self);ttk.Label(f,textvariable=self.note,style='Hint.TLabel',wraplength=680).pack(fill='x');self.tree.bind('<Double-1>',lambda e:self.edit());self.refresh();center_dialog(self,app)
    def valid(self):
        if scope(self.app)!=self.project_scope:self.note.set('The project changed. Reopen Map markers.');return False
        return True
    def refresh(self):
        if not self.valid():return
        w=self.app.world;ws=worlds(w);self.tree.delete(*self.tree.get_children());rev={v:k for k,v in AVAILABILITY.items()}
        for k,d in rows(w).items():
            location=ws[d['world']].name if d['cell'] is None else w.original_areas[str(d['cell'])]['name']
            self.tree.insert('', 'end',iid=k,text=d['name'],values=(location,rev[d['flags']]))
        self.note.set(f'{len(rows(w))} saved destination(s). Changes are undoable and included when publishing.')
    def new(self):
        if self.valid():MarkerDraft(self)
    def edit(self):
        if self.valid() and self.tree.selection():MarkerDraft(self,self.tree.selection()[0])
    def remove(self):
        if not self.valid() or not self.tree.selection():return
        k=self.tree.selection()[0]
        if not messagebox.askyesno('Remove destination','Remove this fast travel destination? Buildings and doors are kept.',parent=self):return
        candidate=deepcopy(self.app.world);candidate.map_markers['items'].pop(k,None);self.commit(candidate,'Remove fast travel destination')
    def commit(self,candidate,label):
        candidate.validate();self.app.commit_scoped_world(label,candidate);self.app.sync();self.app.queue_project_autosave();self.refresh()


class MarkerDraft(EditorWindow):
    def __init__(self,manager,key=None):
        super().__init__(manager);self.manager=manager;self.app=manager.app;self.key=key;self.revision=getattr(self.app,'workspace_revision',0);w=self.app.world;d=deepcopy(rows(w).get(key,{}));self.title('Edit fast travel destination' if d else 'Create fast travel destination');self.geometry('650x500');self.minsize(560,430);self.transient(manager)
        self.targets={f'{v.name} · Project exterior {s+1}':(s,None) for s,v in worlds(w).items() if not v.draft_anchor}
        self.targets.update({f'{a["name"]} · Original ({", ".join(map(str,a["grid"]))})':(d.get('world',w.world_slot),int(cid)) for cid,a in w.original_areas.items() if a.get('grid') is not None})
        initial=next((k for k,v in self.targets.items() if v==(d.get('world',w.world_slot),d.get('cell'))),next(iter(self.targets),''));self.location=tk.StringVar(self,value=initial)
        self.name=tk.StringVar(self,value=d.get('name',''));self.icon=tk.StringVar(self,value=next((k for k,v in ICONS.items() if v==d.get('icon')),'Settlement'));self.availability=tk.StringVar(self,value=next((k for k,v in AVAILABILITY.items() if v==d.get('flags')),'Discover by visiting'));self.pose={k:tk.StringVar(self,value=str(d.get(k,0))) for k in ('x','y','z','angle')};self.note=tk.StringVar(self)
        f=ttk.Frame(self,padding=14);f.pack(fill='both',expand=True);ttk.Label(f,text='Name and discovery',style='Title.TLabel').pack(anchor='w')
        for label,var,opts in [('Map name',self.name,None),('Outdoor location',self.location,list(self.targets)),('Map icon',self.icon,list(ICONS)),('Availability',self.availability,list(AVAILABILITY))]:
            r=ttk.Frame(f);r.pack(fill='x',pady=4);ttk.Label(r,text=label,width=17).pack(side='left');b=ttk.Entry(r,textvariable=var) if opts is None else ttk.Combobox(r,textvariable=var,values=opts,state='readonly');b.pack(side='left',fill='x',expand=True)
            if var is self.location:b.bind('<<ComboboxSelected>>',lambda e:self.reset_pose())
        ttk.Label(f,text='Player arrival',style='Section.TLabel').pack(anchor='w',pady=(12,3));ttk.Label(f,text='Choose a clear outdoor surface. The green marker controls both position and facing. You can also enter exact game coordinates.',style='Hint.TLabel',wraplength=580).pack(fill='x')
        r=ttk.Frame(f);r.pack(fill='x',pady=6)
        for k in self.pose:ttk.Label(r,text=k.upper()).pack(side='left',padx=(0,3));ttk.Entry(r,textvariable=self.pose[k],width=8).pack(side='left',fill='x',expand=True,padx=(0,7))
        ttk.Button(f,text='Place / rotate in 3D…',command=self.visual).pack(anchor='w',pady=4)
        ttk.Label(f,textvariable=self.note,style='Hint.TLabel',wraplength=580).pack(fill='x',pady=8)
        bar=ttk.Frame(f);bar.pack(side='bottom',fill='x');ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');ttk.Button(bar,text='Save destination',style='Accent.TButton',command=self.save).pack(side='right',padx=6)
        if not d:self.reset_pose()
        center_dialog(self,manager);self.grab_set()
    def valid(self):
        if not self.manager.valid() or getattr(self.app,'workspace_revision',0)!=self.revision:self.note.set('Project changed. Close and reopen this editor.');return False
        return True
    def reset_pose(self):
        t=self.targets.get(self.location.get())
        if not t:self.note.set('Create an exterior or include an original outdoor location first.');return
        slot,cid=t;w=self.app.world
        if cid is None:
            v=worlds(w)[slot];x,y=v.size*2048,v.height_cells*2048;z=v.height(x,y)+8
        else:
            gx,gy=w.original_areas[str(cid)]['grid'];x=(gx+.5)*4096;y=(gy+.5)*4096;z=0
            try:
                from ftt.travel.map_markers import original_height
                z=original_height(w,self.app.game_master,cid,x,y)+8
            except (ValueError,KeyError,OSError):
                z=0
            self.note.set('Use the 3D placement tool to confirm the ground height and choose a clear arrival.')
        for k,value in zip(self.pose,(x,y,z,0)):self.pose[k].set(str(value))
    def position(self):return {k:float(v.get()) for k,v in self.pose.items()}
    def visual(self):
        if not self.valid():return
        try:
            slot,cid=self.targets[self.location.get()];p=self.position();v=worlds(self.app.world)[slot];base=heading_base(self.app.game_master)
            from ftt.travel.arrival import explicit_landing
            from ftt.projects.project_landing_ui import ProjectLandingEditor
            fixed=dict(base=base,x=p['x'],y=p['y'],offset=p['z']-(v.height(p['x'],p['y']) if cid is None else 0),angle=p['angle'],scale=1.)
            def accept(manual):
                for k,val in (manual or p).items():self.pose[k].set(str(val))
            win=ProjectLandingEditor(self,(-1,None),explicit_landing({'landing':p}),explicit_landing({'landing':p}),accept,p,world=v,original=(cid,None) if cid is not None else None,fixed=fixed)
            win.fast_travel_preview=True;win.title('Place fast travel arrival');win.apply_btn.configure(text='Use arrival');win.tool.set('Arrival');win.note.set('Click terrain to place the arrival, then Rotate to set facing.');win.transient(self)
            return win
        except (ValueError,KeyError,TypeError) as exc:self.note.set(str(exc))
    def save(self):
        if not self.valid():return False
        try:
            slot,cid=self.targets[self.location.get()];p=self.position();heading_base(self.app.game_master);candidate=deepcopy(self.app.world)
            if cid is not None:
                from original_locations import validate_position,persistent_sources
                validate_position(self.app.game_master,cid,p['x'],p['y'],p['z'],p['angle']);persistent_sources(self.app.game_master,cid)
            put(candidate,slot,cid,self.name.get(),p,ICONS[self.icon.get()],AVAILABILITY[self.availability.get()],self.key);self.manager.commit(candidate,'Edit fast travel destination' if self.key is not None else 'Create fast travel destination');self.destroy();return True
        except (ValueError,KeyError,TypeError) as exc:self.note.set(str(exc));return False
