"""Draft-only visual placement and sex-specific clothing browser for NPC authoring."""
from interiors import location_extent
import math
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
from window_policy import EditorWindow
from dark_dialogs import messagebox

class ChoiceWindow(EditorWindow):
    def __init__(self,owner,title,geometry):
        super().__init__(owner);self.owner=owner;self.previous=self.grab_current();self.title(title);self.geometry(geometry);self.transient(owner);self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Escape>',lambda e:self.close());self.grab_set()
    def close(self):
        self.destroy()
        if self.previous and self.previous.winfo_exists():self.previous.grab_set()

class SearchChoice(ChoiceWindow):
    def __init__(self,owner,title,rows,accept):
        super().__init__(owner,title,'650x500');self.rows=rows;self.accept=accept
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True);ttk.Label(f,text=title,style='Title.TLabel').pack(anchor='w');self.query=tk.StringVar(self);e=ttk.Entry(f,textvariable=self.query);e.pack(fill='x',pady=8)
        body=ttk.Frame(f);body.pack(fill='both',expand=True);self.tree=ttk.Treeview(body,show='tree',selectmode='browse');self.tree.pack(side='left',fill='both',expand=True);s=ttk.Scrollbar(body,command=self.tree.yview);s.pack(side='right',fill='y');self.tree.configure(yscrollcommand=s.set)
        b=ttk.Frame(f);b.pack(fill='x',pady=6);ttk.Button(b,text='Cancel',command=self.close).pack(side='right');ttk.Button(b,text='Choose & place…',style='Accent.TButton',command=self.choose).pack(side='right',padx=5)
        self.tree.bind('<Double-1>',lambda e:self.choose());self.tree.bind('<Return>',lambda e:self.choose());self.query.trace_add('write',lambda *_:self.refresh());self.refresh();e.focus_set()
    def refresh(self):
        self.tree.delete(*self.tree.get_children());words=self.query.get().casefold().split()
        for i,(label,value) in enumerate(self.rows):
            if all(w in label.casefold() for w in words):self.tree.insert('','end',iid=str(i),text=label)
    def choose(self):
        if not self.tree.selection():return
        label,value=self.rows[int(self.tree.selection()[0])];self.close();self.accept(value,label)

def original_interiors(dialog):
    from original_locations import browse_status
    rows=[(label,cid) for cid,(label,typ,xy,r) in dialog.original_catalog.items() if typ=='Interior' and browse_status(dialog.app.game_master,cid,(label,typ,xy,r))=='NPC placement ready']
    # Named project areas are already available in the project-first dropdown.
    return SearchChoice(dialog,'Choose an original indoor area',sorted(rows,key=lambda x:(x[0].casefold(),x[1])),lambda cid,label:dialog.visual_location((-1,cid),label))

def original_map(dialog):
    from mojave_map_ui import MojaveMap
    def accept(xy):
        r=dialog.app.game_master.mojave_cells[xy];dialog.visual_location((-1,r.id),dialog.original_catalog[r.id][0])
    win=MojaveMap(dialog,dialog.app.game_master,accept,app=dialog.app,next_3d=True);win.transient(dialog);return win

class RegionChoice(ChoiceWindow):
    """Select a cell for bounded full-resolution rendering in large project worlds."""
    def __init__(self,dialog,w,accept):
        super().__init__(dialog,'Choose outdoor region','530x570');self.w=w;self.accept=accept;self.selected=None
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True);ttk.Label(f,text='Choose a region, then click the exact spot in 3D.',wraplength=460).pack(fill='x');self.c=tk.Canvas(f,bg='#141b22',highlightthickness=0);self.c.pack(fill='both',expand=True,pady=8);self.c.bind('<Configure>',lambda e:self.draw());self.c.bind('<Button-1>',self.pick);self.c.bind('<Double-1>',lambda e:self.choose());self.status=tk.StringVar(self,value='Click a cell');ttk.Label(f,textvariable=self.status).pack(anchor='w');ttk.Button(f,text='Open region',command=self.choose,style='Accent.TButton').pack(side='right');ttk.Button(f,text='Cancel',command=self.close).pack(side='right',padx=6)
    def grid(self):
        s=max(1,min(self.c.winfo_width()/self.w.size,self.c.winfo_height()/self.w.height_cells));return s,(self.c.winfo_width()-s*self.w.size)/2,(self.c.winfo_height()-s*self.w.height_cells)/2
    def draw(self):
        c=self.c;c.delete('all');s,ox,oy=self.grid();n=self.w.size
        for y in range(self.w.height_cells):
            for x in range(n):
                px,py=ox+x*s,oy+(self.w.height_cells-1-y)*s;h=self.w.heights[y*32+16][x*32+16];v=max(40,min(125,70+int(h/10)));color=f'#{v:02x}{min(150,v+22):02x}{v:02x}';c.create_rectangle(px,py,px+s,py+s,fill=color,outline='#efc67c' if (x,y)==self.selected else '#28343d',width=3 if (x,y)==self.selected else 1)
                if s>24:c.create_text(px+s/2,py+s/2,text=f'{x},{y}',fill='white')
        for o in self.w.objects:
            px,py=ox+o['x']/4096*s,oy+(self.w.height_cells-o['y']/4096)*s;c.create_oval(px-2,py-2,px+2,py+2,fill='#d7dce5',outline='')
    def pick(self,e):
        s,ox,oy=self.grid();x,y=math.floor((e.x-ox)/s),self.w.height_cells-1-math.floor((e.y-oy)/s)
        if 0<=x<self.w.size and 0<=y<self.w.height_cells:self.selected=(x,y);self.status.set(f'Region {x}, {y}');self.draw()
    def choose(self):
        if self.selected is None:return
        x,y=self.selected;self.close();self.accept(((x+.5)*4096,(y+.5)*4096,0))

