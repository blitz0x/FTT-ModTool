"""Shared 3D construction viewport for draft arrivals at placed project doors."""
from interiors import location_extent
import math
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from types import SimpleNamespace
from vanilla_interior_ui import VanillaInteriorPicker, VanillaSceneMixin
from vanilla_interior import plane_position
from scene_toolbar import FlowBar
from ftt.travel.door_network import EXTERIOR,resolve,name
from meshes import Mesh


def project_scene(world,key,pose):
    """Draft scene around an endpoint; all project references are read-only copies."""
    exterior=key[0]==EXTERIOR
    objects=world.objects if exterior else next(c['objects'] for c in world.interiors if c['slot']==key[0])
    terrain=None
    if exterior:
        # Full-resolution LAND in a bounded 3x3 cell neighborhood around arrival.
        cx,cy=(max(0,min(bound-1,int(v//4096))) for v,bound in zip(pose[:2],world.dimensions))
        x0,y0=max(0,cx-1)*32,max(0,cy-1)*32
        x1,y1=min(world.size,cx+2)*32,min(world.height_cells,cy+2)*32
        stride=x1-x0+1
        vertices=[((x-x0)*128,(y-y0)*128,8*world.heights[y][x]) for y in range(y0,y1+1) for x in range(x0,x1+1)]
        faces=[]
        for y in range(y1-y0):
            for x in range(x1-x0):
                a=y*stride+x;faces.extend(((a,a+1,a+stride+1),(a,a+stride+1,a+stride)))
        terrain=(Mesh(vertices,faces),dict(ref=-999,base=-999,movable=False,disabled=False,x=x0*128,y=y0*128,offset=0,angle=0,scale=1.))
    refs=[]
    for o in objects:
        if o['slot']==key[1]:continue
        if exterior and not (x0*128<=o['x']<=x1*128 and y0*128<=o['y']<=y1*128):continue
        ref=dict(o,ref=o['slot'],movable=False,disabled=False)
        if exterior:ref['offset']+=world.height(o['x'],o['y'])
        refs.append(ref)
    return refs,terrain


class ProjectLandingMixin:
    """Same construction viewport as original-game placement, arrival-only draft."""
    def __init__(self,parent,key,pose,automatic,commit,manual,world=None,original=None,fixed=None,embedded=False):
        self.inline=embedded;self.world=world or parent.app.world;self.key=key;self.original_pose=automatic;self.commit=commit;self.initial_manual=manual;self.original=original
        if original:
            cid,oid=original;a=parent.app.world.original_areas[str(cid)];self.grid=tuple(a['grid']);self.fixed_door=dict(fixed if fixed is not None else a['objects'][oid]);title=a.get('name','Original exterior')
            from preview_travel import original_cell_scene
            refs,terrain,_,_=original_cell_scene(parent.app.world,cid,parent.app.game_master);scene=([dict(o,movable=False) for o in refs if oid is None or o['ref']!=-int(oid)],terrain)
        else:
            self.fixed_door=dict(fixed if fixed is not None else resolve(self.world,key));self.limit=self.world.size*4096 if key[0]==EXTERIOR else location_extent(self.world,key[0])
            if key[0]==EXTERIOR:self.fixed_door['offset']+=self.world.height(self.fixed_door['x'],self.fixed_door['y'])
            cid=key[0];title=name(self.world,key[0]);scene=project_scene(self.world,key,pose)
        d=self.fixed_door
        route=SimpleNamespace(manager=parent,app=parent.app,embedded=embedded,moves={},manual_landing=manual,labels={'cell':tk.StringVar(parent,value=title)},values={k:tk.StringVar(parent,value=str(v)) for k,v in dict(x=d['x'],y=d['y'],z=d['offset'],angle=d['angle'],distance=160,turn=0).items()})
        super().__init__(route,cid,d['base'],mojave=self.grid if original else None,project_scene=scene)
        if original and not embedded:
            self.title('Edit player arrival · '+title);self.apply_btn.configure(text='Use arrival')
        self.select_landing();self.note.set('Click a floor in Place mode; Face aims the player.' if embedded else 'Move or rotate the green marker, or use Arrival (F6) to click a floor. Save with Use arrival.');self.camera.x,self.camera.y,self.camera.z=pose[:3];self.camera.extent=max(650 if embedded else 1800,2.6*math.hypot(pose[0]-d['x'],pose[1]-d['y']));self.plane.set(str(pose[2]-8))
        if embedded:self.tool.set('Arrival');self.configure_compact()
        self.schedule()
    def door(self):return dict(self.fixed_door)
    def landing_pose(self):
        if self.manual_landing is None:return self.original_pose
        from ftt.travel.arrival import explicit_landing
        return explicit_landing({'landing':self.manual_landing})
    def target(self):return self.landing_target() if self.selected=='landing' else None
    def select_door(self):self.select_landing()
    def select_object(self,o):self.note.set('Scene objects are locked. Select or move the green arrival marker.')
    def tool_changed(self):
        self.selected='landing'
        if self.tool.get() in ('Place','Scale'):self.tool.set('Move')
        super().tool_changed()
    def update_target(self,values):
        if self.selected!='landing':return
        if self.inline:
            o=self.target();o.update(values)
            if not self.valid_position(o['x'],o['y'],o['offset'],o['angle']):
                self.note.set('Landing must be inside this location.');self.refresh_fields();return
        before=deepcopy(self.manual_landing);super().update_target(values)
        if self.inline and before!=self.manual_landing:
            self.note.set(f'Landing · {self.manual_landing["angle"]:.0f}° facing');self.commit(deepcopy(self.manual_landing))
    def place(self,e,landing=False):
        if landing:
            super().place(e,landing=True)
            if self.inline:self.tool.set('Arrival');self.schedule()
    def valid_position(self,x,y,z,a):
        if not all(math.isfinite(v) for v in (x,y,z,a)):return False
        valid_xy=(math.floor(x/4096),math.floor(y/4096))==self.grid if self.original else 0<=x<self.limit and 0<=y<(self.world.extent[1] if self.key[0]==EXTERIOR else self.limit)
        return valid_xy and abs(z)<1e8
    def reset_landing(self):
        super().reset_landing()
        if self.inline:self.commit(None)
    def sync_draft(self,automatic,manual):
        if self.original_pose==automatic and self.manual_landing==manual:return
        self.original_pose=automatic;self.manual_landing=deepcopy(manual);self.refresh_fields();self.schedule()
    def click(self,e):
        if self.inline and self.tool.get()=='Face':
            self.commit_fields()
            if self.fields_dirty:return
            self.canvas.focus_set();p=self.landing_target()
            try:q=plane_position(self.camera,e.x,e.y,p['offset'])
            except ValueError:return
            if q and math.hypot(q[0]-p['x'],q[1]-p['y'])>1e-6:
                self.update_target({'angle':math.degrees(math.atan2(q[0]-p['x'],q[1]-p['y']))%360})
            return
        super().click(e)
    def focus_arrival(self):
        p=self.landing_pose();d=self.door();self.camera.x,self.camera.y,self.camera.z=p[:3];self.camera.extent=max(650,2.6*math.hypot(p[0]-d['x'],p[1]-d['y']));self.camera.zoom=1;self.schedule()
    def configure_compact(self):
        # Keep the same camera/picking/transform implementation; expose only arrival tools.
        self.viewbar.pack_forget();self.edit_flow.pack_forget();self.inspector.pack_forget();self.apply_btn.pack_forget()
        flow=FlowBar(self.canvas.master);flow.pack(fill='x',before=self.canvas);self.compact_flow=flow
        self.tool_buttons={}
        for mode,label in (('Arrival','Place'),('Face','Face'),('Move','Move'),('Rotate','Rotate')):
            b=ttk.Radiobutton(flow.group(),text=label,variable=self.tool,value=mode,command=self.tool_changed,style='Tool.TRadiobutton');b.pack(side='left');self.tool_buttons[mode]=b
        menu_button=ttk.Menubutton(flow.group(),text='View / tools');menu_button.pack(side='left');menu=tk.Menu(menu_button,tearoff=False,bg='#20252d',fg='#e2e7ec',activebackground='#39566a',activeforeground='#ffffff');menu_button.configure(menu=menu)
        for text,fn in (('Rotate −45°',lambda:self.rotate_selected(-45)),('Rotate +45°',lambda:self.rotate_selected(45)),('Turn around (180°)',lambda:self.rotate_selected(180)),('Focus landing',self.focus_arrival),('Top / 3D (T)',self.top),('Fit scene',self.fit),('Reset to automatic',self.reset_landing),('Coordinates / placement settings',self.toggle_details)):
            menu.add_command(label=text,command=fn)
        if self.terrain is None:menu.add_checkbutton(label='Ceiling cutaway',variable=self.cut,command=self.schedule)
        self.apply_btn.master.pack_forget();self.canvas.configure(width=1,height=1)
        # Keep messages brief to preserve the viewport even on small displays.
        self.inline_note=tk.StringVar(self,value='Click floor to place · Face to aim')
        bar=ttk.Frame(self);bar.pack(side='bottom',fill='x',before=self.inspector.master)
        ttk.Label(bar,textvariable=self.inline_note,style='Hint.TLabel',width=1).pack(fill='x',anchor='w')
        self.note.trace_add('write',lambda *_:self.inline_note.set(self.note.get()) if self.winfo_exists() else None)
        self.canvas.bind('<Map>',lambda e:self.schedule(),add='+')
    def toggle_details(self):
        if self.inspector.winfo_manager():self.inspector.pack_forget()
        else:
            self.inspector.canvas.configure(width=180);self.inspector.pack(side='left',fill='y',before=self.canvas.master)
        self.schedule()
    def sync_global_graphics(self):
        if self.inline:
            # Both views share the application's renderer. Use sequential readback,
            # not two simultaneous native presentation surfaces.
            self.close_native();self.use_direct.set(False);self.schedule()
        else:super().sync_global_graphics()
    def switch_native(self):
        if self.inline:self.close_native();self.use_direct.set(False);self.schedule()
        else:super().switch_native()
    def apply(self):
        self.commit_fields()
        if self.fields_dirty:return
        x,y,z,_,_,a=self.landing_pose()
        if not self.valid_position(x,y,z,a):
            self.note.set('Landing must be inside this location.');return
        self.commit(self.manual_landing)
        if not self.inline:self.close()


class ProjectLandingEditor(ProjectLandingMixin,VanillaInteriorPicker):
    pass


class InlineLandingView(ProjectLandingMixin,VanillaSceneMixin,ttk.Frame):
    pass


class InlineArrivalPane(ttk.Frame):
    """Own one 3D scene; retain its camera when only draft arrival values change."""
    def __init__(self,parent,app,change):
        super().__init__(parent);self.app=app;self.change=change;self.view=None;self.signature=None;self.pending=None;self.job=None
        self.placeholder=ttk.Label(self,text='Choose a door to see its 3D arrival',style='Hint.TLabel',anchor='center',wraplength=220);self.placeholder.pack(fill='both',expand=True)
        self.bind('<Destroy>',self.destroyed,add='+')
    def destroyed(self,e):
        if e.widget is self and self.job is not None:
            self.after_cancel(self.job);self.job=None
    def set_endpoint(self,e,pose=None,manual=None):
        self.pending=(e,pose,deepcopy(manual))
        if self.job is None:self.job=self.after_idle(self.flush)
    def flush(self):
        if self.job is not None:self.after_cancel(self.job);self.job=None
        if self.pending is None:return
        e,pose,manual=self.pending
        sig=(id(self.app.world),e.get('original'),getattr(e.get('world'),'world_slot',None),e.get('key'),e['door'],e['asset']['base'],tuple((o.get('slot'),o.get('base'),o.get('x'),o.get('y'),o.get('offset'),o.get('angle'),o.get('scale'),o.get('angle_x'),o.get('angle_y')) for o in e['objects'])) if e else None
        if self.view is not None and self.signature==sig:
            self.view.sync_draft(e['automatic'],manual);return self.view
        if self.view is not None:self.view.destroy();self.view=None
        self.signature=sig
        if e is None:
            self.placeholder.configure(text='Choose a door to see its 3D arrival');self.placeholder.pack(fill='both',expand=True);return
        self.placeholder.pack_forget()
        from diagnostics import log
        existing=set(self.winfo_children());focused=self.focus_get()
        try:
            self.view=InlineLandingView(self,e.get('key'),pose,e['automatic'],self.change,manual,world=e.get('world'),original=e.get('original'),embedded=True)
            self.view.pack(fill='both',expand=True)
            if focused and focused.winfo_exists():focused.focus_set()
            return self.view
        except Exception as exc:
            log.exception('Could not load arrival scene')
            for w in self.winfo_children():
                if w not in existing:w.destroy()
            self.view=None;self.placeholder.configure(text='Could not load 3D scene: '+str(exc));self.placeholder.pack(fill='both',expand=True)
    def focus_view(self):
        view=self.flush()
        if view:view.focus_arrival();view.canvas.focus_set()
        return view
