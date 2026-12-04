"""Map -> 3D surface -> confirmed arrival, shared by template and graph nodes."""
from interiors import location_extent
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
from window_policy import EditorWindow,center_dialog
from ftt.gameplay.arrival_destination import location_rows,create
from ftt.actors.npc_guided_ui import SearchChoice,RegionChoice
from multiworld import worlds

class ArrivalDestinationPicker(EditorWindow):
    def __init__(self,parent,app,callback,context=None):
        super().__init__(parent);self.parent=parent;self.app=app;self.world=app.world;self.master_data=app.game_master;self.callback=callback;self.previous=self.grab_current()
        self.title('Choose where the player arrives');self.geometry('720x480');self.minsize(540,400);self.transient(parent)
        f=ttk.Frame(self,padding=16);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Choose where the player arrives',style='Title.TLabel').pack(anchor='w')
        if context:ttk.Label(f,text=context,style='Section.TLabel',wraplength=630).pack(anchor='w',pady=(3,0))
        ttk.Label(f,text='1  Choose a location     →     2  Pick the exact spot in 3D',style='Section.TLabel').pack(anchor='w',pady=(12,5))
        ttk.Label(f,text='Click an open floor or terrain surface and confirm the arrival. A private marker is created for you. No existing landmark or Pip-Boy marker is needed. The travel node applies its configured offsets to this point.',style='Hint.TLabel',wraplength=630).pack(fill='x')
        self.note=tk.StringVar(self,value='Choose an outdoor area or indoor room.')
        footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(8,0));ttk.Button(footer,text='Cancel',command=self.close).pack(side='right')
        ttk.Label(footer,textvariable=self.note,style='Hint.TLabel',wraplength=490).pack(side='left',fill='x',expand=True)
        self.locations=dict(location_rows(self.world));self.choice=tk.StringVar(self,value=next(iter(self.locations),''))
        section=ttk.LabelFrame(f,text='Your project',padding=10);section.pack(fill='x',pady=(12,6));r=ttk.Frame(section);r.pack(fill='x');self.combo=ttk.Combobox(r,textvariable=self.choice,values=list(self.locations),state='readonly');self.combo.pack(side='left',fill='x',expand=True)
        self.project_button=ttk.Button(r,text='Choose position in 3D…',style='Accent.TButton',command=self.project);self.project_button.pack(side='right',padx=(6,0))
        if not self.locations:self.combo.state(['disabled']);self.project_button.state(['disabled']);ttk.Label(section,text='No project locations yet. Create one in World Builder, or choose an original location below.',style='Hint.TLabel',wraplength=600).pack(anchor='w',pady=(5,0))
        section=ttk.LabelFrame(f,text='Original game',padding=10);section.pack(fill='x',pady=6);r=ttk.Frame(section);r.pack(fill='x')
        self.map_button=ttk.Button(r,text='Choose on Mojave map…',command=self.map,style='Accent.TButton');self.map_button.pack(side='left',fill='x',expand=True)
        self.interior_button=ttk.Button(r,text='Choose indoor location…',command=self.indoors);self.interior_button.pack(side='left',fill='x',expand=True,padx=(6,0))
        if not getattr(self.master_data,'mojave_cells',{}):self.map_button.state(['disabled'])
        if not getattr(self.master_data,'interiors',{}):self.interior_button.state(['disabled'])
        if self.master_data is None:
            self.project_button.state(['disabled']);self.note.set('Connect Fallout: New Vegas in Game setup before creating an arrival marker.')
        ttk.Button(f,text='Advanced: choose an existing reference…',command=self.references).pack(anchor='w',pady=(8,0))
        self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Escape>',lambda e:self.close());center_dialog(self,parent);self.grab_set()
    def close(self):
        self.destroy()
        if self.previous and self.previous.winfo_exists():self.previous.grab_set()
    def valid(self):
        if self.world is not self.app.world or self.master_data is not self.app.game_master:raise ValueError('Project or game data changed. Reopen the destination picker.')
    def finish(self,key):
        self.close();self.callback(key)
    def references(self):
        from ftt.gameplay.script_reference_picker import ReferenceTargetPicker
        return ReferenceTargetPicker(self,self.app,lambda key:self.after_idle(lambda:self.finish(key)),command='MoveTo',context='Advanced reference selection')
    def project(self):
        loc=self.locations.get(self.choice.get())
        if loc is not None:return self.open_position(loc,self.choice.get())
    def map(self):
        from mojave_map_ui import MojaveMap
        from original_locations import exterior_title
        def accept(xy):return self.open_position((-1,self.master_data.mojave_cells[xy].id),exterior_title(self.master_data,xy))
        win=MojaveMap(self,self.master_data,accept,app=self.app,next_3d=True);return win
    def indoors(self):
        from original_locations import catalog,browse_status
        rows=sorted((v[0],cid) for cid,v in catalog(self.master_data).items() if v[1]=='Interior' and browse_status(self.master_data,cid,v)=='NPC placement ready')
        if not rows:self.note.set('No supported original interiors found. Check Game setup.');return
        return SearchChoice(self,'Choose an indoor destination',rows,lambda cid,label:self.open_position((-1,cid),label))
    def open_position(self,loc,label,region=None):
        try:
            self.valid();return self.position(loc,label,region)
        except (ValueError,KeyError,OSError,TypeError) as exc:self.note.set(str(exc))
    def position(self,loc,label,region):
        from original_locations import checked
        from vanilla_interior_ui import VanillaInteriorPicker
        from ftt.projects.project_landing_ui import project_scene
        from ftt.travel.map_markers import heading_base
        heading_base(self.master_data)
        slot,cell=loc;xy=None;scene=None
        if slot==-1:
            xy=checked(self.master_data,cell)[2]
            x,y=((xy[0]+.5)*4096,(xy[1]+.5)*4096) if xy is not None else (0,0);z=angle=0
        else:
            w=worlds(self.world)[slot]
            if cell==-1:
                if max(w.dimensions)>1 and region is None:return RegionChoice(self,w,lambda p:self.open_position(loc,label,p))
                x,y=region[:2] if region else (w.size*2048,w.height_cells*2048);z=w.height(x,y);angle=0
            else:x,y,z,angle=next(c for c in w.interiors if c['slot']==cell).get('spawn',[4096,4096,0,0])
            scene=project_scene(w,(cell,None),(x,y,z))
        def accept(d):
            self.valid();key=create(self.app,loc,d)
            # The placement window restores the grab before the parent closes.
            self.after_idle(lambda:self.finish(key) if self.winfo_exists() else None)
        vals={k:tk.StringVar(self,value=str(v)) for k,v in dict(x=x,y=y,z=z,angle=angle,distance=160,turn=0).items()}
        route=SimpleNamespace(manager=self,app=self.app,npc_mode=True,arrival_mode=True,npc_name='Player arrival',require_npc_confirmation=True,npc_position_confirmed=False,values=vals,labels={'cell':tk.StringVar(self,value=label)},moves={},manual_landing=None,accept_position=accept)
        win=VanillaInteriorPicker(route,cell,None,mojave=xy,project_scene=scene);win.transient(self)
        if scene is not None and cell!=-1 and not scene[0]:
            win.camera.x,win.camera.y,win.camera.z=x,y,z;win.camera.extent=location_extent(w,cell);win.mode.set('Plane');win.plane.set(str(z));win.note.set('Empty room: click the guide plane and verify the floor height after furnishing.');win.schedule()
        center_dialog(win,self);return win