def placement(dialog,loc,label,pose=None):
    from multiworld import worlds
    from original_locations import checked,validate_position
    from vanilla_interior_ui import VanillaInteriorPicker
    from ftt.projects.project_landing_ui import project_scene
    from world_gates import gates
    old=dialog.locations.get(dialog.get('location'));same=old==loc
    original=loc[0]==-1;xy=None;scene=None;moves={};w=None
    if original:
        v=checked(dialog.app.game_master,loc[1]);xy=v[2]
        for item in worlds(dialog.world).values():
            for _,q,_ in gates(item):
                if q.get('kind')!='mojave' and q['cell']==loc[1]:moves.update(q.get('moves',{}))
        initial=(*((xy[0]*4096+2048,xy[1]*4096+2048) if xy else (0,0)),0,0)
    else:
        w=worlds(dialog.world)[loc[0]];exterior=loc[1]==-1;limit=w.size*4096 if exterior else location_extent(w,loc[1])
        if exterior and max(w.dimensions)>3 and pose is None:
            return RegionChoice(dialog,w,lambda p:placement(dialog,loc,label,p))
        initial=(*(pose[:2] if pose else (w.extent[0]/2,w.extent[1]/2)),0,0) if exterior else tuple(next(c for c in w.interiors if c['slot']==loc[1]).get('spawn',[4096,4096,0,0]))
    if same and pose is None and (dialog.key is not None or getattr(dialog,'confirmed_visual_location',None)==loc):
        try:initial=tuple(float(dialog.get(k)) for k in ('x','y','z','angle'))
        except ValueError:pass
    pending=getattr(dialog,'pending_location_choice',None)
    confirmed=same and pose is None and pending!=(loc,tuple(dialog.get(k) for k in ('x','y','z'))) and (getattr(dialog,'confirmed_visual_location',None)==loc or (dialog.key is not None and (dialog.s['npcs'].get(dialog.key,{}).get('placement') or {}).get('cell')==loc[1] and (dialog.s['npcs'].get(dialog.key,{}).get('placement') or {}).get('world')==loc[0]))
    x,y,z,angle=initial
    if w is not None:
        if exterior:z+=w.height(x,y)
        scene=project_scene(w,(loc[1],None),(x,y,z))
    def accept(d):
        if dialog.app.world is not dialog.world:raise ValueError('Project changed; reopen the NPC editor.')
        x,y,z,angle=d['x'],d['y'],d['offset'],d['angle']
        if original:validate_position(dialog.app.game_master,loc[1],x,y,z,angle)
        else:
            if not all(map(math.isfinite,(x,y,z,angle))) or not (0<=x<limit and 0<=y<(w.extent[1] if exterior else limit)):raise ValueError('Keep the NPC inside the selected location.')
            if exterior:z-=w.height(x,y)
        name=next((k for k,v in dialog.locations.items() if v==loc),None)
        if name is None:
            name='Original · '+label+f' [{loc[1]:08X}]';dialog.locations[name]=loc;dialog.placement_widgets[0]['values']=list(dialog.locations)
        dialog.vars['location'].set(name);dialog.confirmed_visual_location=loc;dialog.pending_location_choice=None
        for k,v in zip(('x','y','z','angle'),(x,y,z,angle%360)):dialog.vars[k].set(str(v))
        dialog.update_visual_original()
    values={k:tk.StringVar(dialog,value=str(v)) for k,v in zip(('x','y','z','angle'),(x,y,z,angle))};values.update(distance=tk.StringVar(dialog,value='160'),turn=tk.StringVar(dialog,value='0'))
    route=SimpleNamespace(manager=dialog,app=dialog.app,npc_mode=True,npc_name=dialog.get('name') or 'New NPC',focus_initial=confirmed,require_npc_confirmation=True,npc_position_confirmed=confirmed,values=values,labels={'cell':tk.StringVar(dialog,value=label)},moves=moves,manual_landing=None,accept_position=accept)
    win=VanillaInteriorPicker(route,loc[1],None,mojave=xy,project_scene=scene);win.transient(dialog)
    if scene is not None and not exterior and not scene[0]:
        cell=next(c for c in w.interiors if c['slot']==loc[1]);px,py,pz,_=cell.get('spawn',[4096,4096,0,0]);win.camera.x,win.camera.y,win.camera.z=px,py,pz;win.camera.extent=location_extent(w,loc[1]);win.mode.set('Plane');win.plane.set(str(pz));win.note.set('This room is empty. Click the guide plane to place your NPC; verify the floor height after furnishing.');win.schedule()
    return win


def equipped_path(record,female):
    from ftt.characters.character_workshop import path_for
    return path_for(record.fields().get('MOD3' if female else 'MODL',b''),'model')

class ArmorBrowser(ChoiceWindow):
    def __init__(self,dialog):
        super().__init__(dialog,'Choose clothing or armor','920x620');self.dialog=dialog;self.job=None;self.future=None;self.serial=0;self.closed=False
        from mesh_view import Preview
        from ftt.actors.npc_design import armor_browse_metadata,traits
        r=dialog.templates.get(dialog.current_base());t=traits(r) if r else None;self.female=t[1] if t else dialog.get('gender')=='Female';self.records,self.labels=armor_browse_metadata(dialog.app.game_master,self.female)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True);ttk.Label(f,text='Choose clothing or armor',style='Title.TLabel').pack(anchor='w');self.q=tk.StringVar(self);ttk.Entry(f,textvariable=self.q).pack(fill='x',pady=8)
        b=ttk.Frame(f);b.pack(fill='both',expand=True);side=ttk.Frame(b,width=350);side.pack(side='right',fill='y',padx=(10,0));side.pack_propagate(False);self.status=tk.StringVar(self,value='Select an item to preview');ttk.Label(side,textvariable=self.status,wraplength=335).pack(side='bottom',fill='x');canvas=tk.Canvas(side,bg='#10151b',highlightthickness=0);canvas.pack(fill='both',expand=True);self.preview=Preview(canvas,getattr(dialog.app.view,'renderer',None));self.preview.native_compatible=False
        self.tree=ttk.Treeview(b,columns=('slots',),show='tree headings',selectmode='browse');self.tree.heading('#0',text='Clothing / armor');self.tree.heading('slots',text='Slots');self.tree.column('slots',width=110);s=ttk.Scrollbar(b,command=self.tree.yview);s.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True);self.tree.configure(yscrollcommand=s.set)
        foot=ttk.Frame(f);foot.pack(fill='x',pady=6);ttk.Button(foot,text='Cancel',command=self.close).pack(side='right');ttk.Button(foot,text='Wear selected',style='Accent.TButton',command=self.choose).pack(side='right',padx=6);self.q.trace_add('write',lambda *_:self.refresh());self.tree.bind('<<TreeviewSelect>>',self.select);self.tree.bind('<Double-1>',lambda e:self.choose());self.bind('<Destroy>',self.cleanup,add='+');self.refresh()
    def refresh(self):
        from ftt.actors.npc_design import slot_description
        self.tree.delete(*self.tree.get_children());words=self.q.get().casefold().split()
        for label,n in self.labels:
            if all(w in label.casefold() for w in words):self.tree.insert('','end',iid=str(n),text=label,values=(slot_description(self.records[n]),))
    def select(self,event=None):
        self.serial+=1
        if self.job is not None:self.after_cancel(self.job);self.job=None
        if self.future is not None:self.future.cancel();self.future=None
        if not self.tree.selection():self.preview.set(None,'Select armor');return
        n=int(self.tree.selection()[0]);path=equipped_path(self.records[n],self.female)
        if not path:self.preview.set(None,'No equipped model available');return
        app=self.dialog.app;app.ensure_mesh_library();lib=app.mesh_library;self.preview.set(None,'Loading equipped model…');self.status.set('Female equipped model' if self.female else 'Male equipped model')
        if not lib:return
        self.future=app.mesh_executor.submit(lib.load,path,character_preview=True);self.job=self.after(60,self.poll)
    def poll(self):
        self.job=None
        if self.closed or self.future is None:return
        if not self.future.done():self.job=self.after(60,self.poll);return
        try:self.preview.set(self.future.result(),'');self.status.set(('Female' if self.female else 'Male')+' equipped mesh · drag to rotate')
        except Exception as exc:self.preview.set(None,'Model unavailable');self.status.set(str(exc))
        self.future=None
    def choose(self):
        if self.tree.selection():self.dialog.wear_armor(int(self.tree.selection()[0]));self.close()
    def cleanup(self,event):
        if event.widget is not self:return
        self.closed=True
        if self.job is not None:self.after_cancel(self.job);self.job=None
        if self.future is not None:self.future.cancel();self.future=None
